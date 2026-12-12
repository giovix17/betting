from datetime import datetime, timezone

import pytest

from app import ai_provider
from app.config import settings


def reset_ai_state():
    ai_provider._CACHE.clear()
    ai_provider._USAGE_DATE = None
    ai_provider._DAILY_REQUESTS = 0
    ai_provider._LAST_REQUEST_AT = 0.0


def test_ai_provider_status_does_not_require_optional_keys(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", None)
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")

    result = ai_provider.provider_status()

    assert result["enabled"] is False
    assert result["active_provider"] is None
    assert result["providers"]["gemini"]["configured"] is False
    assert result["providers"]["openrouter"]["configured"] is False


def test_ai_analysis_uses_configured_gemini_and_caches_result(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", None)
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")
    calls = []
    monkeypatch.setattr(ai_provider, "_generate_gemini", lambda prompt: calls.append(prompt) or "Sintesi prudente.")
    context = "La squadra ha vinto le ultime due partite secondo il testo fornito."

    first = ai_provider.analyze("Riassumi i dati", context)
    second = ai_provider.analyze("Riassumi i dati", context)

    assert first["provider"] == "gemini"
    assert first["text"] == "Sintesi prudente."
    assert first["cached"] is False
    assert second["cached"] is True
    assert len(calls) == 1


def test_ai_daily_limit_is_enforced(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", None)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "AI_DAILY_REQUEST_LIMIT", 1)
    monkeypatch.setattr(ai_provider, "_generate_gemini", lambda prompt: "Ok")

    ai_provider.analyze("Analizza", "Questo è un contesto sufficientemente lungo per il test.")
    with pytest.raises(ai_provider.AIProviderError) as error:
        ai_provider.analyze("Analizza altro", "Questo è un secondo contesto sufficientemente lungo.")

    assert error.value.status_code == 429
    assert "giornaliero" in str(error.value)


def test_context_limit_is_enforced_without_calling_provider(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "AI_MAX_CONTEXT_CHARS", 500)
    monkeypatch.setattr(ai_provider, "_generate_gemini", lambda prompt: pytest.fail("provider must not be called"))

    with pytest.raises(ai_provider.AIProviderError) as error:
        ai_provider.analyze("Analizza", "x" * 501)

    assert error.value.status_code == 413


def test_ai_fallback_to_openrouter_only_in_auto_mode(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "gemini-test")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")
    monkeypatch.setattr(ai_provider, "_generate_gemini", lambda prompt: (_ for _ in ()).throw(ai_provider.AIProviderError("rate limit", 429)))
    monkeypatch.setattr(ai_provider, "_generate_openrouter", lambda prompt: "Fallback riuscito.")

    result = ai_provider.analyze("Analizza", "Contesto di test abbastanza lungo per eseguire il test.")

    assert result["provider"] == "openrouter"
    assert result["fallback_used"] is True


def test_only_free_models_are_allowed(monkeypatch):
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-pro-paid")
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openai/gpt-paid")
    assert ai_provider._model_is_free("gemini") is False
    assert ai_provider._model_is_free("openrouter") is False
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
    assert ai_provider._model_is_free("openrouter") is True
