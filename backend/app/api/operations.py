"""Operational visibility and explicit, quota-conscious live data probes.

Secret values are never returned. Provider reachability is only marked after a
real upstream response succeeds; demo/mock data never enters this endpoint.
"""
from datetime import datetime, timedelta, timezone
import json
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, or_
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.collectors.api_football_provider import ApiFootballAccountSuspended, ApiFootballInvalidKey, ApiFootballProvider
from app.collectors.football_data_provider import FootballDataProvider
from app.collectors.sisal_odds_feed import SisalOddsFeed
from app.collectors.provider_registry import build_provider_registry
from app.config import settings
from app.database.db import get_db
from app.database.models import HistoricalMatch, Match, OddsSnapshot, ProviderDailyUsage, ProviderMonthlyUsage, ProviderProbeStatus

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



_ODDS_PROVIDER_DAILY_LIMIT = 14
_ODDS_PROVIDER_MONTHLY_LIMIT = 450


def _reserve_sisal_odds_probe_budget(db: Session, now: datetime | None = None) -> dict:
    """Reserve one aggregator request atomically, shared across workers and restarts.

    The 450/month ceiling is deliberately below the previously documented
    500-request free allowance, leaving a 10% safety buffer. A 15/day cap
    prevents a burst from exhausting the monthly allowance early.
    """
    current = now or datetime.utcnow()
    usage_date = current.date().isoformat()
    usage_month = current.strftime("%Y-%m")
    daily_table = ProviderDailyUsage.__table__
    monthly_table = ProviderMonthlyUsage.__table__
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        daily_insert, monthly_insert = pg_insert(daily_table), pg_insert(monthly_table)
    elif dialect == "sqlite":
        daily_insert, monthly_insert = sqlite_insert(daily_table), sqlite_insert(monthly_table)
    else:
        raise HTTPException(status_code=503, detail="Database dialect does not support atomic provider quota reservations.")

    try:
        daily_result = db.execute(
            daily_insert.values(provider="odds_aggregator", usage_date=usage_date, calls=1)
            .on_conflict_do_update(
                index_elements=[daily_table.c.provider, daily_table.c.usage_date],
                set_={"calls": daily_table.c.calls + 1},
                where=daily_table.c.calls < _ODDS_PROVIDER_DAILY_LIMIT,
            ).returning(daily_table.c.calls)
        ).scalar_one_or_none()
        if daily_result is None:
            db.rollback()
            raise HTTPException(status_code=429, detail="Limite prudenziale raggiunto: massimo 14 richieste quote al giorno. Riprova domani.")
        monthly_result = db.execute(
            monthly_insert.values(provider="odds_aggregator", usage_month=usage_month, calls=1)
            .on_conflict_do_update(
                index_elements=[monthly_table.c.provider, monthly_table.c.usage_month],
                set_={"calls": monthly_table.c.calls + 1},
                where=monthly_table.c.calls < _ODDS_PROVIDER_MONTHLY_LIMIT,
            ).returning(monthly_table.c.calls)
        ).scalar_one_or_none()
        if monthly_result is None:
            db.rollback()
            raise HTTPException(status_code=429, detail="Budget prudenziale mensile quote raggiunto (450 richieste). La chiamata al provider non è stata effettuata.")
        db.commit()
        return {
            "daily_calls_reserved": int(daily_result),
            "daily_limit": _ODDS_PROVIDER_DAILY_LIMIT,
            "monthly_calls_reserved": int(monthly_result),
            "monthly_limit": _ODDS_PROVIDER_MONTHLY_LIMIT,
            "usage_date": usage_date,
            "usage_month": usage_month,
        }
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail="Impossibile verificare il budget quote persistente sul database.") from exc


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
                _snapshot_key(row.event_id, row.bookmaker, row.market, row.selection, row.line, row.scope, row.period),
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
            str(event_id), item["bookmaker"], item["market"], item["selection"], item.get("line"),
            item.get("scope", "match"), item.get("period", "full_time")
        )
        if key in seen:
            continue
        seen.add(key)
        if not _observation_changed(latest_by_key.get(key), item):
            skipped += 1
            continue
        raw_kickoff = item.get("commence_time")
        try:
            kickoff = datetime.fromisoformat(str(raw_kickoff).replace("Z", "+00:00"))
            # Database timestamps are stored naive UTC; converting before
            # dropping tzinfo avoids silently shifting non-UTC kickoffs.
            if kickoff.tzinfo is None:
                kickoff = kickoff.replace(tzinfo=timezone.utc)
            kickoff = kickoff.astimezone(timezone.utc).replace(tzinfo=None)
        except (TypeError, ValueError):
            # A quote without a parseable kickoff cannot be safely joined to
            # a fixture or used for closing-line calculations.
            skipped += 1
            continue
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
            suspension_known=bool(item.get("suspension_known", False)),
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


