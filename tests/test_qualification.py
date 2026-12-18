from types import SimpleNamespace
import json
import pytest

from app.qualification import (
    _demo_extract,
    _parse_budget,
    qualify_with_diagnostics,
)


def test_business_owner_is_detected_as_decision_maker():
    message = (
        "As the business owner, I need an automated finance workflow. "
        "Budget ₹300000 and go-live in 2 weeks."
    )

    result = _demo_extract(
        "Test User", None, None, "Test Finance", message
    )

    assert result.is_decision_maker is True
    assert result.missing_fields == []
    assert result.clarifying_question is None


def test_final_purchasing_decision_is_detected():
    message = (
        "I run Bright Foods and make the final purchasing decision. "
        "We need an AI inventory forecasting tool. "
        "Our approved budget is ₹175000 and launch is in 25 days."
    )

    result = _demo_extract(
        "Test User", None, None, "Bright Foods", message
    )

    assert result.is_decision_maker is True
    assert result.missing_fields == []
    assert result.clarifying_question is None


def test_budget_multiplier_parsing_inr_lakhs_and_usd_k():
    amount_inr, cur_inr = _parse_budget("Budget is ₹2.5 lakh for the AI chatbot")
    assert amount_inr == 250000.0
    assert cur_inr == "INR"

    amount_usd, cur_usd = _parse_budget("Approved budget around $15k")
    assert amount_usd == 15000.0
    assert cur_usd == "USD"


def test_provider_failover_to_deterministic_with_sanitized_diagnostics(monkeypatch):
    monkeypatch.setenv("LEADPILOT_OFFLINE", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-secret-test-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-secret-test-key")

    def fail_openrouter(*_args, **_kwargs):
        raise RuntimeError("OpenRouter 503 with key or-secret-test-key for lead@example.com")

    def fail_gemini(*_args, **_kwargs):
        raise RuntimeError("Gemini 429 with key gem-secret-test-key")

    monkeypatch.setattr("app.qualification._qualify_openrouter", fail_openrouter)
    monkeypatch.setattr("app.qualification._qualify_gemini", fail_gemini)

    result, model, _, diag = qualify_with_diagnostics(
        "Aarav",
        "lead@example.com",
        "9000000001",
        "Mehta Retail",
        "I am the founder. We need an AI chatbot, budget ₹200000, launch in 20 days.",
    )

    assert "demo-rules-v1" in model
    assert diag["mode"] == "deterministic_fallback"
    assert len(diag["provider_errors"]) == 2
    serialized = json.dumps(diag)
    assert "or-secret-test-key" not in serialized
    assert "gem-secret-test-key" not in serialized
    assert "lead@example.com" not in serialized
    assert result.budget_amount == 200000.0


def test_gemini_json_repair_attempt_succeeds(monkeypatch):
    monkeypatch.setenv("LEADPILOT_OFFLINE", "0")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-gem-key")

    def fail_openrouter(*_args, **_kwargs):
        raise RuntimeError("OpenRouter down")

    calls = []

    class FakeModels:
        def generate_content(self, **_kwargs):
            calls.append(1)
            if len(calls) == 1:
                return SimpleNamespace(text="{not valid json")
            return SimpleNamespace(
                text=json.dumps({
                    "need": "AI chatbot",
                    "budget_amount": 200000,
                    "budget_currency": "INR",
                    "timeline_days": 20,
                    "is_decision_maker": True,
                    "company": "Mehta Retail",
                })
            )

    class FakeClient:
        def __init__(self, api_key):
            self.models = FakeModels()

    import sys
    import types as pytypes

    fake_google = pytypes.ModuleType("google")
    fake_google.__path__ = []
    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.__path__ = []
    fake_genai.Client = FakeClient
    fake_types = pytypes.ModuleType("google.genai.types")
    fake_types.GenerateContentConfig = lambda **kw: kw
    fake_google.genai = fake_genai
    fake_genai.types = fake_types

    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)
    monkeypatch.setattr("app.qualification._qualify_openrouter", fail_openrouter)

    result, model, _, diag = qualify_with_diagnostics(
        "Aarav",
        "aarav@example.com",
        "9000000001",
        "Mehta Retail",
        "I am the founder. Need AI chatbot, budget ₹200000, 20 days.",
    )

    assert len(calls) == 2
    assert model.startswith("gemini:")
    assert result.need == "AI chatbot"
    assert len(diag["provider_errors"]) == 1


def test_call_with_retry_retries_transient_errors(monkeypatch):
    from app.qualification import _call_with_retry
    monkeypatch.setattr("app.qualification.time.sleep", lambda _s: None)

    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("429 rate limit")
        return "ok"

    assert _call_with_retry(flaky, max_retries=1) == "ok"
    assert len(attempts) == 2

    non_transient_attempts = []

    def bad_request():
        non_transient_attempts.append(1)
        raise ValueError("Invalid schema")

    with pytest.raises(ValueError):
        _call_with_retry(bad_request, max_retries=2)
    assert len(non_transient_attempts) == 1


def test_retry_exhaustion_and_timeout_fallback(monkeypatch):
    from app.qualification import _call_with_retry
    monkeypatch.setattr("app.qualification.time.sleep", lambda _s: None)

    attempts = []

    def always_timeout():
        attempts.append(1)
        raise TimeoutError("Request timed out")

    with pytest.raises(TimeoutError):
        _call_with_retry(always_timeout, max_retries=2)
    assert len(attempts) == 3

    monkeypatch.setenv("LEADPILOT_OFFLINE", "0")
    monkeypatch.setenv("OPENROUTER_API_KEY", "dummy-or")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-gem")
    monkeypatch.setattr(
        "app.qualification._qualify_openrouter",
        lambda *_a, **_kw: (_ for _ in ()).throw(TimeoutError("OpenRouter timed out")),
    )
    monkeypatch.setattr(
        "app.qualification._qualify_gemini",
        lambda *_a, **_kw: (_ for _ in ()).throw(ValueError("Repair also failed")),
    )

    result, model, _, diag = qualify_with_diagnostics(
        "Founder",
        None,
        None,
        None,
        "I am the founder. Need an AI chatbot, budget ₹200000, launch in 20 days.",
    )
    assert "demo-rules-v1" in model
    assert diag["mode"] == "deterministic_fallback"
    assert len(diag["provider_errors"]) == 2
    assert result.need is not None


@pytest.mark.parametrize(
    "message",
    [
        "I want to file a complaint about your previous service. Please have a human call me.",
        "I want to lodge a complaint regarding billing.",
        "I need technical support for an existing account login issue.",
        "I want help because my website is not working.",
        "I need an update on my support ticket status.",
        "I want a refund because this was the worst experience and your service is broken.",
        "Very disappointed with your previous service and frustrated with support.",
    ],
)
def test_complaints_support_and_negative_sentiment_are_not_purchase_intent(message):
    result = _demo_extract("Test User", None, None, None, message)
    assert result.need is None
    assert "need" in result.missing_fields


@pytest.mark.parametrize(
    "message",
    [
        "I want to build an AI customer support chatbot, budget ₹200000, launch in 20 days.",
        "We want an automated workflow for our retail operations.",
        "We need an AI customer support chatbot for Mehta Retail.",
        "Looking for a custom AI application for our company.",
    ],
)
def test_genuine_purchase_intent_extracts_need(message):
    result = _demo_extract("Test User", None, None, "Retail Co", message)
    assert result.need is not None
    assert "need" not in result.missing_fields
