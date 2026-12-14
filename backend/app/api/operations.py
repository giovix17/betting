"""Operational visibility and explicit, quota-conscious live data probes.

Secret values are never returned. Provider reachability is only marked after a
real upstream response succeeds; demo/mock data never enters this endpoint.
"""
from datetime import datetime, timedelta
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.collectors.football_data_provider import FootballDataProvider
from app.collectors.api_football_provider import ApiFootballInvalidKey, ApiFootballProvider
from app.collectors.sisal_odds_feed import SisalOddsFeed
from app.config import settings
from app.database.db import get_db
from app.database.models import HistoricalMatch, Match, OddsSnapshot

router = APIRouter()

_PROBE_COOLDOWN_SECONDS = 900
_LAST_PROBE_AT = 0.0
_PROBE_LOCK = Lock()
_LAST_PROBE_SUMMARY: dict | None = None


def _provider_state(enabled: bool, credential_present: bool, *, mode_enabled: bool = True) -> str:
    if not enabled:
        return "disabled"
    if not credential_present:
        return "missing_credentials"
    return "configured_not_probed" if mode_enabled else "configured_but_mode_disabled"


def _claim_probe_slot(now: float | None = None) -> int:
    """Atomically enforce a 15-minute per-process cooldown to protect API quotas."""
    global _LAST_PROBE_AT
    current = monotonic() if now is None else now
    with _PROBE_LOCK:
        remaining = _PROBE_COOLDOWN_SECONDS - (current - _LAST_PROBE_AT)
        if _LAST_PROBE_AT and remaining > 0:
            return int(remaining) + 1
        _LAST_PROBE_AT = current
        return 0


def _save_odds_observations(db: Session, items: list[dict], fetched_at: datetime) -> tuple[int, int]:
    """Append changed observations only; never manufacture missing selections."""
    from app.api.odds import _observation_changed, _snapshot_key

    event_ids = {str(item.get("event_id")) for item in items if item.get("event_id")}
    latest_by_key = {}
    if event_ids:
        existing = (
            db.query(OddsSnapshot)
            .filter(OddsSnapshot.event_id.in_(event_ids))
            .order_by(OddsSnapshot.fetched_at.desc())
            .limit(25000)
            .all()
        )
        for row in existing:
            latest_by_key.setdefault(
                _snapshot_key(row.event_id, row.bookmaker, row.market, row.selection, row.line),
                row,
            )

    pending = []
    seen = set()
    skipped = 0
    for item in items:
        event_id = item.get("event_id")
        if not event_id:
            skipped += 1
            continue
        key = _snapshot_key(
            str(event_id), item["bookmaker"], item["market"], item["selection"], item.get("line")
        )
        if key in seen:
            continue
        seen.add(key)
        if not _observation_changed(latest_by_key.get(key), item):
            skipped += 1
            continue
        kickoff = None
        if item.get("commence_time"):
            try:
                kickoff = datetime.fromisoformat(item["commence_time"].replace("Z", "+00:00")).replace(tzinfo=None)
            except (TypeError, ValueError):
                kickoff = None
        pending.append(OddsSnapshot(
            event_id=str(event_id),
            event=item.get("event") or "Unknown event",
            league=item.get("league"),
            commence_time=kickoff,
            market=item["market"],
            line=item.get("line"),
            scope=item.get("scope", "match"),
            period=item.get("period", "full_time"),
            selection=item["selection"],
            bookmaker=item["bookmaker"],
            bookmaker_family=item.get("bookmaker_family"),
            bookmaker_country=item.get("bookmaker_country"),
            is_exchange=bool(item.get("is_exchange", False)),
            derived_from=item.get("derived_from"),
            playable_it=bool(item.get("playable_it", False)),
            odds=item["odds"],
            last_update=item.get("last_update"),
            age_seconds=item.get("age_seconds"),
            is_stale=item.get("is_stale", True),
            source=item.get("source") or "odss-api.com",
            fetched_at=fetched_at,
        ))
    if pending:
        db.add_all(pending)
    return len(pending), skipped


