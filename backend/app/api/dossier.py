"""On-demand pre-match dossier with an explicit free-provider fallback."""
from datetime import datetime, timedelta, timezone
import hashlib
import json

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.collectors.api_football_provider import ApiFootballAccountSuspended, ApiFootballInvalidKey, ApiFootballProvider
from app.collectors.dossier_fallback import build_partial_dossier, competition_code
from app.collectors.pitchapi_provider import PitchAPIError, PitchAPIProvider
from app.collectors.football_data_provider import FootballDataProvider
from app.config import settings
from app.database.db import get_db
from app.database.models import DossierCache, Match, ProviderDailyUsage

router = APIRouter()
_CACHE_TTL = 6 * 60 * 60
_MAX_DAILY_PROVIDER_CALLS = 70
_PROVIDER_CALLS_PER_DOSSIER = 9
_PITCHAPI_DAILY_CALL_LIMIT = 3000
_PITCHAPI_MAX_CALLS_PER_DOSSIER = 15
_DOSSIER_CACHE_SCHEMA = 2



def _match_signature(match: Match) -> str:
    """Invalidate a cached dossier whenever fixture identity or kickoff changes."""
    identity = {
        "schema": _DOSSIER_CACHE_SCHEMA,
        "providers": {
            "api_football": bool(settings.API_FOOTBALL_KEY),
            "football_data": bool(settings.FOOTBALL_DATA_API_KEY),
            "pitchapi": bool(settings.PITCHAPI_API_KEY),
        },
        "competition": match.competition,
        "kickoff": match.kickoff.isoformat() if match.kickoff else None,
        "home_team": match.home_team,
        "away_team": match.away_team,
        "status": match.status,
    }
    encoded = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _cache_ttl_for_match(match: Match, now: datetime | None = None) -> int:
    """Refresh near-kickoff dossiers more often so predicted lineups do not stay stale."""
    current = now or datetime.utcnow()
    kickoff = match.kickoff
    if current.tzinfo is not None:
        current = current.astimezone(timezone.utc).replace(tzinfo=None)
    if kickoff is None:
        return _CACHE_TTL
    if kickoff.tzinfo is not None:
        kickoff = kickoff.astimezone(timezone.utc).replace(tzinfo=None)
    hours_to_kickoff = abs((kickoff - current).total_seconds()) / 3600
    if hours_to_kickoff <= 3:
        return 10 * 60
    if hours_to_kickoff <= 24:
        return 30 * 60
    return _CACHE_TTL


def _get_cached_dossier(db: Session, match: Match, now: datetime | None = None) -> dict | None:
    current = now or datetime.utcnow()
    signature = _match_signature(match)
    cached = db.query(DossierCache).filter(
        DossierCache.match_id == match.id,
        DossierCache.match_signature == signature,
        DossierCache.expires_at > current,
    ).first()
    if cached is None:
        return None
    try:
        payload = json.loads(cached.payload_json)
    except (TypeError, ValueError):
        db.delete(cached)
        db.commit()
        return None
    return payload if isinstance(payload, dict) else None


def _store_dossier_cache(db: Session, match: Match, payload: dict, now: datetime | None = None) -> None:
    """Upsert one JSON dossier with a fixed TTL, shared by every backend instance."""
    current = now or datetime.utcnow()
    table = DossierCache.__table__
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert_statement = pg_insert(table)
    elif dialect == "sqlite":
        insert_statement = sqlite_insert(table)
    else:
        raise HTTPException(status_code=503, detail="Database dialect does not support persistent dossier cache upserts.")

    try:
        serialized = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        statement = insert_statement.values(
            match_id=match.id,
            match_signature=_match_signature(match),
            payload_json=serialized,
            expires_at=current + timedelta(seconds=_cache_ttl_for_match(match, current)),
            updated_at=current,
        ).on_conflict_do_update(
            index_elements=[table.c.match_id],
            set_={
                "match_signature": _match_signature(match),
                "payload_json": serialized,
                "expires_at": current + timedelta(seconds=_cache_ttl_for_match(match, current)),
                "updated_at": current,
            },
        )
        db.execute(statement)
        db.commit()
    except (TypeError, ValueError) as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail="Dossier response could not be serialized for persistent cache.") from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Persistent dossier cache could not be updated.") from exc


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


