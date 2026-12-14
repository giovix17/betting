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


def test_signed_session_rejects_malformed_and_oversized_tokens(monkeypatch):
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "s" * 48)
    assert not security.verify_session_token("x" * 1000)
    assert not security.verify_session_token("not-a-token")
    assert not security.verify_session_token("123." + "z" * 64)


def test_auth_configuration_requires_long_session_secret(monkeypatch):
    monkeypatch.setattr(security.settings, "APP_LOGIN_PASSWORD", "a-strong-password")
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "too-short")
    monkeypatch.setattr(security.settings, "FRONTEND_ORIGIN", "https://example.onrender.com")
    assert not security.auth_is_configured()


def test_login_rate_limit_blocks_after_five_failures_and_expires():
    key = "test-client-rate-limit"
    security.clear_login_failures(key)
    start = 1_800_000_000.0
    for offset in range(security.LOGIN_MAX_FAILURES):
        security.record_login_failure(key, now=start + offset)
    assert security.login_retry_after(key, now=start + 10) > 0
    assert security.login_retry_after(key, now=start + security.LOGIN_WINDOW_SECONDS + 1) == 0
    security.clear_login_failures(key)


def test_successful_login_can_clear_rate_limit():
    key = "test-client-clear"
    security.clear_login_failures(key)
    for _ in range(security.LOGIN_MAX_FAILURES):
        security.record_login_failure(key, now=1_800_000_000.0)
    assert security.login_retry_after(key, now=1_800_000_001.0) > 0
    security.clear_login_failures(key)
    assert security.login_retry_after(key, now=1_800_000_001.0) == 0


def test_auth_configuration_rejects_short_login_password(monkeypatch):
    monkeypatch.setattr(security.settings, "APP_LOGIN_PASSWORD", "short")
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "s" * 48)
    monkeypatch.setattr(security.settings, "FRONTEND_ORIGIN", "https://example.onrender.com")
    assert not security.auth_is_configured()


def test_signed_session_is_usable_as_bearer_for_mobile_safari(monkeypatch):
    monkeypatch.setattr(security.settings, "SESSION_SECRET", "s" * 48)
    now = int(time.time())
    token = security.create_session_token(now=now)
    assert security.verify_session_token(token, now=now)
    assert security.verify_session_token(token, now=now + 60)
    assert not security.verify_session_token(token, now=now + security.SESSION_MAX_AGE + 1)



def test_login_rate_limit_also_applies_across_multiple_client_keys():
    start = 1_900_000_000.0
    security.clear_login_failures("global-a")
    security.clear_login_failures("global-b")
    for index in range(security.GLOBAL_LOGIN_MAX_FAILURES):
        security.record_login_failure(f"global-client-{index}", now=start + index)
    assert security.login_retry_after("new-client", now=start + 20) > 0
    security.clear_login_failures("cleanup-global-test")


def test_global_login_rate_limit_expires_after_window():
    start = 1_900_000_000.0
    security.clear_login_failures("global-expiry")
    for index in range(security.GLOBAL_LOGIN_MAX_FAILURES):
        security.record_login_failure(f"global-expiry-{index}", now=start)
    assert security.login_retry_after("fresh-client", now=start + security.LOGIN_WINDOW_SECONDS + 1) == 0
    security.clear_login_failures("cleanup-global-test")
