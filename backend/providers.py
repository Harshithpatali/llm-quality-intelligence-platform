import math
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests

from . import config


class ProviderError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        error_type: str = "provider_error",
        retryable: bool = False,
        status_code: int | None = None,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.error_type = error_type
        self.retryable = retryable
        self.status_code = status_code
        self.retry_after = retry_after


RETRYABLE_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}


def _retry_after_seconds(value: str | None) -> float | None:
    """Parse Retry-After as delta-seconds or an HTTP date."""
    if not value:
        return None
    try:
        return max(0.0, min(float(value), 30.0))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, min((retry_at - datetime.now(timezone.utc)).total_seconds(), 30.0))
        except (TypeError, ValueError, OverflowError):
            return None


def _retry_after_from_body(value: str | None) -> float | None:
    """Extract provider retry guidance such as Groq's 'try again in 3.66s'."""
    if not value:
        return None
    match = re.search(
        r"(?:try again|retry)(?:\s+in|\s+after)\s+(\d+(?:\.\d+)?)\s*(ms|msec|milliseconds?|s|sec|seconds?)\b",
        value,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    delay = float(match.group(1))
    if match.group(2).lower().startswith("m"):
        delay /= 1000.0
    return max(0.0, min(delay, 30.0))


def _request_url(provider: str) -> str:
    if provider == "groq":
        return "https://api.groq.com/openai/v1/chat/completions"
    if provider == "openrouter":
        return "https://openrouter.ai/api/v1/chat/completions"
    raise ProviderError(f"Unsupported provider: {provider}", error_type="unsupported_provider")


def estimate_cost_usd(
    provider: str,
    model: str,
    prompt_tokens: int | None,
    completion_tokens: int | None,
) -> float | None:
    """Return an estimate only when both usage counters are known and valid."""
    if prompt_tokens is None or completion_tokens is None:
        return None
    try:
        prompt_count = float(prompt_tokens)
        completion_count = float(completion_tokens)
    except (TypeError, ValueError):
        return None
    if (
        not math.isfinite(prompt_count)
        or not math.isfinite(completion_count)
        or prompt_count < 0
        or completion_count < 0
    ):
        return None

    pricing = config.MODEL_PRICING_USD_PER_MILLION.get(f"{provider}/{model}")
    if not isinstance(pricing, dict):
        return None
    input_cost = float(pricing.get("input", 0)) * prompt_count / 1_000_000
    output_cost = float(pricing.get("output", 0)) * completion_count / 1_000_000
    return round(input_cost + output_cost, 8)

def _post(
    url: str,
    key: str,
    model: str,
    prompt: str,
    *,
    timeout: int = 60,
    response_format: dict[str, Any] | None = None,
    system_prompt: str | None = None,
    max_retries: int = 2,
    rate_limit_retries: int = 5,
) -> dict[str, Any]:
    if not key:
        raise ProviderError("API key is not configured.", error_type="missing_api_key")

    messages = []
    if system_prompt and system_prompt.strip():
        messages.append({"role": "system", "content": system_prompt.strip()})
    messages.append({"role": "user", "content": prompt})
    payload: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.0,
    }
    if response_format is not None:
        payload["response_format"] = response_format
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    start = time.perf_counter()
    last_error: ProviderError | None = None

    attempt = 0
    while True:
        try:
            response = requests.post(url, headers=headers, json=payload, timeout=timeout)
        except requests.Timeout:
            last_error = ProviderError(
                f"Provider request timed out after {timeout}s.",
                error_type="timeout",
                retryable=True,
            )
        except requests.ConnectionError as exc:
            last_error = ProviderError(
                f"Provider connection failed: {exc}",
                error_type="connection_error",
                retryable=True,
            )
        except requests.RequestException as exc:
            last_error = ProviderError(
                f"Provider request failed: {exc}",
                error_type="request_error",
            )
        else:
            if response.status_code >= 400:
                if response.status_code in {401, 403}:
                    auth_message = (
                        "Provider authentication failed"
                        if response.status_code == 401
                        else "Provider access was denied"
                    )
                    message = f"{auth_message} (HTTP {response.status_code}): {response.text[:500]}"
                    error_type = "provider_auth_error"
                else:
                    message = f"Provider returned HTTP {response.status_code}: {response.text[:500]}"
                    error_type = "rate_limited" if response.status_code == 429 else "provider_http_error"
                last_error = ProviderError(
                    message,
                    error_type=error_type,
                    retryable=response.status_code in RETRYABLE_STATUS_CODES,
                    status_code=response.status_code,
                    retry_after=(
                        _retry_after_seconds(response.headers.get("Retry-After"))
                        or _retry_after_from_body(response.text)
                    ),
                )
            else:
                try:
                    data = response.json()
                    message = data["choices"][0]["message"]
                    content = message.get("content")
                    if not isinstance(content, str) or not content.strip():
                        raise ValueError("Provider returned empty or non-text content.")
                    text = content
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    last_error = ProviderError(
                        f"Unexpected provider response: {exc}",
                        error_type="invalid_provider_response",
                    )
                else:
                    usage = data.get("usage") or {}
                    prompt_tokens = usage.get("prompt_tokens")
                    completion_tokens = usage.get("completion_tokens")
                    return {
                        "response": text,
                        "latency_ms": round((time.perf_counter() - start) * 1000, 2),
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "usage": {
                            "prompt_tokens": prompt_tokens,
                            "completion_tokens": completion_tokens,
                            "total_tokens": usage.get("total_tokens"),
                        },
                        "attempts": attempt + 1,
                    }

        if last_error is None or not last_error.retryable:
            break
        retry_limit = rate_limit_retries if last_error.status_code == 429 else max_retries
        if attempt >= retry_limit:
            break
        delay = last_error.retry_after
        if delay is None:
            delay = min(2 ** attempt, 8)
        time.sleep(delay)
        attempt += 1

    assert last_error is not None
    raise last_error


def call_provider(
    provider: str,
    model: str,
    prompt: str,
    *,
    response_format: dict[str, Any] | None = None,
    system_prompt: str | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    key = config.GROQ_API_KEY if provider == "groq" else config.OPENROUTER_API_KEY
    result = _post(
        _request_url(provider), key, model, prompt,
        response_format=response_format, system_prompt=system_prompt, timeout=timeout,
    )
    result["estimated_cost_usd"] = estimate_cost_usd(
        provider, model, result.get("prompt_tokens"), result.get("completion_tokens")
    )
    return result


def configured_models(providers: list[str]) -> list[dict[str, str]]:
    models: list[dict[str, str]] = []
    if "groq" in providers:
        models.extend({"provider": "groq", "model": model} for model in config.GROQ_MODELS)
    if "openrouter" in providers:
        models.extend({"provider": "openrouter", "model": model} for model in config.OPENROUTER_MODELS)

    seen: set[tuple[str, str]] = set()
    unique = []
    for item in models:
        identity = (item["provider"], item["model"])
        if identity not in seen:
            seen.add(identity)
            unique.append(item)
    return unique