def _reserve_pitchapi_budget(db: Session, now: datetime | None = None) -> bool:
    """Reserve the worst-case request count atomically before calling PitchAPI."""
    usage_date = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date().isoformat()
    table = ProviderDailyUsage.__table__
    dialect = db.get_bind().dialect.name
    insert_statement = pg_insert(table) if dialect == "postgresql" else sqlite_insert(table) if dialect == "sqlite" else None
    if insert_statement is None:
        return False
    statement = insert_statement.values(
        provider="pitchapi", usage_date=usage_date, calls=_PITCHAPI_MAX_CALLS_PER_DOSSIER,
    ).on_conflict_do_update(
        index_elements=[table.c.provider, table.c.usage_date],
        set_={"calls": table.c.calls + _PITCHAPI_MAX_CALLS_PER_DOSSIER},
        where=table.c.calls + _PITCHAPI_MAX_CALLS_PER_DOSSIER <= _PITCHAPI_DAILY_CALL_LIMIT,
    ).returning(table.c.calls)
    try:
        reserved = db.execute(statement).scalar_one_or_none()
        db.commit()
        return reserved is not None
    except Exception:
        db.rollback()
        return False


def _attach_pitchapi_data(result: dict, match: Match, db: Session) -> dict:
    """Enrich the dossier with free-tier xG and lineup data when a key is configured."""
    if not settings.PITCHAPI_API_KEY:
        result["pitchapi"] = {"configured": False, "active": False, "status": "not_configured",
                              "note": "PitchAPI non configurato. La chiave gratuita abilita xG recenti e formazioni previste/confermate."}
        return result
    if not _reserve_pitchapi_budget(db):
        warning = "Budget giornaliero PitchAPI non disponibile o raggiunto: nessuna richiesta aggiuntiva è stata inviata."
        result["pitchapi"] = {"configured": True, "active": False, "status": "quota_limited", "warning": warning}
        result.setdefault("coverage", {}).setdefault("warnings", []).append(warning)
        return result
    provider_match = {"kickoff": match.kickoff.isoformat() if match.kickoff else None,
                      "home_team": match.home_team, "away_team": match.away_team,
                      "competition": match.competition}
    try:
        data = PitchAPIProvider(settings.PITCHAPI_API_KEY).get_dossier(provider_match)
    except (PitchAPIError, httpx.HTTPError, ValueError) as exc:
        warning = f"PitchAPI non disponibile: {str(exc)[:240]}"
        result["pitchapi"] = {"configured": True, "active": False, "status": "error", "warning": warning}
        result.setdefault("coverage", {}).setdefault("warnings", []).append(warning)
        return result
    result["pitchapi"] = {"configured": True, "active": True, "status": "available",
                          "provider": data.get("provider"), "match_id": data.get("match_id"),
                          "fetched_at": data.get("fetched_at")}
    coverage = result.setdefault("coverage", {})
    warnings = coverage.setdefault("warnings", [])
    pitch_lineups = data.get("lineups") or {}
    existing_lineups = result.get("lineups") or {}
    if pitch_lineups.get("status") in {"available", "predicted", "mixed", "partial"} and existing_lineups.get("status") != "available":
        result["lineups"] = pitch_lineups
        # A partial lineup is still real evidence for one side; represent the
        # completeness in lineups.status rather than hiding the entire section.
        coverage["lineups"] = pitch_lineups.get("status") in {"available", "predicted", "mixed", "partial"} and any(
            bool((pitch_lineups.get("teams") or {}).get(side, {}).get("startXI"))
            for side in ("home", "away")
        )
    elif pitch_lineups.get("status") == "unavailable":
        warnings.append(pitch_lineups.get("note") or "PitchAPI non ha restituito le formazioni.")
    xg_data = data.get("xg_data") or {}
    season_data = xg_data.pop("season_data", None) or {}
    result["xg_data"] = xg_data
    # Reuse the same free league-results response for useful pre-match context.
    # Never overwrite richer API-Football/football-data fields with a smaller sample.
    if season_data:
        if not coverage.get("team_statistics") and season_data.get("team_statistics"):
            result["team_statistics"] = season_data["team_statistics"]
            result["team_statistics_source"] = season_data.get("source")
            coverage["team_statistics"] = any(
                int((((season_data["team_statistics"].get(side) or {}).get("fixtures") or {}).get("played") or {}).get("total") or 0) > 0
                for side in ("home", "away")
            )
        if not coverage.get("standings") and season_data.get("standings"):
            result["standings"] = season_data["standings"]
            result["standings_source"] = season_data.get("source")
            result["standings_methodology"] = season_data.get("standings_methodology")
            coverage["standings"] = True
        if not coverage.get("head_to_head") and season_data.get("head_to_head"):
            result["head_to_head"] = season_data["head_to_head"]
            result["head_to_head_source"] = season_data.get("source")
            result["head_to_head_scope"] = "Solo incontri della stagione corrente nella stessa competizione"
            coverage["head_to_head"] = True
        current_form = result.setdefault("recent_form", {})
        pitch_form_used = False
        for side in ("home", "away"):
            incoming = (season_data.get("recent_form") or {}).get(side) or {}
            current = current_form.get(side) or {}
            if incoming.get("available") and len(incoming.get("matches") or []) > len(current.get("matches") or []):
                current_form[side] = incoming
                pitch_form_used = True
        if pitch_form_used:
            result["recent_form_source"] = season_data.get("source")
            coverage["recent_form"] = any(
                bool((current_form.get(side) or {}).get("available"))
                for side in ("home", "away")
            )
    # Partial xG is useful if the actual sample size is shown per team.
    coverage["xg"] = xg_data.get("status") in {"available", "partial"} and any(
        int(((xg_data.get("teams") or {}).get(side) or {}).get("matches_available") or 0) > 0
        for side in ("home", "away")
    )
    if xg_data.get("status") not in {"available", "partial"}:
        warnings.append(xg_data.get("note") or "Campione xG PitchAPI incompleto o non disponibile.")
    return result


