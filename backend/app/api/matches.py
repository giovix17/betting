from datetime import datetime, timedelta
import re
import unicodedata
from time import monotonic
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import get_db
from app.database.models import Match
from app.collectors.mock_provider import MockDataProvider
from app.collectors.football_data_provider import FootballDataProvider

router = APIRouter()
_STANDINGS_CACHE: dict[str, tuple[float, dict]] = {}
_STANDINGS_TTL_SECONDS = 6 * 60 * 60


def _fixture_text_key(value: str | None) -> str:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    normalized = "".join(char for char in normalized if not unicodedata.combining(char)).lower()
    return re.sub(r"[^a-z0-9]", "", normalized)


def _fixture_identity(item: dict) -> tuple | None:
    kickoff = item.get("kickoff")
    home = _fixture_text_key(item.get("home_team"))
    away = _fixture_text_key(item.get("away_team"))
    competition = _fixture_text_key(item.get("competition"))
    if not item.get("id") or not kickoff or not home or not away or not competition:
        return None
    if isinstance(kickoff, str):
        try:
            kickoff = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(kickoff, datetime):
        return None
    if kickoff.tzinfo:
        # Compare absolute instants: stripping offsets would collapse distinct kickoffs.
        kickoff = kickoff.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    # Minute precision tolerates formatting differences, not materially different kickoffs.
    return competition, kickoff.replace(second=0, microsecond=0), home, away


def _deduplicate_fixtures(items: list[dict]) -> tuple[list[dict], dict]:
    unique = []
    seen_ids = set()
    seen_fixtures = set()
    duplicate_ids = 0
    duplicate_fixtures = 0
    invalid_identity = 0
    for item in items:
        identity = _fixture_identity(item)
        if identity is None:
            invalid_identity += 1
            continue
        provider_id = str(item["id"])
        if provider_id in seen_ids:
            duplicate_ids += 1
            continue
        if identity in seen_fixtures:
            duplicate_fixtures += 1
            continue
        seen_ids.add(provider_id)
        seen_fixtures.add(identity)
        unique.append(item)
    return unique, {
        "received": len(items),
        "unique": len(unique),
        "duplicate_provider_ids_removed": duplicate_ids,
        "duplicate_fixture_keys_removed": duplicate_fixtures,
        "invalid_identity_removed": invalid_identity,
    }


def _persist_matches(db: Session, items: list[dict]) -> list[dict]:
    """Upsert by provider ID, then reconcile an existing canonical fixture identity."""
    persisted = []
    for original in items:
        match_data = dict(original)
        db_values = {key: value for key, value in match_data.items() if key in {
            "id", "competition", "season", "date", "kickoff", "home_team", "away_team", "status",
            "source", "source_updated_at",
        }}
        for timestamp_field in ("kickoff", "source_updated_at"):
            timestamp_value = db_values.get(timestamp_field)
            if isinstance(timestamp_value, str):
                try:
                    timestamp_value = datetime.fromisoformat(timestamp_value.replace("Z", "+00:00"))
                except ValueError:
                    timestamp_value = None
                db_values[timestamp_field] = timestamp_value
            if isinstance(timestamp_value, datetime) and timestamp_value.tzinfo:
                db_values[timestamp_field] = timestamp_value.astimezone(ZoneInfo("UTC")).replace(tzinfo=None)

        row = db.get(Match, int(db_values["id"]))
        if row is None:
            kickoff = db_values.get("kickoff")
            if kickoff is not None:
                candidates = (
                    db.query(Match)
                    .filter(
                        Match.competition == db_values.get("competition"),
                        Match.kickoff >= kickoff - timedelta(minutes=1),
                        Match.kickoff <= kickoff + timedelta(minutes=1),
                    )
                    .all()
                )
                target_identity = (
                    _fixture_text_key(db_values.get("competition")),
                    kickoff.replace(second=0, microsecond=0),
                    _fixture_text_key(db_values.get("home_team")),
                    _fixture_text_key(db_values.get("away_team")),
                )
                row = next((candidate for candidate in candidates if _fixture_identity({
                    "id": candidate.id,
                    "competition": candidate.competition,
                    "kickoff": candidate.kickoff,
                    "home_team": candidate.home_team,
                    "away_team": candidate.away_team,
                }) == target_identity), None)

        if row is None:
            row = Match(**db_values)
            db.add(row)
        else:
            for key, value in db_values.items():
                if key != "id":
                    setattr(row, key, value)
            match_data["id"] = row.id
        persisted.append(match_data)

    db.commit()
    return persisted


