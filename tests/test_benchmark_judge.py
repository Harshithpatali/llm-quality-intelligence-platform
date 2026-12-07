import json

import pytest

from backend import benchmark_judge


def _valid_output():
    return {
        "critical_failure": False,
        "dimensions": {
            name: {"score": 4, "rationale": f"{name} is supported."}
            for name in benchmark_judge.BENCHMARK_RUBRIC["dimensions"]
        },
        "evidence": ["The response addresses the task."],
        "unsupported_claims": [],
        "recommended_action": "No correction required.",
    }


def test_benchmark_judge_uses_system_prompt_structured_schema_and_normalizes(monkeypatch):
    captured = {}
    payload = {
        "response": json.dumps(_valid_output()),
        "latency_ms": 250,
        "prompt_tokens": 200,
        "completion_tokens": 60,
        "estimated_cost_usd": 0.001,
    }

    def fake_call_provider(provider, model, prompt, **kwargs):
        captured.update({"provider": provider, "model": model, **kwargs})
        return payload

    monkeypatch.setattr(benchmark_judge, "call_provider", fake_call_provider)
    result = benchmark_judge.judge_benchmark_response(
        case={
            "case_id": "T-1",
            "category": "reasoning",
            "risk_level": "medium",
            "prompt": "Explain the result.",
            "reference_answer": "A concise explanation.",
            "evaluation_criteria": ["relevance", "groundedness"],
        },
        response="The result follows from the supplied evidence.",
    )

    assert captured["system_prompt"] == benchmark_judge.JUDGE_SYSTEM_PROMPT
    assert captured["response_format"]["type"] == "json_schema"
    assert result["overall_score"] == 80.0
    assert result["decision"] == "pass"
    assert result["judge_model"] == captured["model"]
    assert result["judge_prompt_tokens"] == 200


def test_benchmark_judge_rejects_malformed_json(monkeypatch):
    monkeypatch.setattr(
        benchmark_judge,
        "call_provider",
        lambda *args, **kwargs: {"response": "not JSON"},
    )
    with pytest.raises(ValueError, match="valid JSON object"):
        benchmark_judge.judge_benchmark_response(
            case={"case_id": "T-2", "prompt": "Explain."},
            response="An answer.",
        )