def _fallback_dossier(match: Match, reason: str) -> dict:
    if not settings.FOOTBALL_DATA_API_KEY:
        if settings.PITCHAPI_API_KEY:
            match_payload = {"id": match.id, "competition": match.competition,
                             "kickoff": match.kickoff.isoformat() if match.kickoff else None,
                             "home_team": match.home_team, "away_team": match.away_team, "status": match.status}
            result = build_partial_dossier(match_payload,
                {"table": [], "competition": match.competition, "season": None},
                fallback_reason=reason, recent_results={"home": [], "away": []})
            result["source"] = "PitchAPI (dossier parziale)"
            result["fallback"]["provider"] = "PitchAPI"
            result["fallback"]["coverage"] = "lineups_and_recent_xg_when_covered"
            result["lineups"]["note"] = "Formazioni previste o confermate tramite PitchAPI, quando disponibili per la partita."
            result["injuries"]["note"] = "Non disponibile: PitchAPI non fornisce un feed infortuni verificato e nessuna fonte alternativa verificata è collegata."
            result["coverage"]["warnings"] = [
                f"API-Football non disponibile: {reason}",
                "FOOTBALL_DATA_API_KEY non configurata: classifica e forma risultati non disponibili.",
                "Indisponibili non disponibili: nessun feed alternativo verificato è collegato."]
            result["notice"] = "Dossier parziale: PitchAPI può fornire formazioni e xG descrittivi quando coperti. Non fornisce un feed infortuni né quote; i dati mancanti non vengono stimati. I termini PitchAPI consentono un ampio uso degli output API, anche commerciale e con redistribuzione, ma non concedono diritti esclusivi sui dati di terze parti. Verificare i diritti applicabili sui dati delle competizioni prima di qualsiasi distribuzione pubblica o commerciale."
            return result
        raise HTTPException(status_code=503, detail=f"API-Football non disponibile ({reason}). Configura FOOTBALL_DATA_API_KEY oppure PITCHAPI_API_KEY per il dossier alternativo gratuito.")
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
    cached = _get_cached_dossier(db, match)
    if cached is not None:
        return {**cached, "cache_hit": True}

    # Do not fail the whole dossier when API-Football is not configured.
    if not settings.API_FOOTBALL_KEY:
        result = _fallback_dossier(match, "API_FOOTBALL_KEY non configurata")
        _attach_pitchapi_data(result, match, db)
        _store_dossier_cache(db, match, result)
        return {**result, "cache_hit": False}

    # A previous request may already have opened the account-wide circuit.
    # Avoid reserving nine calls or touching API-Football again during cooldown.
    suspended, suspension_reason = ApiFootballProvider.suspension_state()
    if suspended:
        result = _fallback_dossier(match, suspension_reason or "Account API-Football sospeso")
        _attach_pitchapi_data(result, match, db)
        _store_dossier_cache(db, match, result)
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
    _attach_pitchapi_data(result, match, db)
    _store_dossier_cache(db, match, result)
    return {**result, "cache_hit": False}
