"""Small single-user session authentication for the private personal deployment."""
import hashlib
import hmac
import time
from typing import Optional

from app.config import settings

COOKIE_NAME = "betting_session"
SESSION_MAX_AGE = 7 * 24 * 60 * 60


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
    if not token or "." not in token:
        return False
    try:
        issued_text, supplied_signature = token.split(".", 1)
        issued_at = int(issued_text)
    except (ValueError, TypeError):
        return False
    current = int(now if now is not None else time.time())
    if issued_at > current + 60 or current - issued_at > SESSION_MAX_AGE:
        return False
    expected = hmac.new(_secret(), issued_text.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied_signature)


def auth_is_configured() -> bool:
    return bool(
        settings.APP_LOGIN_PASSWORD
        and settings.SESSION_SECRET
        and len(settings.SESSION_SECRET) >= 32
        and (settings.FRONTEND_ORIGIN or settings.CORS_ORIGINS)
    )
