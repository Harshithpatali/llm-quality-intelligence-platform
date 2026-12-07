import json

import pytest

from backend import rubric_generator
from backend.providers import ProviderError


def _valid_rubric():
    return {
        "rubric_name": "Product Support Quality",
        "objective": "Evaluate relevant and grounded product support responses.",
        "dimensions": {
            "relevance": {
                "weight": 0.5,
                "definition": "Directly answers the user's question.",
                "pass_criteria": ["Addresses the requested information."],
                "failure_examples": ["Provides unrelated information."],
            },
            "groundedness": {
                "weight": 0.5,
                "definition": "Uses only supplied evidence.",
                "pass_criteria": ["Claims are supported by context."],
                "failure_examples": ["Invents an unsupported specification."],
            },
        },
        "decision_rules": {
            "pass_threshold": 80,
            "review_threshold": 60,
            "critical_dimensions": {"groundedness": 1},
        },
    }


def test_generate_rubric_uses_json_object_and_validates_dynamic_dimensions(monkeypatch):
    rubric = _valid_rubric()
    captured = {}

    def fake_call_provider(provider, model, prompt, **kwargs):
        captured["provider"] = provider
        captured["model"] = model
        captured["response_format"] = kwargs.get("response_format")
        return {
            "response": json.dumps(rubric),
            "latency_ms": 125.0,
            "estimated_cost_usd": 0.001,
        }

    monkeypatch.setattr(rubric_generator.config, "RUBRIC_PROVIDER", "groq")
    monkeypatch.setattr(rubric_generator.config, "RUBRIC_MODEL", "qwen/test-model")
    monkeypatch.setattr(rubric_generator, "call_provider", fake_call_provider)

    result = rubric_generator.generate_rubric(
        "Product Support Quality",
        "Evaluate relevant and grounded product support responses.",
    )

    assert captured["provider"] == "groq"
    assert captured["model"] == "qwen/test-model"
    assert captured["response_format"] == {"type": "json_object"}
    assert set(result["dimensions"]) == {"relevance", "groundedness"}
    assert result["decision_rules"]["critical_dimensions"] == {"groundedness": 1}
    assert result["generator_provider"] == "groq"
    assert result["generator_model"] == "qwen/test-model"
    assert result["generator_latency_ms"] == 125.0


def test_generate_rubric_rejects_invalid_json(monkeypatch):
    monkeypatch.setattr(rubric_generator.config, "RUBRIC_PROVIDER", "groq")
    monkeypatch.setattr(rubric_generator.config, "RUBRIC_MODEL", "qwen/test-model")
    monkeypatch.setattr(
        rubric_generator,
        "call_provider",
        lambda *args, **kwargs: {"response": "{not-json"},
    )

    with pytest.raises(ProviderError, match="invalid JSON"):
        rubric_generator.generate_rubric("Test", "Test objective")


def test_generate_rubric_rejects_invalid_weights(monkeypatch):
    rubric = _valid_rubric()
    rubric["dimensions"]["relevance"]["weight"] = -0.5

    monkeypatch.setattr(rubric_generator.config, "RUBRIC_PROVIDER", "groq")
    monkeypatch.setattr(rubric_generator.config, "RUBRIC_MODEL", "qwen/test-model")
    monkeypatch.setattr(
        rubric_generator,
        "call_provider",
        lambda *args, **kwargs: {"response": json.dumps(rubric)},
    )

    with pytest.raises(ValueError, match="non-negative"):
        rubric_generator.generate_rubric("Test", "Test objective")
