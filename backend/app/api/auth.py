from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
import hmac

from app.config import settings
from app.security import COOKIE_NAME, SESSION_MAX_AGE, auth_is_configured, create_session_token

router = APIRouter()


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response):
    if not auth_is_configured():
        raise HTTPException(status_code=503, detail="Authentication is not configured on the server.")
    expected_origin = (settings.FRONTEND_ORIGIN or "").rstrip("/")
    allowed = {
        item.strip().rstrip("/")
        for item in settings.CORS_ORIGINS.split(",")
        if item.strip()
    }
    if expected_origin:
        allowed.add(expected_origin)
    if request.headers.get("origin", "").rstrip("/") not in allowed:
        raise HTTPException(status_code=403, detail="Origin not allowed.")
    if not hmac.compare_digest(payload.password, settings.APP_LOGIN_PASSWORD or ""):
        raise HTTPException(status_code=401, detail="Password non corretta.")
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="none" if settings.APP_ENV == "production" else "lax",
        path="/",
    )
    return {"authenticated": True}


@router.get("/me")
def current_session():
    return {"authenticated": True}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        httponly=True,
        secure=settings.APP_ENV == "production",
        samesite="none" if settings.APP_ENV == "production" else "lax",
    )
    return {"authenticated": False}
