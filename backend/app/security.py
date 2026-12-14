"""Small single-user session authentication for the private personal deployment."""
import hashlib
import hmac
import threading
import time
from collections import defaultdict, deque
from typing import Optional

from app.config import settings

COOKIE_NAME = "betting_session"
SESSION_MAX_AGE = 7 * 24 * 60 * 60
LOGIN_WINDOW_SECONDS = 15 * 60
LOGIN_MAX_FAILURES = 5
# A second, account-wide ceiling slows password guessing spread across source IPs.
# This remains process-local; persistent shared throttling requires a dedicated store.
GLOBAL_LOGIN_KEY = "__account_global__"
GLOBAL_LOGIN_MAX_FAILURES = 15
_LOGIN_FAILURES = defaultdict(deque)
_LOGIN_LOCK = threading.Lock()


def _secret() -> bytes:
    value = settings.SESSION_SECRET
    if not value or len(value) < 32:
        raise RuntimeError("SESSION_SECRET must contain at least 32 characters.")
    return value.encode("utf-8")


def create_session_token(now: Optional[int] = None) -> str:
    issued_at = int(now if now is not None else time.time())
    payload = str(issued_at)
    signature = hmac.new(_secret(), payload.encode("ascii"), hashlib.sha256).hexdigest()
    return payload + "." + signature


def verify_session_token(token: Optional[str], now: Optional[int] = None) -> bool:
    if not token or len(token) > 128 or token.count(".") != 1:
        return False
    try:
        issued_text, supplied_signature = token.split(".", 1)
        if not issued_text.isascii() or not issued_text.isdigit():
            return False
        if len(supplied_signature) != 64:
            return False
        int(supplied_signature, 16)
        issued_at = int(issued_text)
    except (ValueError, TypeError):
        return False
    current = int(now if now is not None else time.time())
    if issued_at > current + 60 or current - issued_at > SESSION_MAX_AGE:
        return False
    expected = hmac.new(_secret(), issued_text.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied_signature)


def login_retry_after(client_key: str, now: Optional[float] = None) -> int:
    """Return seconds until another login attempt is allowed, or zero."""
    current = time.time() if now is None else now
    with _LOGIN_LOCK:
        failures = _LOGIN_FAILURES.get(client_key)
        limits = ((client_key, LOGIN_MAX_FAILURES), (GLOBAL_LOGIN_KEY, GLOBAL_LOGIN_MAX_FAILURES))
        retry_after = 0
        for key, threshold in limits:
            failures = _LOGIN_FAILURES.get(key)
            if not failures:
                continue
            while failures and current - failures[0] >= LOGIN_WINDOW_SECONDS:
                failures.popleft()
            if not failures:
                _LOGIN_FAILURES.pop(key, None)
                continue
            if len(failures) >= threshold:
                retry_after = max(retry_after, int(LOGIN_WINDOW_SECONDS - (current - failures[0])))
        return max(1, retry_after) if retry_after else 0


def record_login_failure(client_key: str, now: Optional[float] = None) -> None:
    current = time.time() if now is None else now
    with _LOGIN_LOCK:
        # Bound memory in long-running instances; expired entries are discarded first.
        for key in list(_LOGIN_FAILURES):
            queue = _LOGIN_FAILURES[key]
            while queue and current - queue[0] >= LOGIN_WINDOW_SECONDS:
                queue.popleft()
            if not queue:
                _LOGIN_FAILURES.pop(key, None)
        if client_key not in _LOGIN_FAILURES and len(_LOGIN_FAILURES) >= 10_000:
            _LOGIN_FAILURES.pop(next(iter(_LOGIN_FAILURES)))
        _LOGIN_FAILURES[client_key].append(current)
        if client_key != GLOBAL_LOGIN_KEY:
            _LOGIN_FAILURES[GLOBAL_LOGIN_KEY].append(current)


def clear_login_failures(client_key: str) -> None:
    with _LOGIN_LOCK:
        _LOGIN_FAILURES.pop(client_key, None)
        _LOGIN_FAILURES.pop(GLOBAL_LOGIN_KEY, None)


def auth_is_configured() -> bool:
    return bool(
        settings.APP_LOGIN_PASSWORD
        and len(settings.APP_LOGIN_PASSWORD) >= 16
        and settings.SESSION_SECRET
        and len(settings.SESSION_SECRET) >= 32
        and (settings.FRONTEND_ORIGIN or settings.CORS_ORIGINS)
    )
