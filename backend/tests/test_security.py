import time

from app import security


def test_signed_session_is_valid_and_expires(monkeypatch):
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "s" * 48)
    now = int(time.time())
    token = security.create_session_token(now=now)

    assert security.verify_session_token(token, now=now)
    assert not security.verify_session_token(token, now=now + security.SESSION_MAX_AGE + 1)


def test_signed_session_rejects_tampering_and_future_timestamp(monkeypatch):
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "s" * 48)
    now = int(time.time())
    token = security.create_session_token(now=now)

    assert not security.verify_session_token(token + "tampered", now=now)
    future_token = security.create_session_token(now=now + 120)
    assert not security.verify_session_token(future_token, now=now)


def test_auth_configuration_requires_long_session_secret(monkeypatch):
    monkeypatch.setattr(security.settings, "APP_LOGIN_PASSWORD", "a-strong-password")
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "too-short")
    monkeypatch.setattr(security.settings, "FRONTEND_ORIGIN", "https://example.onrender.com")
    assert not security.auth_is_configured()
