from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import matches, odds, analysis, tickets, settings, historical, historical_walkforward
from app.config import settings as app_settings
from app.database.db import init_db

app = FastAPI(
    title="Betting Intelligence API",
    version="0.3.0",
    description="Quantitative football analysis API. Unverified betting outputs are disabled.",
)

allowed_origins = [
    origin.strip()
    for origin in app_settings.CORS_ORIGINS.split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(matches.router, prefix="/api/matches", tags=["matches"])
app.include_router(odds.router, prefix="/api/odds", tags=["odds"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(tickets.router, prefix="/api/tickets", tags=["tickets"])
app.include_router(settings.router, prefix="/api/settings", tags=["settings"])
app.include_router(historical.router, prefix="/api/historical", tags=["historical data"])
app.include_router(historical_walkforward.router, prefix="/api/historical", tags=["historical validation"])


@app.on_event("startup")
def startup():
    init_db()


@app.get("/health", tags=["system"])
def health():
    return {
        "status": "ok",
        "data_mode": app_settings.DATA_MODE,
        "live_match_provider": False,
        "live_odds_provider": False,
        "value_scanner_enabled": False,
        "dixon_coles_fitted": False,
    }