def _cached_calendar_fallback(db: Session, date_from, date_to, reason: str):
    """Return previously persisted fixtures with an explicit stale-cache label."""
    start = datetime.combine(date_from, datetime.min.time())
    end = datetime.combine(date_to + timedelta(days=1), datetime.min.time())
    rows = (
        db.query(Match)
        .filter(Match.kickoff >= start, Match.kickoff < end)
        .order_by(Match.kickoff.asc(), Match.competition.asc(), Match.home_team.asc())
        .limit(1000)
        .all()
    )
    if not rows:
        return None
    return {
        "items": [{
            "id": row.id,
            "competition": row.competition,
            "season": row.season,
            "date": row.date.isoformat() if row.date else None,
            "kickoff": row.kickoff.isoformat() if row.kickoff else None,
            "home_team": row.home_team,
            "away_team": row.away_team,
            "status": row.status,
            "source": row.source or "unknown",
            "source_updated_at": row.source_updated_at.isoformat() + "Z" if row.source_updated_at else None,
            "is_stale": True,
        } for row in rows],
        "source": "local_database_cache",
        "latest_source_updated_at": max((row.source_updated_at for row in rows if row.source_updated_at), default=None).isoformat() + "Z" if any(row.source_updated_at for row in rows) else None,
        "data_mode": "STALE_CACHE",
        "is_stale": True,
        "upstream_error": reason,
        "warning": "Calendario del provider non raggiungibile. Sono mostrate solo partite già salvate localmente; ogni fixture conserva la propria fonte e l'ultimo timestamp ricevuto quando disponibile. La cache è comunque marcata obsoleta.",
        "coverage_note": "Fallback locale: nessuna nuova partita è stata scaricata in questa richiesta.",
    }

def _live_calendar(date_from, date_to, db: Session):
    if not settings.FOOTBALL_DATA_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="FOOTBALL_DATA_API_KEY non configurata nel backend Render.",
        )
    try:
        result = FootballDataProvider(
            api_key=settings.FOOTBALL_DATA_API_KEY,
            competitions=settings.FOOTBALL_DATA_COMPETITIONS,
        ).get_matches(date_from, date_to)
    except httpx.HTTPStatusError as exc:
        upstream_status = exc.response.status_code
        upstream_hint = ""
        if upstream_status == 400:
            try:
                payload = exc.response.json()
                upstream_hint = str(payload.get("message") or payload.get("error") or "")[:240]
            except (ValueError, AttributeError):
                upstream_hint = ""
        reason = f"football-data.org HTTP {upstream_status}" + (f": {upstream_hint}" if upstream_hint else "")
        cached = _cached_calendar_fallback(db, date_from, date_to, reason)
        if cached:
            return cached
        safe_status = 503 if upstream_status in {401, 403, 429} else 502
        message = {
            400: "football-data.org: richiesta non valida" + (f" ({upstream_hint})" if upstream_hint else ". Controlla i filtri inviati."),
            401: "football-data.org: chiave API non valida.",
            403: "football-data.org: risorsa o competizione non inclusa nel piano della chiave.",
            429: "football-data.org: limite gratuito di richieste raggiunto. Attendi il reset.",
        }.get(upstream_status, f"football-data.org ha restituito HTTP {upstream_status}.")
        raise HTTPException(status_code=safe_status, detail=message) from exc
    except httpx.HTTPError as exc:
        cached = _cached_calendar_fallback(db, date_from, date_to, "football-data.org temporaneamente irraggiungibile")
        if cached:
            return cached
        raise HTTPException(status_code=502, detail="football-data.org temporaneamente irraggiungibile e nessuna partita è presente nella cache locale.") from exc
    unique_items, quality = _deduplicate_fixtures(result.get("items") or [])
    result["items"] = _persist_matches(db, unique_items)
    result["data_quality"] = quality
    return result