def _safe_provider_error(exc: Exception) -> dict:
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        upstream_hint = ""
        if status == 400:
            try:
                payload = exc.response.json()
                upstream_hint = str(payload.get("message") or payload.get("error") or "")[:240]
            except (ValueError, AttributeError):
                upstream_hint = ""
        detail_suffix = f": {upstream_hint}" if upstream_hint else "."
        message = (
            "Credenziali o permessi non validi." if status in {401, 403}
            else "Limite richieste raggiunto." if status == 429
            else f"Richiesta non valida (HTTP 400){detail_suffix}" if status == 400
            else f"Il provider ha restituito HTTP {status}."
        )
        return {"status": "error", "http_status": status, "message": message}
    if isinstance(exc, httpx.HTTPError):
        return {"status": "error", "message": "Provider temporaneamente irraggiungibile."}
    return {"status": "error", "message": "Risposta del provider non valida o non elaborabile."}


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
    odds_unknown_age = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.age_seconds.is_(None))
        .scalar()
        or 0
    )
    odds_not_playable_it = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.playable_it.is_(False))
        .scalar()
        or 0
    )
    odds_sisal = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.bookmaker == "sisal")
        .scalar()
        or 0
    )
    duplicate_match_groups = (
        db.query(Match.competition, Match.kickoff, Match.home_team, Match.away_team, func.count(Match.id))
        .group_by(Match.competition, Match.kickoff, Match.home_team, Match.away_team)
        .having(func.count(Match.id) > 1)
        .all()
    )
    duplicate_match_rows = sum(max(0, int(row[4]) - 1) for row in duplicate_match_groups)
    stale_ratio_pct = round((odds_stale / odds_total) * 100, 1) if odds_total else None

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
    last_probe = _LAST_PROBE_SUMMARY
    api_football_probe = (last_probe or {}).get("api_football", {})
    api_football_provider = api_football_probe.get("status") or _provider_state(True, bool(settings.API_FOOTBALL_KEY))

    warnings = []
    if settings.DATA_MODE == "MOCK":
        warnings.append("DATA_MODE=MOCK: match data is synthetic and must not be used for decisions.")
    if settings.DATA_MODE == "DISABLED":
        warnings.append("Live match collection is disabled.")
    if match_provider == "missing_credentials":
        warnings.append("FOOTBALL_DATA_API_KEY is missing; live fixtures/results cannot be fetched.")
    if odds_provider == "missing_credentials":
        warnings.append("ODDS_API_KEY is missing; the configured odds aggregator cannot be queried.")
    if api_football_provider == "missing_credentials":
        warnings.append("API_FOOTBALL_KEY is missing; the pre-match dossier cannot retrieve enriched fixture data.")
    elif api_football_provider == "invalid_credentials":
        warnings.append("API_FOOTBALL_KEY is present but API-Football rejected it. Check the API-Sports dashboard key and Render environment value.")
    elif api_football_provider == "forbidden":
        warnings.append("API-Football rejected the status check with HTTP 403. Check account status, subscription and API access permissions.")
    elif api_football_provider == "error":
        warnings.append("API-Football credential preflight failed. See the latest probe result for the provider diagnostic.")
    if duplicate_match_rows:
        warnings.append(f"Rilevate {duplicate_match_rows} righe partita duplicate con stessa competizione, orario e squadre; verifica l'identità degli eventi prima di associare quote.")
    if odds_unknown_age:
        warnings.append(f"{odds_unknown_age} osservazioni quote non hanno un'età verificabile e non dovrebbero essere usate nei confronti di freschezza.")
    if odds_not_playable_it:
        warnings.append(f"{odds_not_playable_it} osservazioni archiviate non risultano esplicitamente giocabili in Italia e sono escluse dai confronti.")
    if odds_total and odds_sisal < odds_total:
        warnings.append("L'archivio contiene osservazioni di operatori diversi da Sisal: non vengono usate nella vista consumer limitata a Sisal.")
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
            "pre_match_dossier": {
                "provider": "API-Football v3",
                "status": api_football_provider,
                "credential_configured": bool(settings.API_FOOTBALL_KEY),
                "quota_policy": {
                    "estimated_provider_calls_per_dossier": 9,
                    "maximum_dossiers_per_process_day": 7,
                    "cache_ttl_seconds": 21600,
                    "automatic_polling": False,
                },
                "coverage_note": "Fixture matching, lineups, injuries, head-to-head, standings and team statistics when supplied by the free-plan coverage; xG is not included in this dossier.",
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
            "odds_snapshots_unknown_age": odds_unknown_age,
            "odds_snapshots_not_playable_it": odds_not_playable_it,
            "odds_snapshots_sisal": odds_sisal,
            "odds_stale_ratio_pct": stale_ratio_pct,
            "duplicate_match_groups": len(duplicate_match_groups),
            "duplicate_match_rows": duplicate_match_rows,
            "latest_odds_observation_at": latest_odds.isoformat() + "Z" if latest_odds else None,
            "latest_match_kickoff_at": latest_match.isoformat() + "Z" if latest_match else None,
            "odds_sources": odds_sources,
        },
        "last_probe": last_probe,
        "capabilities": {
            "provider_reachability_verified": bool(last_probe and (
                last_probe.get("fixtures_and_results", {}).get("status") == "reachable"
                or last_probe.get("sisal_odds", {}).get("status") == "reachable"
                or last_probe.get("api_football", {}).get("status") == "reachable"
            )),
            "value_scanner_enabled": False,
            "bet_builder_enabled": False,
            "model_predictions_validated": False,
            "note": "La verifica provider riguarda l'ultima prova esplicita in questo processo; dopo un riavvio è necessario ripetere il controllo. Credenziali configurate non equivalgono a provider raggiungibili.",
        },
        "warnings": warnings,
    }


