from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database.db import init_db
from app.api import matches, odds, analysis, tickets, settings
from app.config import settings as app_settings

app = FastAPI(title="Betting Intelligence API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(matches.router, prefix="/api/matches", tags=["matches"])
app.include_router(odds.router, prefix="/api/odds", tags=["odds"])
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(tickets.router, prefix="/api/tickets", tags=["tickets"])
app.include_router(settings.router, prefix="/api/settings", tags=["settings"])

@app.on_event("startup")
def startup():
    init_db()
    if app_settings.DATA_MODE == "MOCK":
        print("Running in MOCK data mode. No real data will be used.")