"""Operational visibility for real-data readiness.

This endpoint reports configuration and persisted observations only. It never
claims that a provider is reachable unless an actual provider request succeeds.
Secret values are never returned.
"""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import get_db
from app.database.models import HistoricalMatch, Match, OddsSnapshot

router = APIRouter()


def _provider_state(enabled: bool, credential_present: bool, *, mode_enabled: bool = True) -> str:
    if not enabled:
        return "disabled"
    if not credential_present:
        return "missing_credentials"
    return "configured_not_probed" if mode_enabled else "configured_but_mode_disabled"


@router.get("/data-status")
def get_data_status(db: Session = Depends(get_db)):
    """Return a truthful snapshot of configured feeds and data actually stored."""
    now = datetime.utcnow()
    recent_cutoff = now - timedelta(hours=24)
    odds_total = db.query(func.count(OddsSnapshot.id)).scalar() or 0
    odds_recent = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.fetched_at >= recent_cutoff)
        .scalar()
        or 0
    )
    odds_stale = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.is_stale.is_(True))
        .scalar()
        or 0
    )
    latest_odds = db.query(func.max(OddsSnapshot.fetched_at)).scalar()
    latest_match = db.query(func.max(Match.kickoff)).scalar()
    historical_total = db.query(func.count(HistoricalMatch.id)).scalar() or 0
    match_total = db.query(func.count(Match.id)).scalar() or 0

    odds_sources = [
        {"source": source or "unknown", "records": count}
        for source, count in (
            db.query(OddsSnapshot.source, func.count(OddsSnapshot.id))
            .group_by(OddsSnapshot.source)
            .order_by(func.count(OddsSnapshot.id).desc())
            .all()
        )
    ]

    match_provider = _provider_state(
        settings.DATA_MODE == "LIVE",
        bool(settings.FOOTBALL_DATA_API_KEY),
        mode_enabled=settings.DATA_MODE == "LIVE",
    )
    odds_provider = _provider_state(True, bool(settings.ODDS_API_KEY))

    warnings = []
    if settings.DATA_MODE == "MOCK":
        warnings.append("DATA_MODE=MOCK: match data is synthetic and must not be used for decisions.")
    if settings.DATA_MODE == "DISABLED":
        warnings.append("Live match collection is disabled.")
    if match_provider == "missing_credentials":
        warnings.append("FOOTBALL_DATA_API_KEY is missing; live fixtures/results cannot be fetched.")
    if odds_provider == "missing_credentials":
        warnings.append("ODDS_API_KEY is missing; the configured odds aggregator cannot be queried.")
    if odds_total == 0:
        warnings.append("No odds snapshots have been persisted yet.")
    elif odds_recent == 0:
        warnings.append("No odds snapshots have been collected in the last 24 hours.")
    if historical_total == 0:
        warnings.append("No verified historical match dataset is present; statistical model validation is unavailable.")

    return {
        "generated_at": now.isoformat() + "Z",
        "data_mode": settings.DATA_MODE,
        "providers": {
            "fixtures_and_results": {
                "provider": "football-data.org v4",
                "status": match_provider,
                "credential_configured": bool(settings.FOOTBALL_DATA_API_KEY),
                "coverage": "Fixtures and final results for competitions allowed by the account plan; no xG, injuries or confirmed lineups.",
                "competitions_requested": [v.strip() for v in settings.FOOTBALL_DATA_COMPETITIONS.split(",") if v.strip()],
            },
            "sisal_odds": {
                "provider": "odss-api.com (independent aggregator; not an official Sisal API)",
                "status": odds_provider,
                "credential_configured": bool(settings.ODDS_API_KEY),
                "bookmakers_requested": [v.strip() for v in settings.ODDS_API_BOOKMAKERS.split(",") if v.strip()],
                "license_note": "Free-plan use is subject to provider terms and may be limited to internal personal analysis. Verify current terms before redistribution.",
            },
        },
        "stored_data": {
            "matches": match_total,
            "historical_matches": historical_total,
            "odds_snapshots_total": odds_total,
            "odds_snapshots_last_24h": odds_recent,
            "odds_snapshots_marked_stale": odds_stale,
            "latest_odds_observation_at": latest_odds.isoformat() + "Z" if latest_odds else None,
            "latest_match_kickoff_at": latest_match.isoformat() + "Z" if latest_match else None,
            "odds_sources": odds_sources,
        },
        "capabilities": {
            "provider_reachability_verified": False,
            "value_scanner_enabled": False,
            "bet_builder_enabled": False,
            "model_predictions_validated": False,
            "note": "configured_not_probed means credentials exist; it does not mean the upstream service is reachable or returning usable data.",
        },
        "warnings": warnings,
    }