@router.post("/probe")
def probe_live_data(db: Session = Depends(get_db)):
    """Explicitly test configured providers and persist valid live observations.

    At most one probe every 15 minutes per process. One odds request (1X2,
    capped at 1,000 records) and one fixtures request for the next seven days.
    """
    global _LAST_PROBE_SUMMARY
    retry_after = _claim_probe_slot()
    if retry_after:
        raise HTTPException(
            status_code=429,
            detail=f"Controllo già eseguito di recente. Riprova tra circa {retry_after} secondi.",
            headers={"Retry-After": str(retry_after)},
        )

    report = {
        "checked_at": datetime.utcnow().isoformat() + "Z",
        "cooldown_seconds": _PROBE_COOLDOWN_SECONDS,
        "fixtures_and_results": {"status": "skipped", "message": "Modalità LIVE o credenziale non configurata."},
        "sisal_odds": {"status": "skipped", "message": "Credenziale non configurata."},
        "api_football": {"status": "missing_credentials", "message": "API_FOOTBALL_KEY non configurata."},
    }

    # API-Football /status validates the actual key without consuming fixture quota.
    # This is deliberately separate from a dossier request: no nine-call budget is reserved.
    if settings.API_FOOTBALL_KEY:
        try:
            ApiFootballProvider(settings.API_FOOTBALL_KEY).validate_credentials()
            report["api_football"] = {
                "status": "reachable",
                "message": "API-Football ha accettato la chiave e restituito lo stato account.",
                "source": "API-Football v3 /status",
                "quota_consumed": 0,
            }
        except ApiFootballInvalidKey as exc:
            report["api_football"] = {"status": "invalid_credentials", "message": str(exc), "quota_consumed": 0}
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            state = "invalid_credentials" if status == 401 else "forbidden" if status == 403 else "error"
            report["api_football"] = {
                "status": state,
                "http_status": status,
                "message": "API-Football ha rifiutato la richiesta di stato (HTTP %s). Controlla chiave, account e permessi." % status,
                "quota_consumed": 0,
            }
        except httpx.HTTPError as exc:
            report["api_football"] = {
                "status": "error",
                "message": "API-Football non raggiungibile durante il controllo credenziali (%s)." % type(exc).__name__,
                "quota_consumed": 0,
            }
        except ValueError as exc:
            report["api_football"] = {"status": "error", "message": str(exc)[:500], "quota_consumed": 0}

    if settings.DATA_MODE == "LIVE" and settings.FOOTBALL_DATA_API_KEY:
        try:
            target_date = datetime.now(ZoneInfo("Europe/Rome")).date()
            date_to = target_date + timedelta(days=6)
            result = FootballDataProvider(
                api_key=settings.FOOTBALL_DATA_API_KEY,
                competitions=settings.FOOTBALL_DATA_COMPETITIONS,
            ).get_matches(target_date, date_to)
            for item in result["items"]:
                values = {
                    key: value for key, value in item.items()
                    if key in {"id", "competition", "season", "date", "kickoff", "home_team", "away_team", "status"}
                }
                if values.get("kickoff") and values["kickoff"].tzinfo:
                    values["kickoff"] = values["kickoff"].replace(tzinfo=None)
                db.merge(Match(**values))
            db.commit()
            report["fixtures_and_results"] = {
                "status": "reachable",
                "matches_received": len(result["items"]),
                "matches_persisted": len(result["items"]),
                "source": "football-data.org",
                "requested_date": target_date.isoformat(),
                "requested_date_to": date_to.isoformat(),
                "coverage_note": result["coverage_note"],
            }
        except Exception as exc:
            db.rollback()
            report["fixtures_and_results"] = _safe_provider_error(exc)

    if settings.ODDS_API_KEY:
        try:
            result = SisalOddsFeed(
                api_key=settings.ODDS_API_KEY,
                bookmakers=settings.ODDS_API_BOOKMAKERS,
                base_url=settings.ODDS_API_BASE_URL,
            ).get_odds(markets="1x2", limit=1000)
            saved, skipped = _save_odds_observations(db, result["items"], datetime.utcnow())
            db.commit()
            report["sisal_odds"] = {
                "status": "reachable",
                "quotes_received": len(result["items"]),
                "snapshots_saved": saved,
                "unchanged_or_invalid_skipped": skipped,
                "source": "odss-api.com",
                "rate_limit_remaining": result.get("rate_limit_remaining"),
                "rate_limit_reset": result.get("rate_limit_reset"),
                "license_notice": result.get("license_notice"),
            }
        except Exception as exc:
            db.rollback()
            report["sisal_odds"] = _safe_provider_error(exc)

    _LAST_PROBE_SUMMARY = report
    return report
