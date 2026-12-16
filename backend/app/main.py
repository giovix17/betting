from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import matches, odds, analysis, tickets, settings, historical, historical_walkforward, historical_coverage, historical_manifest, team_identity, intelligence_center, auth, operations, ai, dossier, bet_ledger
from app.config import settings as app_settings
from app.database.db import engine, init_db
from app.security import COOKIE_NAME, auth_is_configured, verify_session_token

@asynccontextmanager
async def lifespan(_app: FastAPI):
    if app_settings.APP_ENV == "production" and not app_settings.DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg2://")):
        raise RuntimeError("Production deployments require a persistent PostgreSQL DATABASE_URL (use Neon).")
    if app_settings.APP_ENV == "production" and not auth_is_configured():
        raise RuntimeError("Production deployments require APP_LOGIN_PASSWORD, SESSION_SECRET (32+ chars), and FRONTEND_ORIGIN/CORS_ORIGINS.")
    init_db()
    yield


app = FastAPI(
    title="Betting Intelligence API",
    version="0.6.0",
    description="Private quantitative football research API. Unverified betting outputs are disabled.",
    docs_url=None if app_settings.APP_ENV == "production" else "/docs",
    redoc_url=None if app_settings.APP_ENV == "production" else "/redoc",
    openapi_url=None if app_settings.APP_ENV == "production" else "/openapi.json",
    lifespan=lifespan,
)

allowed_origins = {
    origin.strip().rstrip("/")
    for origin in app_settings.CORS_ORIGINS.split(",")
    if origin.strip()
}
if app_settings.FRONTEND_ORIGIN:
    allowed_origins.add(app_settings.FRONTEND_ORIGIN.rstrip("/"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["Content-Type", "Accept", "X-Requested-With", "Authorization"],
)


@app.middleware("http")
async def require_private_session(request: Request, call_next):
    path = request.url.path
    if path in {"/health", "/ready", "/auth/login"} or request.method == "OPTIONS":
        return await call_next(request)

    if path.startswith("/api/") or path in {"/auth/me", "/auth/logout"}:
        if not auth_is_configured():
            return JSONResponse(
                status_code=503,
                content={"detail": "Server authentication is not configured."},
            )
        if request.method not in {"GET", "HEAD"}:
            origin = request.headers.get("origin", "").rstrip("/")
            if not origin or origin not in allowed_origins:
                return JSONResponse(status_code=403, content={"detail": "Origin not allowed."})
        # Cross-site cookies can be blocked or partitioned by mobile Safari.
        # Prefer the signed bearer token supplied by the frontend session, while
        # retaining the HttpOnly cookie as a fallback.
        authorization = request.headers.get("authorization", "")
        bearer_token = authorization[7:].strip() if authorization.lower().startswith("bearer ") else None
        cookie_token = request.cookies.get(COOKIE_NAME)
        if not (verify_session_token(bearer_token) or verify_session_token(cookie_token)):
            return JSONResponse(status_code=401, content={"detail": "Authentication required."})
    return await call_next(request)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.url.path.startswith("/api/") or request.url.path.startswith("/auth/"):
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
    if app_settings.APP_ENV == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.include_router(auth.router, prefix="/auth", tags=["authentication"])
app.include_router(matches.router, prefix="/api/matches", tags=["matches"])
app.include_router(odds.router, prefix="/api/odds", tags=["odds"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(tickets.router, prefix="/api/tickets", tags=["tickets"])
app.include_router(bet_ledger.router, prefix="/api/bets", tags=["actual bet ledger"])
app.include_router(settings.router, prefix="/api/settings", tags=["settings"])
app.include_router(historical.router, prefix="/api/historical", tags=["historical data"])
app.include_router(historical_walkforward.router, prefix="/api/historical", tags=["historical validation"])
app.include_router(historical_coverage.router, prefix="/api/historical", tags=["historical coverage"])
app.include_router(historical_manifest.router, prefix="/api/historical", tags=["fixture manifest audit"])
app.include_router(team_identity.router, prefix="/api/identity", tags=["canonical team identity"])\napp.include_router(intelligence_center.router, prefix="/api/intelligence", tags=["fixture matching, prediction archive and intelligence centers"])
app.include_router(operations.router, prefix="/api/operations", tags=["operations"])
app.include_router(ai.router, prefix="/api/ai", tags=["AI analysis"])
app.include_router(dossier.router, prefix="/api/dossier", tags=["pre-match dossier"])


@app.get("/", tags=["system"])
def root():
    return {
        "service": "Betting Intelligence API",
        "status": "ok",
        "health": "/health",
        "readiness": "/ready",
    }


@app.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "authentication_configured": auth_is_configured(),
        "data_mode": app_settings.DATA_MODE,
        "live_match_provider": bool(app_settings.DATA_MODE == "LIVE" and app_settings.FOOTBALL_DATA_API_KEY),
        "live_odds_provider": bool(app_settings.ODDS_API_KEY),
        "api_football_configured": bool(app_settings.API_FOOTBALL_KEY),
        "pitchapi_configured": bool(app_settings.PITCHAPI_API_KEY),
        "value_scanner_enabled": False,
        "dixon_coles_fitted": False,
    }


@app.get("/ready", tags=["system"])
def readiness():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(status_code=503, content={"status": "not_ready", "database": "unavailable"})
    return {"status": "ready", "database": "connected"}
