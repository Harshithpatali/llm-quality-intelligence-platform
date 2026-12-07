from unittest.mock import Mock

import pytest

from backend.providers import ProviderError, _post



def test_post_classifies_authentication_errors_without_retry(monkeypatch):
    response = Mock(
        status_code=401,
        text='{"error":{"message":"User not found.","code":401}}',
        headers={},
    )
    calls = []
    monkeypatch.setattr(
        "backend.providers.requests.post",
        lambda *a, **k: calls.append(True) or response,
    )

    with pytest.raises(ProviderError) as error:
        _post(
            "https://openrouter.ai/api/v1/chat/completions",
            "secret",
            "model",
            "prompt",
            max_retries=5,
        )

    assert error.value.status_code == 401
    assert error.value.error_type == "provider_auth_error"
    assert "Provider authentication failed" in str(error.value)
    assert len(calls) == 1