def _persist_fixture_observations(db: Session, items: list[dict]) -> int:
    """Persist fixtures with provider provenance and absolute UTC timestamps."""
    saved = 0
    for item in items:
        required = ("id", "competition", "kickoff", "home_team", "away_team")
        if any(item.get(key) in (None, "") for key in required):
            continue
        kickoff = item["kickoff"]
        if isinstance(kickoff, str):
            try:
                kickoff = datetime.fromisoformat(kickoff.replace("Z", "+00:00"))
            except ValueError:
                continue
        if not isinstance(kickoff, datetime):
            continue
        if kickoff.tzinfo is None:
            kickoff = kickoff.replace(tzinfo=timezone.utc)
        kickoff = kickoff.astimezone(timezone.utc).replace(tzinfo=None)
        source_updated_at = item.get("source_updated_at")
        if isinstance(source_updated_at, str):
            try:
                source_updated_at = datetime.fromisoformat(source_updated_at.replace("Z", "+00:00"))
            except ValueError:
                source_updated_at = None
        if isinstance(source_updated_at, datetime):
            if source_updated_at.tzinfo is None:
                source_updated_at = source_updated_at.replace(tzinfo=timezone.utc)
            source_updated_at = source_updated_at.astimezone(timezone.utc).replace(tzinfo=None)
        else:
            source_updated_at = None
        values = {
            "id": int(item["id"]),
            "competition": str(item["competition"]),
            "season": item.get("season"),
            "date": kickoff.replace(hour=0, minute=0, second=0, microsecond=0),
            "kickoff": kickoff,
            "home_team": str(item["home_team"]),
            "away_team": str(item["away_team"]),
            "status": str(item.get("status") or "unknown"),
            "source": str(item.get("source") or "unknown")[:120],
            "source_updated_at": source_updated_at,
        }
        db.merge(Match(**values))
        saved += 1
    return saved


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
    latest_fixture_source_update = db.query(func.max(Match.source_updated_at)).scalar()
    matches_with_source = db.query(func.count(Match.id)).filter(Match.source.is_not(None)).scalar() or 0
    matches_with_source_timestamp = db.query(func.count(Match.id)).filter(Match.source_updated_at.is_not(None)).scalar() or 0
    fixture_sources = [
        {"source": source or "unknown", "records": int(count)}
        for source, count in db.query(Match.source, func.count(Match.id))
            .group_by(Match.source).order_by(func.count(Match.id).desc()).all()
    ]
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
    odds_sisal_derived = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.bookmaker == "sisal", OddsSnapshot.derived_from.is_not(None))
        .scalar()
        or 0
    )
    # First-party means an explicitly identified Sisal source, not merely an
    # un-derived observation delivered by an independent odds aggregator.
    sisal_first_party_sources = ("sisal", "sisal.com", "sisal_direct", "sisal_official_api")
    odds_sisal_direct = (
        db.query(func.count(OddsSnapshot.id))
        .filter(
            OddsSnapshot.bookmaker == "sisal",
            func.lower(OddsSnapshot.source).in_(sisal_first_party_sources),
            OddsSnapshot.derived_from.is_(None),
            OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
            OddsSnapshot.playable_it.is_(True),
        )
        .scalar() or 0
    )
    odds_sisal_aggregated = (
        db.query(func.count(OddsSnapshot.id))
        .filter(
            OddsSnapshot.bookmaker == "sisal",
            or_(OddsSnapshot.source.is_(None), func.lower(OddsSnapshot.source).notin_(sisal_first_party_sources)),
            OddsSnapshot.derived_from.is_(None),
        )
        .scalar() or 0
    )
    odds_sisal_unknown_country = (
        db.query(func.count(OddsSnapshot.id))
        .filter(OddsSnapshot.bookmaker == "sisal", OddsSnapshot.derived_from.is_(None),
                OddsSnapshot.playable_it.is_(True),
                or_(OddsSnapshot.bookmaker_country.is_(None),
                    OddsSnapshot.bookmaker_country.notin_(["IT", "ITALY"])))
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

    # League-level coverage is based only on rows actually stored. A missing
    # competition is reported as no_data; no fixture or season completeness is inferred.
    competition_registry = {
        "SA": {"name": "Serie A", "aliases": ("serie a", "italy serie a", "italian serie a")},
        "PL": {"name": "Premier League", "aliases": ("premier league", "england premier league")},
        "BL1": {"name": "Bundesliga", "aliases": ("bundesliga", "germany bundesliga")},
        "PD": {"name": "La Liga", "aliases": ("la liga", "primera division", "spain la liga")},
        "FL1": {"name": "Ligue 1", "aliases": ("ligue 1", "france ligue 1")},
    }
    import unicodedata
    import re
    def _league_code(value):
        normalized = unicodedata.normalize("NFKD", str(value or ""))
        normalized = "".join(char for char in normalized if not unicodedata.combining(char)).lower()
        normalized = re.sub(r"[^a-z0-9]+", " ", normalized).strip()
        if normalized.upper() in competition_registry:
            return normalized.upper()
        for code, metadata in competition_registry.items():
            if normalized in metadata["aliases"] or normalized == metadata["name"].lower():
                return code
        return None

    historical_groups = db.query(
        HistoricalMatch.competition, HistoricalMatch.season,
        func.count(HistoricalMatch.id), func.min(HistoricalMatch.match_date),
        func.max(HistoricalMatch.match_date), func.count(func.distinct(HistoricalMatch.source)),
    ).group_by(HistoricalMatch.competition, HistoricalMatch.season).all()
    fixture_groups = db.query(
        Match.competition, Match.season, func.count(Match.id),
        func.min(Match.kickoff), func.max(Match.kickoff),
    ).group_by(Match.competition, Match.season).all()
    quote_groups = db.query(
        OddsSnapshot.league, func.count(OddsSnapshot.id),
        func.max(OddsSnapshot.fetched_at),
    ).group_by(OddsSnapshot.league).all()
    league_coverage = {
        code: {"competition": code, "name": meta["name"], "historical_matches": 0,
               "historical_seasons": [], "fixtures_stored": 0, "fixture_seasons": [],
               "quote_snapshots": 0, "latest_quote_at": None, "status": "no_data"}
        for code, meta in competition_registry.items()
    }
    unclassified_historical = 0
    for competition, season, count, first_date, last_date, source_count in historical_groups:
        code = _league_code(competition)
        if code is None:
            unclassified_historical += int(count)
            continue
        target = league_coverage[code]
        target["historical_matches"] += int(count)
        target["historical_seasons"].append({
            "season": season, "matches": int(count),
            "from": first_date.date().isoformat() if first_date else None,
            "to": last_date.date().isoformat() if last_date else None,
            "distinct_sources": int(source_count),
        })
    unclassified_fixtures = 0
    for competition, season, count, first_date, last_date in fixture_groups:
        code = _league_code(competition)
        if code is None:
            unclassified_fixtures += int(count)
            continue
        target = league_coverage[code]
        target["fixtures_stored"] += int(count)
        target["fixture_seasons"].append({
            "season": season, "matches": int(count),
            "from": first_date.date().isoformat() if first_date else None,
            "to": last_date.date().isoformat() if last_date else None,
        })
    for competition, count, latest in quote_groups:
        code = _league_code(competition)
        if code is None:
            continue
        target = league_coverage[code]
        target["quote_snapshots"] += int(count)
        if latest and (target["latest_quote_at"] is None or latest.isoformat() > target["latest_quote_at"]):
            target["latest_quote_at"] = latest.isoformat() + "Z"
    for target in league_coverage.values():
        target["status"] = "available" if (target["historical_matches"] or target["fixtures_stored"] or target["quote_snapshots"]) else "no_data"
        target["historical_seasons"].sort(key=lambda row: row["season"] or "")
        target["fixture_seasons"].sort(key=lambda row: row["season"] or "")

    historical_sources = [
        {"source": source or "unknown", "records": int(count)}
        for source, count in db.query(HistoricalMatch.source, func.count(HistoricalMatch.id))
            .group_by(HistoricalMatch.source).order_by(func.count(HistoricalMatch.id).desc()).all()
    ]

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
    probe_rows = db.query(ProviderProbeStatus).order_by(ProviderProbeStatus.checked_at.desc()).all()
    last_probe = None
    if probe_rows:
        last_probe = {"checked_at": max(row.checked_at for row in probe_rows).isoformat() + "Z"}
        for row in probe_rows:
            try:
                payload = json.loads(row.payload_json)
            except (TypeError, ValueError):
                payload = {"status": "error", "message": "Probe persistito non leggibile."}
            last_probe[row.provider] = payload
    api_football_provider = _provider_state(True, bool(settings.API_FOOTBALL_KEY))
    pitchapi_provider = _provider_state(True, bool(settings.PITCHAPI_API_KEY))
    pitchapi_usage = db.query(ProviderDailyUsage).filter(
        ProviderDailyUsage.provider == "pitchapi",
        ProviderDailyUsage.usage_date == now.date().isoformat(),
    ).first()
    pitchapi_calls_today = int(pitchapi_usage.calls) if pitchapi_usage else 0
    api_football_usage = db.query(ProviderDailyUsage).filter(
        ProviderDailyUsage.provider == "api_football",
        ProviderDailyUsage.usage_date == now.date().isoformat(),
    ).first()
    api_football_calls_today = int(api_football_usage.calls) if api_football_usage else 0
    odds_daily_usage = db.query(ProviderDailyUsage).filter(
        ProviderDailyUsage.provider == "odds_aggregator",
        ProviderDailyUsage.usage_date == now.date().isoformat(),
    ).first()
    odds_monthly_usage = db.query(ProviderMonthlyUsage).filter(
        ProviderMonthlyUsage.provider == "odds_aggregator",
        ProviderMonthlyUsage.usage_month == now.strftime("%Y-%m"),
    ).first()
    odds_calls_today = int(odds_daily_usage.calls) if odds_daily_usage else 0
    odds_calls_month = int(odds_monthly_usage.calls) if odds_monthly_usage else 0
    api_football_probe = (last_probe or {}).get("api_football", {})
    if api_football_probe.get("status") == "reachable":
        api_football_provider = "reachable"
    elif api_football_probe.get("status") == "error":
        api_football_provider = "error"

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
        warnings.append("API-Football non configurato: statistiche, precedenti e indisponibili di questa fonte non sono disponibili; PitchAPI può coprire alcune altre sezioni.")
    if not settings.PITCHAPI_API_KEY:
        warnings.append("PITCHAPI_API_KEY non configurata: formazioni e xG tramite PitchAPI non sono disponibili.")
    if api_football_probe.get("status") == "error":
        warnings.append("API-Football preflight failed: " + str(api_football_probe.get("message") or "provider non verificato"))
    if duplicate_match_rows:
        warnings.append(f"Rilevate {duplicate_match_rows} righe partita duplicate con stessa competizione, orario e squadre; verifica l'identità degli eventi prima di associare quote.")
    if odds_unknown_age:
        warnings.append(f"{odds_unknown_age} osservazioni quote non hanno un'età verificabile e non dovrebbero essere usate nei confronti di freschezza.")
    if odds_not_playable_it:
        warnings.append(f"{odds_not_playable_it} osservazioni archiviate non risultano esplicitamente giocabili in Italia e sono escluse dai confronti.")
    if odds_total and odds_sisal < odds_total:
        warnings.append("L'archivio contiene osservazioni di operatori diversi da Sisal: non vengono usate nella vista consumer limitata a Sisal.")
    if odds_sisal_aggregated:
        warnings.append(f"{odds_sisal_aggregated} osservazioni Sisal provengono da un aggregatore indipendente: non sono quote ufficiali acquisite direttamente da Sisal.")
    if odds_sisal_derived:
        warnings.append(f"{odds_sisal_derived} snapshot etichettati Sisal risultano copiati da altri bookmaker: sono esclusi da prezzi diretti, storico, no-vig e scanner.")
    if odds_sisal_unknown_country:
        warnings.append(f"{odds_sisal_unknown_country} snapshot Sisal non hanno un paese di licenza IT verificato e sono esclusi dalle analisi.")
    if odds_total == 0:
        warnings.append("No odds snapshots have been persisted yet.")
    elif odds_recent == 0:
        warnings.append("No odds snapshots have been collected in the last 24 hours.")
    if historical_total == 0:
        warnings.append("No verified historical match dataset is present; statistical model validation is unavailable.")

    return {
        "generated_at": now.isoformat() + "Z",
        "data_mode": settings.DATA_MODE,
        "provider_registry": build_provider_registry(settings, last_probe),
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
                "last_preflight": api_football_probe or None,
                "quota_policy": {
                    "estimated_provider_calls_per_dossier": 9,
                    "daily_call_limit": 70,
                    "daily_calls_reserved": api_football_calls_today,
                    "maximum_dossiers_per_day": 7,
                    "cache_ttl_seconds": 21600,
                    "automatic_polling": False,
                },
                "coverage_note": "Statistiche, precedenti e indisponibili quando restituiti dal piano. Le formazioni e gli xG possono arrivare separatamente da PitchAPI.",
            },
            "pitchapi": {
                "provider": "PitchAPI · free tier",
                "status": pitchapi_provider,
                "credential_configured": bool(settings.PITCHAPI_API_KEY),
                "coverage": "Formazioni previste/confermate, xG da tiri e risultati della competizione quando coperti; non fornisce quote né un feed infortuni verificato.",
                "quota_policy": {
                    "application_daily_call_budget": 3000,
                    "calls_reserved_per_dossier": 15,
                    "calls_reserved_today": pitchapi_calls_today,
                    "maximum_dossiers_by_application_budget": 200,
                    "automatic_polling": False,
                },
                "licensing_note": "I termini PitchAPI consentono un ampio uso degli output API, anche commerciale e con redistribuzione, ma non concedono diritti esclusivi sui dati di terze parti. Verificare i diritti applicabili sui dati delle competizioni prima di qualsiasi distribuzione pubblica o commerciale.",
            },
            "sisal_odds": {
                "provider": "odss-api.com (independent aggregator; not an official Sisal API)",
                "status": odds_provider,
                "credential_configured": bool(settings.ODDS_API_KEY),
                "bookmakers_requested": [v.strip() for v in settings.ODDS_API_BOOKMAKERS.split(",") if v.strip()],
                "quota_policy": {
                    "daily_call_limit": _ODDS_PROVIDER_DAILY_LIMIT,
                    "daily_calls_reserved": odds_calls_today,
                    "monthly_call_limit": _ODDS_PROVIDER_MONTHLY_LIMIT,
                    "monthly_calls_reserved": odds_calls_month,
                    "automatic_polling": False,
                    "shared_across_board_and_probe": True,
                },
                "license_note": "Free-plan use is subject to provider terms and may be limited to internal personal analysis. Verify current terms before redistribution.",
            },
        },
        "league_coverage": list(league_coverage.values()),
        "historical_sources": historical_sources,
        "unclassified_competition_records": {"historical_matches": unclassified_historical, "fixtures": unclassified_fixtures},
        "stored_data": {
            "matches": match_total,
            "matches_with_source": matches_with_source,
            "matches_with_source_timestamp": matches_with_source_timestamp,
            "latest_fixture_source_update_at": latest_fixture_source_update.isoformat() + "Z" if latest_fixture_source_update else None,
            "fixture_sources": fixture_sources,
            "historical_matches": historical_total,
            "odds_snapshots_total": odds_total,
            "odds_snapshots_last_24h": odds_recent,
            "odds_snapshots_marked_stale": odds_stale,
            "odds_snapshots_unknown_age": odds_unknown_age,
            "odds_snapshots_not_playable_it": odds_not_playable_it,
            "odds_snapshots_sisal": odds_sisal,
            "odds_snapshots_sisal_direct": odds_sisal_direct,
            "odds_snapshots_sisal_aggregated": odds_sisal_aggregated,
            "odds_snapshots_sisal_derived": odds_sisal_derived,
            "odds_snapshots_sisal_unknown_country": odds_sisal_unknown_country,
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
            "note": "Le verifiche provider sono persistite nel database e sopravvivono ai riavvii. Credenziali configurate non equivalgono a provider raggiungibili.",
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
    # Persisted cooldown survives process restarts and prevents each new Render
    # worker from immediately repeating the same quota-consuming probe.
    latest_persisted_probe = db.query(func.max(ProviderProbeStatus.checked_at)).scalar()
    if latest_persisted_probe is not None:
        elapsed = (datetime.utcnow() - latest_persisted_probe).total_seconds()
        if elapsed < _PROBE_COOLDOWN_SECONDS:
            retry_after = int(_PROBE_COOLDOWN_SECONDS - elapsed) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Controllo già eseguito di recente. Riprova tra circa {retry_after} secondi.",
                headers={"Retry-After": str(retry_after)},
            )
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
        "api_football": {"status": "skipped", "message": "API_FOOTBALL_KEY non configurata."},
    }

    if settings.DATA_MODE == "LIVE" and settings.FOOTBALL_DATA_API_KEY:
        try:
            target_date = datetime.now(ZoneInfo("Europe/Rome")).date()
            date_to = target_date + timedelta(days=6)
            result = FootballDataProvider(
                api_key=settings.FOOTBALL_DATA_API_KEY,
                competitions=settings.FOOTBALL_DATA_COMPETITIONS,
            ).get_matches(target_date, date_to)
            matches_persisted = _persist_fixture_observations(db, result["items"])
            db.commit()
            report["fixtures_and_results"] = {
                "status": "reachable",
                "matches_received": len(result["items"]),
                "matches_persisted": matches_persisted,
                "source": "football-data.org",
                "requested_date": target_date.isoformat(),
                "requested_date_to": date_to.isoformat(),
                "coverage_note": result["coverage_note"],
            }
        except Exception as exc:
            db.rollback()
            report["fixtures_and_results"] = _safe_provider_error(exc)

    if settings.API_FOOTBALL_KEY:
        try:
            # One explicit status request verifies the API-Sports application key.
            # It runs only when the user presses Probe and does not reserve a dossier
            # budget or fetch fixtures/statistics.
            ApiFootballProvider(api_key=settings.API_FOOTBALL_KEY).validate_credentials()
            report["api_football"] = {
                "status": "reachable",
                "message": "Chiave API-Football accettata; endpoint account status raggiungibile.",
                "quota_note": "Preflight account-status only; no fixtures, statistics or dossier calls were made.",
            }
        except ApiFootballInvalidKey:
            report["api_football"] = {
                "status": "error",
                "message": "API-Football rifiuta la chiave. Verifica che sia una chiave API-Sports del dashboard API-Football, non RapidAPI.",
            }
        except ApiFootballAccountSuspended:
            report["api_football"] = {
                "status": "error",
                "message": "Account API-Football sospeso; richieste dossier messe in pausa dal circuit breaker.",
            }
        except httpx.HTTPStatusError as exc:
            report["api_football"] = _safe_provider_error(exc)
        except (httpx.HTTPError, ValueError):
            report["api_football"] = {
                "status": "error",
                "message": "Preflight API-Football non riuscito: risposta non valida o provider irraggiungibile.",
            }

    if settings.ODDS_API_KEY:
        try:
            quota = _reserve_sisal_odds_probe_budget(db)
            result = SisalOddsFeed(
                api_key=settings.ODDS_API_KEY,
                bookmakers=settings.ODDS_API_BOOKMAKERS,
                base_url=settings.ODDS_API_BASE_URL,
            ).get_odds(markets="1x2", limit=1000)
            saved, skipped = _save_odds_observations(db, result["items"], datetime.utcnow())
            db.commit()
            report["sisal_odds"] = {
                "status": "reachable",
                "quota": quota,
                "quotes_received": len(result["items"]),
                "snapshots_saved": saved,
                "unchanged_or_invalid_skipped": skipped,
                "source": "odss-api.com",
                "rate_limit_remaining": result.get("rate_limit_remaining"),
                "rate_limit_reset": result.get("rate_limit_reset"),
                "license_notice": result.get("license_notice"),
            }
        except HTTPException as exc:
            db.rollback()
            report["sisal_odds"] = {
                "status": "error",
                "http_status": exc.status_code,
                "message": str(exc.detail),
            }
        except Exception as exc:
            db.rollback()
            report["sisal_odds"] = _safe_provider_error(exc)

    # Persist the latest result per provider so status survives restarts and
    # is shared by all backend workers using the same PostgreSQL database.
    checked_at = datetime.fromisoformat(report["checked_at"].replace("Z", "+00:00")).replace(tzinfo=None)
    try:
        for provider_key in ("fixtures_and_results", "sisal_odds", "api_football"):
            payload = report[provider_key]
            row = db.query(ProviderProbeStatus).filter(ProviderProbeStatus.provider == provider_key).first()
            if row is None:
                row = ProviderProbeStatus(provider=provider_key)
                db.add(row)
            row.status = str(payload.get("status", "unknown"))
            row.checked_at = checked_at
            row.payload_json = json.dumps(payload, ensure_ascii=False)
        db.commit()
    except Exception:
        db.rollback()
        report["persistence_warning"] = "Verifica eseguita, ma lo storico persistente dello stato provider non è stato aggiornato."
    _LAST_PROBE_SUMMARY = report
    return report
