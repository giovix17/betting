"""On-demand pre-match dossier assembled from verified provider data."""
from threading import Lock
from time import monotonic

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.collectors.api_football_provider import ApiFootballProvider
from app.config import settings
from app.database.db import get_db
from app.database.models import Match

router = APIRouter()
_CACHE: dict[int, tuple[float, dict]] = {}
_CACHE_TTL = 6 * 60 * 60
_LOCK = Lock()
_DAY_CALLS = 0
_DAY_STARTED = monotonic()
_MAX_DAILY_PROVIDER_CALLS = 70


def _reserve_budget() -> None:
    global _DAY_CALLS, _DAY_STARTED
    with _LOCK:
        now = monotonic()
        if now - _DAY_STARTED >= 86400:
            _DAY_CALLS = 0
            _DAY_STARTED = now
        if _DAY_CALLS + 9 > _MAX_DAILY_PROVIDER_CALLS:
            raise HTTPException(
                status_code=429,
                detail="Budget prudenziale API-Football raggiunto: massimo 7 dossier completi al giorno per istanza. La quota del provider resta separata.",
            )
        _DAY_CALLS += 9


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
    _reserve_budget()
    provider_match = {
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team,
        "away_team": match.away_team,
        "competition": match.competition,
    }
    try:
        result = ApiFootballProvider(settings.API_FOOTBALL_KEY).get_dossier(provider_match)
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
