"""On-demand pre-match dossier with an explicit free-provider fallback."""
from datetime import datetime, timezone
from time import monotonic

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.collectors.api_football_provider import ApiFootballAccountSuspended, ApiFootballInvalidKey, ApiFootballProvider
from app.collectors.dossier_fallback import build_partial_dossier, competition_code
from app.collectors.football_data_provider import FootballDataProvider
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
        provider="api_football", usage_date=usage_date, calls=_PROVIDER_CALLS_PER_DOSSIER,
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
        raise HTTPException(status_code=429, detail="Budget prudenziale API-Football raggiunto: massimo 7 dossier completi al giorno per data UTC. La quota del provider resta separata.")


def _fallback_dossier(match: Match, reason: str) -> dict:
    if not settings.FOOTBALL_DATA_API_KEY:
        raise HTTPException(status_code=503, detail=f"API-Football non disponibile ({reason}). Configura FOOTBALL_DATA_API_KEY per ottenere il fallback gratuito di classifica e forma sintetica.")
    code = competition_code(match.competition)
    if not code:
        raise HTTPException(status_code=503, detail=f"API-Football non disponibile ({reason}). Il fallback football-data.org non riconosce la competizione {match.competition!r}.")
    allowed_competitions = {
        item.strip().upper()
        for item in settings.FOOTBALL_DATA_COMPETITIONS.split(",")
        if item.strip()
    }
    if code not in allowed_competitions:
        raise HTTPException(
            status_code=503,
            detail=f"Fallback non disponibile: {code} non è incluso in FOOTBALL_DATA_COMPETITIONS. Verifica anche la copertura del piano football-data.org.",
        )
    try:
        standings = FootballDataProvider(
            api_key=settings.FOOTBALL_DATA_API_KEY,
            competitions=settings.FOOTBALL_DATA_COMPETITIONS,
        ).get_standings(code)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        detail = ("football-data.org: chiave non valida." if status == 401
                  else "football-data.org: competizione non inclusa nel piano gratuito o accesso negato." if status == 403
                  else "football-data.org: limite gratuito raggiunto." if status == 429
                  else f"football-data.org ha restituito HTTP {status}.")
        raise HTTPException(status_code=503, detail=f"Fallback non disponibile. {detail} API-Football: {reason}") from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail=f"Entrambi i provider sono temporaneamente irraggiungibili. API-Football: {reason}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=f"Risposta football-data.org non valida o non coerente: {exc}") from exc
    provider = FootballDataProvider(
        api_key=settings.FOOTBALL_DATA_API_KEY,
        competitions=settings.FOOTBALL_DATA_COMPETITIONS,
    )
    recent_results = {"home": [], "away": []}
    recent_warnings = []
    if match.kickoff:
        for side, row in (
            ("home", next((item for item in standings.get("table", []) if item.get("team") and item.get("team_id") and item.get("team") == match.home_team), None)),
            ("away", next((item for item in standings.get("table", []) if item.get("team") and item.get("team_id") and item.get("team") == match.away_team), None)),
        ):
            if row is None:
                # Match names can differ from provider labels. Use the same
                # conservative normalized aliases as the dossier builder.
                from app.collectors.dossier_fallback import _team_key
                target = match.home_team if side == "home" else match.away_team
                row = next((item for item in standings.get("table", []) if item.get("team_id") and _team_key(item.get("team")) == _team_key(target)), None)
            if row is None:
                recent_warnings.append(f"Forma {side}: squadra non riconciliata con la classifica football-data.org.")
                continue
            try:
                recent_results[side] = provider.get_team_recent_matches(
                    int(row["team_id"]),
                    before=match.kickoff,
                    competition_code=code,
                )
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                recent_warnings.append(f"Forma {side}: football-data.org HTTP {status}.")
            except (httpx.HTTPError, ValueError) as exc:
                recent_warnings.append(f"Forma {side}: recupero risultati non riuscito ({type(exc).__name__}).")
    else:
        recent_warnings.append("Forma recente non disponibile: orario partita mancante.")
    result = build_partial_dossier({
        "id": match.id, "competition": match.competition,
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team, "away_team": match.away_team, "status": match.status,
    }, standings, fallback_reason=reason, recent_results=recent_results)
    result["coverage"]["warnings"].extend(recent_warnings)
    result["match"] = {
        "id": match.id, "competition": match.competition,
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team, "away_team": match.away_team, "status": match.status,
    }
    return result


@router.get("/{match_id}")
def get_pre_match_dossier(match_id: int, db: Session = Depends(get_db)):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Partita non trovata nel calendario locale.")
    cached = _CACHE.get(match_id)
    now = monotonic()
    if cached and now - cached[0] < _CACHE_TTL:
        return {**cached[1], "cache_hit": True}

    # Do not fail the whole dossier when API-Football is not configured.
    if not settings.API_FOOTBALL_KEY:
        result = _fallback_dossier(match, "API_FOOTBALL_KEY non configurata")
        _CACHE[match_id] = (now, result)
        return {**result, "cache_hit": False}

    # A previous request may already have opened the account-wide circuit.
    # Avoid reserving nine calls or touching API-Football again during cooldown.
    suspended, suspension_reason = ApiFootballProvider.suspension_state()
    if suspended:
        result = _fallback_dossier(match, suspension_reason or "Account API-Football sospeso")
        _CACHE[match_id] = (now, result)
        return {**result, "cache_hit": False}

    provider = ApiFootballProvider(settings.API_FOOTBALL_KEY)
    try:
        # API-Football's /status endpoint does not consume fixture quota.
        # Validate credentials before reserving nine calls for a dossier.
        provider.validate_credentials()
    except ApiFootballInvalidKey as exc:
        result = _fallback_dossier(match, str(exc))
    except ApiFootballAccountSuspended as exc:
        result = _fallback_dossier(match, str(exc))
    except ValueError as exc:
        result = _fallback_dossier(match, str(exc))
    else:
        _reserve_budget(db)
        provider_match = {
            "kickoff": match.kickoff.isoformat() if match.kickoff else None,
            "home_team": match.home_team, "away_team": match.away_team,
            "competition": match.competition,
        }
        try:
            result = provider.get_dossier(provider_match)
            except ApiFootballAccountSuspended as exc:
            result = _fallback_dossier(match, str(exc))
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status in {401, 403, 429} or status >= 500:
                result = _fallback_dossier(match, f"API-Football HTTP {status}")
            else:
                raise HTTPException(status_code=502, detail=f"API-Football ha restituito HTTP {status}.") from exc
        except httpx.HTTPError:
            result = _fallback_dossier(match, "API-Football temporaneamente irraggiungibile")
        except LookupError as exc:
            result = _fallback_dossier(match, str(exc))
        except ValueError as exc:
            result = _fallback_dossier(match, str(exc))

    result["match"] = {
        "id": match.id, "competition": match.competition,
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team, "away_team": match.away_team, "status": match.status,
    }
    _CACHE[match_id] = (now, result)
    return {**result, "cache_hit": False}
