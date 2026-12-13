import pytest

from app import ai_provider
from app.config import settings


def reset_ai_state():
    ai_provider._CACHE.clear()
    ai_provider._USAGE_DATE = None
    ai_provider._DAILY_REQUESTS = 0
    ai_provider._LAST_REQUEST_AT = 0.0


def test_ai_provider_status_requires_openrouter_free_key(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "google-key-present")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", None)
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")
    result = ai_provider.provider_status()
    assert result["enabled"] is False
    assert result["active_provider"] is None
    assert result["providers"]["gemini"]["callable"] is False


def test_gemini_is_never_called_even_if_key_exists(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "google-key-present")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", None)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    with pytest.raises(ai_provider.AIProviderError) as error:
        ai_provider.analyze("Analizza", "Questo è un contesto sufficientemente lungo per il test.")
    assert error.value.status_code == 503


def test_openrouter_free_analysis_and_cache(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "unused-google-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(settings, "AI_PROVIDER", "auto")
    calls = []
    monkeypatch.setattr(ai_provider, "_generate_openrouter", lambda prompt: calls.append(prompt) or "Sintesi prudente.")
    result1 = ai_provider.analyze("Riassumi i dati", "La squadra ha vinto le ultime due partite secondo il testo fornito.")
    result2 = ai_provider.analyze("Riassumi i dati", "La squadra ha vinto le ultime due partite secondo il testo fornito.")
    assert result1["provider"] == "openrouter"
    assert result1["model"] == settings.OPENROUTER_MODEL
    assert result1["cached"] is False
    assert result2["cached"] is True
    assert len(calls) == 1


def test_daily_limit_is_enforced(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(settings, "AI_DAILY_REQUEST_LIMIT", 1)
    monkeypatch.setattr(ai_provider, "_generate_openrouter", lambda prompt: "Ok")
    ai_provider.analyze("Analizza", "Questo è un contesto sufficientemente lungo per il test.")
    with pytest.raises(ai_provider.AIProviderError) as error:
        ai_provider.analyze("Analizza altro", "Questo è un secondo contesto sufficientemente lungo.")
    assert error.value.status_code == 429
    assert "giornaliero" in str(error.value)


def test_context_limit_is_enforced_before_provider_call(monkeypatch):
    reset_ai_state()
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(settings, "AI_MAX_CONTEXT_CHARS", 500)
    monkeypatch.setattr(ai_provider, "_generate_openrouter", lambda prompt: pytest.fail("provider must not be called"))
    with pytest.raises(ai_provider.AIProviderError) as error:
        ai_provider.analyze("Analizza", "x" * 501)
    assert error.value.status_code == 413


def test_paid_openrouter_models_are_blocked(monkeypatch):
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "openai/gpt-paid")
    assert ai_provider._model_is_free("openrouter") is False
    monkeypatch.setattr(settings, "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
    assert ai_provider._model_is_free("openrouter") is True


def test_persistent_daily_limit_is_shared_through_database(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database.models import ProviderDailyUsage

    reset_ai_state()
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "router-test")
    monkeypatch.setattr(settings, "AI_DAILY_REQUEST_LIMIT", 1)
    monkeypatch.setattr(ai_provider, "_MIN_REQUEST_INTERVAL_SECONDS", 0)
    monkeypatch.setattr(ai_provider, "_generate_openrouter", lambda prompt: "Sintesi verificabile.")

    engine = create_engine("sqlite://")
    ProviderDailyUsage.__table__.create(engine)
    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        ai_provider.analyze("Prima analisi", "Contesto verificato sufficientemente lungo per il test.", db=db)
        assert ai_provider.provider_status(db)["daily_requests_used"] == 1
        with pytest.raises(ai_provider.AIProviderError) as error:
            ai_provider.analyze("Seconda analisi", "Altro contesto verificato sufficientemente lungo.", db=db)
        assert error.value.status_code == 429
        assert "giornaliero" in str(error.value)
        assert ai_provider.provider_status(db)["daily_requests_used"] == 1
    engine.dispose()
