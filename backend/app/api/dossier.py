"""On-demand pre-match dossier assembled from verified provider data."""
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.collectors.api_football_provider import ApiFootballAccountSuspended, ApiFootballProvider
from app.config import settings
from app.database.db import get_db
from app.database.models import Match, ProviderDailyUsage

router = APIRouter()
_CACHE: dict[int, tuple[float, dict]] = {}
_CACHE_TTL = 6 * 60 * 60
_MAX_DAILY_PROVIDER_CALLS = 70
_PROVIDER_CALLS_PER_DOSSIER = 9


def _reserve_budget(db: Session, now: datetime | None = None) -> None:
    """Atomically reserve the dossier's provider-call budget in persistent storage."""
    usage_date = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date().isoformat()
    table = ProviderDailyUsage.__table__
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert_statement = pg_insert(table)
    elif dialect == "sqlite":
        insert_statement = sqlite_insert(table)
    else:
        raise HTTPException(status_code=503, detail="Database dialect does not support atomic provider quota reservations.")

    statement = insert_statement.values(
        provider="api_football",
        usage_date=usage_date,
        calls=_PROVIDER_CALLS_PER_DOSSIER,
    ).on_conflict_do_update(
        index_elements=[table.c.provider, table.c.usage_date],
        set_={"calls": table.c.calls + _PROVIDER_CALLS_PER_DOSSIER},
        where=table.c.calls + _PROVIDER_CALLS_PER_DOSSIER <= _MAX_DAILY_PROVIDER_CALLS,
    ).returning(table.c.calls)
    try:
        reserved_calls = db.execute(statement).scalar_one_or_none()
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Impossibile verificare il budget giornaliero API-Football sul database.") from exc

    if reserved_calls is None:
        raise HTTPException(
            status_code=429,
            detail="Budget prudenziale API-Football raggiunto: massimo 7 dossier completi al giorno per data UTC. La quota del provider resta separata.",
        )


@router.get("/{match_id}")
def get_pre_match_dossier(match_id: int, db: Session = Depends(get_db)):
    if not settings.API_FOOTBALL_KEY:
        raise HTTPException(status_code=503, detail="API_FOOTBALL_KEY non configurata sul backend Render.")
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Partita non trovata nel calendario locale.")
    cached = _CACHE.get(match_id)
    now = monotonic()
    if cached and now - cached[0] < _CACHE_TTL:
        return {**cached[1], "cache_hit": True}
    _reserve_budget(db)
    provider_match = {
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team,
        "away_team": match.away_team,
        "competition": match.competition,
    }
    try:
        result = ApiFootballProvider(settings.API_FOOTBALL_KEY).get_dossier(provider_match)
    except ApiFootballAccountSuspended as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        safe = 503 if status in {401, 403, 429} else 502
        message = (
            "API-Football: chiave non valida o accesso non autorizzato." if status in {401, 403}
            else "API-Football: limite gratuito giornaliero o al minuto raggiunto." if status == 429
            else f"API-Football ha restituito HTTP {status}."
        )
        raise HTTPException(status_code=safe, detail=message) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="API-Football temporaneamente irraggiungibile.") from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    result["match"] = {
        "id": match.id,
        "competition": match.competition,
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team,
        "away_team": match.away_team,
    }
    _CACHE[match_id] = (now, result)
    return {**result, "cache_hit": False}