@router.get("/stored-calendar")
def get_stored_calendar(
    days: int = Query(default=7, ge=1, le=15),
    db: Session = Depends(get_db),
):
    """Read previously persisted fixtures without making a provider request."""
    target_date = datetime.now(ZoneInfo("Europe/Rome")).date()
    date_to = target_date + timedelta(days=days - 1)
    start = datetime.combine(target_date, datetime.min.time(), tzinfo=ZoneInfo("Europe/Rome")).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    end = datetime.combine(date_to + timedelta(days=1), datetime.min.time(), tzinfo=ZoneInfo("Europe/Rome")).astimezone(ZoneInfo("UTC")).replace(tzinfo=None)
    rows = (
        db.query(Match)
        .filter(Match.kickoff >= start, Match.kickoff < end)
        .order_by(Match.kickoff.asc(), Match.competition.asc(), Match.home_team.asc())
        .limit(1000)
        .all()
    )
    latest_update = max((row.source_updated_at for row in rows if row.source_updated_at), default=None)
    now_utc = datetime.utcnow()
    items = [{
        "id": row.id,
        "competition": row.competition,
        "season": row.season,
        "date": row.date.isoformat() if row.date else None,
        "kickoff": row.kickoff.isoformat() + "Z" if row.kickoff else None,
        "home_team": row.home_team,
        "away_team": row.away_team,
        "status": row.status,
        "source": row.source or "unknown",
        "source_updated_at": row.source_updated_at.isoformat() + "Z" if row.source_updated_at else None,
        "is_stale": row.source_updated_at is None or row.source_updated_at < now_utc - timedelta(hours=24),
    } for row in rows]
    stale = not items or all(item["is_stale"] for item in items)
    return {
        "items": items,
        "count": len(items),
        "source": "local_database_archive",
        "data_mode": "LOCAL_ARCHIVE",
        "is_stale": stale,
        "latest_source_updated_at": latest_update.isoformat() + "Z" if latest_update else None,
        "date_from": target_date.isoformat(),
        "date_to": date_to.isoformat(),
        "message": None if items else "Archivio partite vuoto per il periodo selezionato. Usa l'acquisizione live per scaricare nuove fixture.",
        "provider_calls": 0,
    }


@router.get("/today")
def get_today_matches(db: Session = Depends(get_db)):
    target_date = datetime.now(ZoneInfo("Europe/Rome")).date()
    if settings.DATA_MODE == "DISABLED":
        return {"items": [], "data_mode": "DISABLED", "message": "Calendario live disabilitato. Imposta DATA_MODE=LIVE."}
    if settings.DATA_MODE == "LIVE":
        return _live_calendar(target_date, target_date, db)
    matches = MockDataProvider().get_matches()
    return {"items": matches, "data_mode": "MOCK", "warning": "Dati sintetici demo: non usarli per analisi o decisioni."}


@router.get("/calendar")
def get_calendar(
    days: int = Query(default=7, ge=1, le=15),
    db: Session = Depends(get_db),
):
    """Upcoming fixtures window, ordered by kickoff in the provider and UI."""
    target_date = datetime.now(ZoneInfo("Europe/Rome")).date()
    date_to = target_date + timedelta(days=days - 1)
    if settings.DATA_MODE == "DISABLED":
        return {
            "items": [],
            "data_mode": "DISABLED",
            "date_from": target_date.isoformat(),
            "date_to": date_to.isoformat(),
            "message": "Calendario live disabilitato. Imposta DATA_MODE=LIVE.",
        }
    if settings.DATA_MODE == "LIVE":
        result = _live_calendar(target_date, date_to, db)
        result["date_from"] = target_date.isoformat()
        result["date_to"] = date_to.isoformat()
        return result
    matches = MockDataProvider().get_matches()
    return {
        "items": matches,
        "data_mode": "MOCK",
        "date_from": target_date.isoformat(),
        "date_to": date_to.isoformat(),
        "warning": "Dati sintetici demo: non usare per analisi o decisioni.",
    }


@router.get("/standings/{competition_code}")
def get_competition_standings(competition_code: str, db: Session = Depends(get_db)):
    """Fetch free-tier league table only on demand; cache for six hours."""
    if settings.DATA_MODE != "LIVE" or not settings.FOOTBALL_DATA_API_KEY:
        raise HTTPException(status_code=503, detail="Classifiche live non disponibili: configura la fonte football-data.org in modalità LIVE.")
    code = competition_code.strip().upper()
    cached = _STANDINGS_CACHE.get(code)
    now = monotonic()
    if cached and now - cached[0] < _STANDINGS_TTL_SECONDS:
        return {**cached[1], "cache_hit": True}
    try:
        result = FootballDataProvider(
            api_key=settings.FOOTBALL_DATA_API_KEY,
            competitions=settings.FOOTBALL_DATA_COMPETITIONS,
        ).get_standings(code)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        safe_status = 503 if status in {401, 403, 429} else 502
        message = "Chiave o permessi non validi per le classifiche." if status in {401, 403} else "Limite gratuito del provider raggiunto." if status == 429 else f"Provider classifiche HTTP {status}."
        raise HTTPException(status_code=safe_status, detail=message) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Fonte classifiche temporaneamente irraggiungibile.") from exc
    _STANDINGS_CACHE[code] = (now, result)
    return {**result, "cache_hit": False}


@router.get("/{match_id}/analysis")
def get_match_analysis(match_id: int, db: Session = Depends(get_db)):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Partita non trovata.")
    raise HTTPException(
        status_code=501,
        detail="Statistiche avanzate, infortuni e formazioni non sono ancora fornite dalla fonte collegata.",
    )
