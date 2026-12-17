from collections import OrderedDict, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import math
import re
import threading
import time

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.collectors.mock_provider import MockOddsProvider
from app.collectors.sisal_odds_feed import SisalOddsFeed, _is_top_five_league
from app.config import settings
from app.database.db import get_db
from app.database.models import OddsSnapshot

router = APIRouter()


# The live odds provider has a finite monthly quota. Cache successful responses,
# including empty ones, for the configured TTL to avoid repeated upstream calls
# when the dashboard refreshes or several panels request the same market.
# Process-local cache is deliberately bounded. Persistent snapshots remain the
# source of truth; this cache only reduces repeated upstream calls per worker.
ODDS_RESPONSE_CACHE_MAX_ENTRIES = 32
_ODDS_RESPONSE_CACHE: OrderedDict[tuple, dict] = OrderedDict()
_ODDS_RESPONSE_CACHE_LOCK = threading.Lock()


def _odds_cache_key(league: str | None, markets: str, limit: int) -> tuple:
    normalized_markets = tuple(sorted({part.strip().lower() for part in markets.split(",") if part.strip()}))
    return (
        (league or "").strip().lower(),
        normalized_markets,
        limit,
        settings.ODDS_API_BOOKMAKERS.strip().lower(),
        settings.ODDS_API_BASE_URL.rstrip("/").lower(),
    )


def _refresh_quote_freshness(payload: dict, now: datetime | None = None) -> dict:
    """Recalculate quote age on every response, including cache hits."""
    current = now or datetime.now(timezone.utc)
    for item in payload.get("items") or []:
        raw = item.get("last_update")
        age_seconds = None
        if raw:
            try:
                updated = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
                if updated.tzinfo is None:
                    updated = updated.replace(tzinfo=timezone.utc)
                age = (current - updated.astimezone(timezone.utc)).total_seconds()
                if age >= -120:
                    age_seconds = max(0.0, age)
            except (TypeError, ValueError):
                age_seconds = None
        item["age_seconds"] = age_seconds
        item["is_stale"] = (
            age_seconds is None
            or age_seconds > 900
            or item.get("playable_it") is not True
        )
    payload["freshness_checked_at"] = current.isoformat()
    return payload


def _get_cached_odds_response(key: tuple, now: float | None = None) -> dict | None:
    current = time.monotonic() if now is None else now
    ttl = settings.ODDS_TTL
    with _ODDS_RESPONSE_CACHE_LOCK:
        # Opportunistically remove expired entries so rarely requested keys do
        # not accumulate forever in long-lived workers.
        expired = [
            cache_key for cache_key, entry in _ODDS_RESPONSE_CACHE.items()
            if max(0.0, current - entry["stored_at"]) >= ttl
        ]
        for cache_key in expired:
            _ODDS_RESPONSE_CACHE.pop(cache_key, None)
        cached = _ODDS_RESPONSE_CACHE.get(key)
        if cached is None:
            return None
        age = max(0.0, current - cached["stored_at"])
        _ODDS_RESPONSE_CACHE.move_to_end(key)
        payload = deepcopy(cached["payload"])
    payload["cache_hit"] = True
    payload["cache_age_seconds"] = round(age, 1)
    payload["cache_ttl_seconds"] = ttl
    return _refresh_quote_freshness(payload)


def _store_odds_response(key: tuple, payload: dict, now: float | None = None) -> None:
    current = time.monotonic() if now is None else now
    with _ODDS_RESPONSE_CACHE_LOCK:
        ttl = settings.ODDS_TTL
        expired = [
            cache_key for cache_key, entry in _ODDS_RESPONSE_CACHE.items()
            if max(0.0, current - entry["stored_at"]) >= ttl
        ]
        for cache_key in expired:
            _ODDS_RESPONSE_CACHE.pop(cache_key, None)
        _ODDS_RESPONSE_CACHE[key] = {"stored_at": current, "payload": deepcopy(payload)}
        _ODDS_RESPONSE_CACHE.move_to_end(key)
        while len(_ODDS_RESPONSE_CACHE) > ODDS_RESPONSE_CACHE_MAX_ENTRIES:
            _ODDS_RESPONSE_CACHE.popitem(last=False)


def _snapshot_key(event_id: str, bookmaker: str, market: str, selection: str, line: float | None, scope: str = "match", period: str = "full_time"):
    return (event_id, bookmaker, market, selection, line, scope or "match", period or "full_time")


def _observation_changed(previous: OddsSnapshot | None, item: dict) -> bool:
    if previous is None:
        return True
    if abs(float(previous.odds) - float(item["odds"])) > 1e-9:
        return True
    return (
        getattr(previous, "last_update", None),
        previous.bookmaker_country,
        bool(previous.is_exchange),
        previous.derived_from,
        bool(getattr(previous, "suspension_known", False)),
        bool(previous.playable_it),
        bool(getattr(previous, "is_stale", False)),
        getattr(previous, "scope", "match") or "match",
        getattr(previous, "period", "full_time") or "full_time",
    ) != (
        item.get("last_update"),
        item.get("bookmaker_country"),
        bool(item.get("is_exchange", False)),
        item.get("derived_from"),
        bool(item.get("suspension_known", False)),
        bool(item.get("playable_it", False)),
        bool(item.get("is_stale", False)),
        item.get("scope", "match") or "match",
        item.get("period", "full_time") or "full_time",
    )


def _summarize_market_movement(rows):
    """Summarize chronologically ordered snapshots without inferring missing prices."""
    ordered = sorted(rows, key=lambda row: row.fetched_at)
    first, latest = ordered[0], ordered[-1]
    opening = float(first.odds)
    current = float(latest.odds)
    enough_data = len(ordered) >= 2
    delta = current - opening if enough_data else None
    percentage = ((current / opening) - 1.0) * 100.0 if enough_data and opening > 0 else None
    direction = (
        "shortening" if delta < -1e-9 else
        "drifting" if delta > 1e-9 else
        "unchanged"
    ) if enough_data else "insufficient_history"
    return {
        "observations": len(ordered),
        "opening_odds": opening,
        "latest_odds": current,
        "delta": round(delta, 6) if delta is not None else None,
        "change_percent": round(percentage, 4) if percentage is not None else None,
        "minimum_odds": min(float(row.odds) for row in ordered),
        "maximum_odds": max(float(row.odds) for row in ordered),
        "direction": direction,
        "first_seen_at": first.fetched_at.isoformat() if first.fetched_at else None,
        "last_seen_at": latest.fetched_at.isoformat() if latest.fetched_at else None,
        "latest_source": latest.source,
        "latest_bookmaker_country": latest.bookmaker_country,
        "latest_derived_from": latest.derived_from,
        "latest_playable_it": bool(latest.playable_it),
        "latest_is_stale": bool(latest.is_stale),
    }



def _normalize_1x2_selection(selection: str) -> str | None:
    normalized = str(selection or "").strip().upper()
    aliases = {"HOME": "HOME", "1": "HOME", "DRAW": "DRAW", "X": "DRAW", "AWAY": "AWAY", "2": "AWAY"}
    return aliases.get(normalized)


def _snapshot_is_current(row, now: datetime | None = None) -> bool:
    """Stored freshness flags expire; re-check the provider timestamp at read time."""
    if row.bookmaker != "sisal" or row.playable_it is not True or row.is_stale is not False or not row.last_update:
        return False
    current = now or datetime.now(timezone.utc)
    try:
        updated = datetime.fromisoformat(str(row.last_update).replace("Z", "+00:00"))
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        age = (current - updated.astimezone(timezone.utc)).total_seconds()
    except (TypeError, ValueError):
        return False
    return -120 <= age <= 900

def _build_market_analytics(rows):
    """Compare only complete 1X2 books; never infer missing outcomes or prices."""
    latest_by_key = {}
    for row in sorted(rows, key=lambda item: item.fetched_at or datetime.min, reverse=True):
        selection = _normalize_1x2_selection(row.selection)
        market = str(row.market or "").strip().lower()
        if (
            selection is None
            or market not in {"1x2", "h2h", "match_winner"}
            or str(row.bookmaker or "").lower() != "sisal"
            or getattr(row, "scope", "match") not in {None, "match"}
            or getattr(row, "period", "full_time") not in {None, "full_time"}
            or row.playable_it is not True
            or getattr(row, "derived_from", None) is not None
            or str(getattr(row, "bookmaker_country", "IT") or "").upper() not in {"IT", "ITALY"}
            or not _snapshot_is_current(row)
        ):
            continue
        key = (row.event_id, row.league, row.market, row.line, row.bookmaker, getattr(row, "scope", "match") or "match", getattr(row, "period", "full_time") or "full_time", selection)
        latest_by_key.setdefault(key, row)

    books_by_market = defaultdict(list)
    for key, row in latest_by_key.items():
        event_id, league, market, line, bookmaker, scope, period, selection = key
        books_by_market[(event_id, row.event, league, market, line, scope, period)].append((bookmaker, selection, row))

    market_results = []
    for (event_id, event, league, market, line, scope, period), quotes in books_by_market.items():
        by_book = defaultdict(dict)
        for bookmaker, selection, row in quotes:
            by_book[bookmaker][selection] = row

        complete_books = []
        for bookmaker, outcomes in by_book.items():
            if set(outcomes) != {"HOME", "DRAW", "AWAY"}:
                continue
            raw_probabilities = {key: 1.0 / float(outcomes[key].odds) for key in outcomes}
            overround = sum(raw_probabilities.values()) - 1.0
            if not math.isfinite(overround) or overround < -0.02 or overround > 0.50:
                continue
            total = sum(raw_probabilities.values())
            fair = {key: raw_probabilities[key] / total for key in raw_probabilities}
            complete_books.append({
                "bookmaker": bookmaker,
                "overround": overround,
                "fair": fair,
                "outcomes": outcomes,
            })

        if not complete_books:
            continue

        selections = {}
        for selection in ("HOME", "DRAW", "AWAY"):
            candidates = [
                (float(book["outcomes"][selection].odds), book["bookmaker"], book["fair"][selection])
                for book in complete_books
            ]
            best_odds, best_bookmaker, _ = max(candidates, key=lambda item: item[0])
            prices = [item[0] for item in candidates]
            selections[selection] = {
                "best_odds": round(best_odds, 3),
                "best_bookmaker": best_bookmaker,
                "mean_fair_probability": round(sum(item[2] for item in candidates) / len(candidates), 6),
                "minimum_odds": round(min(prices), 3),
                "maximum_odds": round(max(prices), 3),
                "bookmakers_compared": len(candidates),
            }

        margins = [book["overround"] for book in complete_books]
        market_results.append({
            "event_id": event_id,
            "event": event,
            "league": league,
            "market": market,
            "line": line,
            "scope": scope,
            "period": period,
            "complete_bookmakers": len(complete_books),
            "average_overround": round(sum(margins) / len(margins), 6),
            "minimum_overround": round(min(margins), 6),
            "maximum_overround": round(max(margins), 6),
            "selections": selections,
        })

    market_results.sort(key=lambda item: (item["event"] or "", item["league"] or ""))
    return market_results


@router.get("/analytics/overview")
def get_odds_analytics_overview(
    hours: int = Query(default=24, ge=1, le=168),
    db: Session = Depends(get_db),
):
    """Summarize stored observations and complete 1X2 books over a bounded window."""
    since = datetime.utcnow() - timedelta(hours=hours)
    rows = (
        db.query(OddsSnapshot)
        .filter(OddsSnapshot.fetched_at >= since, OddsSnapshot.bookmaker == "sisal", OddsSnapshot.derived_from.is_(None), OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]))
        .order_by(OddsSnapshot.fetched_at.desc())
        .limit(10000)
        .all()
    )
    rows = [row for row in rows if _is_top_five_league(row.league)]
    markets = _build_market_analytics(rows)
    event_ids = {row.event_id for row in rows}
    bookmakers = {row.bookmaker for row in rows}
    fresh = sum(1 for row in rows if _snapshot_is_current(row))
    stale = len(rows) - fresh
    latest = max((row.fetched_at for row in rows if row.fetched_at), default=None)
    return {
        "window_hours": hours,
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "latest_observation_at": latest.isoformat() if latest else None,
        "quotes_observed": len(rows),
        "events_observed": len(event_ids),
        "bookmakers_observed": len(bookmakers),
        "stale_quotes": stale,
        "fresh_quotes": fresh,
        "complete_1x2_markets": len(markets),
        "markets": markets,
        "methodology": "Overround and no-vig probabilities are calculated only for complete HOME/DRAW/AWAY triples from Sisal snapshots. No missing outcome or price is inferred, and no cross-bookmaker comparison is performed. Stored snapshots are observations, not guaranteed currently executable prices.",
    }



@router.get("/archive-events")
def get_archived_sisal_events(
    league: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """List upcoming events from stored Sisal snapshots only; this never calls a provider."""
    now = datetime.utcnow()
    query = db.query(OddsSnapshot).filter(
        OddsSnapshot.bookmaker == "sisal",
        OddsSnapshot.derived_from.is_(None),
        OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
        OddsSnapshot.playable_it.is_(True),
        OddsSnapshot.is_stale.is_(False),
        OddsSnapshot.commence_time.is_not(None),
        OddsSnapshot.commence_time > now,
    )
    if league:
        query = query.filter(OddsSnapshot.league == league)
    rows = query.order_by(OddsSnapshot.fetched_at.desc()).limit(25000).all()

    latest = {}
    for row in rows:
        if not _is_top_five_league(row.league):
            continue
        key = (row.event_id, row.market, row.selection, row.line, getattr(row, "scope", "match"), getattr(row, "period", "full_time"))
        latest.setdefault(key, row)

    grouped = {}
    for row in latest.values():
        event = grouped.setdefault(row.event_id, {
            "event_id": row.event_id,
            "event": row.event,
            "league": row.league,
            "commence_time": row.commence_time.isoformat() if row.commence_time else None,
            "selections": [],
        })
        event["selections"].append({
            "market": row.market,
            "selection": row.selection,
            "line": row.line,
            "scope": row.scope,
            "period": row.period,
            "odds": float(row.odds),
            "observed_at": row.fetched_at.isoformat() if row.fetched_at else None,
            "source": row.source,
        })

    events = sorted(grouped.values(), key=lambda item: (item["commence_time"] or "", item["event"]))
    return {
        "items": events[:limit],
        "count": min(len(events), limit),
        "events_available": len(events),
        "source": "stored_sisal_odds_snapshots",
        "provider_calls": 0,
        "warning": "Solo eventi futuri già presenti nell'archivio. Una quota archiviata può non essere più disponibile sul bookmaker: verifica sempre il prezzo sul conto Sisal prima di registrare una giocata.",
    }


@router.get("/archive-coverage")
def get_sisal_archive_coverage(db: Session = Depends(get_db)):
    """Report only observed Sisal quote history; never infer opening/closing prices."""
    rows = (
        db.query(OddsSnapshot)
        .filter(OddsSnapshot.bookmaker == "sisal", OddsSnapshot.derived_from.is_(None), OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]))
        .order_by(OddsSnapshot.fetched_at.asc())
        .limit(50000)
        .all()
    )
    rows = [row for row in rows if _is_top_five_league(row.league)]
    by_league = defaultdict(list)
    by_series = defaultdict(list)
    for row in rows:
        by_league[str(row.league or "unknown")].append(row)
        by_series[(str(row.league or "unknown"), row.event_id, row.market, row.selection, row.line, row.scope, row.period)].append(row)

    leagues = []
    for league, observations in sorted(by_league.items()):
        series = [items for key, items in by_series.items() if key[0] == league]
        repeated_series = sum(1 for items in series if len(items) >= 2)
        events = {row.event_id for row in observations}
        leagues.append({
            "league": league,
            "quotes_observed": len(observations),
            "events_observed": len(events),
            "markets_observed": len({row.market for row in observations}),
            "selections_observed": len(series),
            "series_with_multiple_observations": repeated_series,
            "first_observation_at": min((row.fetched_at for row in observations if row.fetched_at), default=None).isoformat() if observations else None,
            "last_observation_at": max((row.fetched_at for row in observations if row.fetched_at), default=None).isoformat() if observations else None,
            "status": "history_available" if repeated_series else "single_observation_only" if observations else "no_data",
        })

    return {
        "bookmaker": "sisal",
        "quotes_observed": len(rows),
        "events_observed": len({row.event_id for row in rows}),
        "series_with_multiple_observations": sum(item["series_with_multiple_observations"] for item in leagues),
        "leagues": leagues,
        "limit_applied": 50000,
        "methodology": "Conteggi basati esclusivamente sugli snapshot Sisal salvati. Una serie con più osservazioni consente di misurare movimenti osservati; non dimostra che la prima quota sia l apertura del mercato né che l ultima sia la quota di chiusura.",
    }


@router.get("/archive-board")
def get_sisal_odds_archive_board(
    league: str | None = Query(default=None, max_length=100),
    markets: str = Query(default="1x2,ou,btts", max_length=500),
    limit: int = Query(default=5000, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    """Read the latest persisted Sisal observations without contacting the provider or spending quota."""
    now = datetime.utcnow()
    aliases = {"ou": "totals", "over_under": "totals", "h2h": "1x2", "match_winner": "1x2"}
    allowed_markets = {aliases.get(part.strip().lower(), part.strip().lower()) for part in markets.split(",") if part.strip()}
    query = db.query(OddsSnapshot).filter(
        OddsSnapshot.bookmaker == "sisal",
        OddsSnapshot.derived_from.is_(None),
        OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
        OddsSnapshot.playable_it.is_(True),
        OddsSnapshot.commence_time.is_not(None),
        OddsSnapshot.commence_time > now,
    )
    if league:
        query = query.filter(OddsSnapshot.league == league)
    rows = query.order_by(OddsSnapshot.fetched_at.desc()).limit(25000).all()
    latest = {}
    for row in rows:
        if not _is_top_five_league(row.league):
            continue
        if allowed_markets and row.market.lower() not in allowed_markets:
            continue
        key = (row.event_id, row.bookmaker, row.market, row.selection, row.line, row.scope, row.period)
        latest.setdefault(key, row)

    items = []
    for row in latest.values():
        age_seconds = None
        if row.last_update:
            try:
                updated = datetime.fromisoformat(str(row.last_update).replace("Z", "+00:00"))
                if updated.tzinfo is None:
                    updated = updated.replace(tzinfo=timezone.utc)
                fetched_at = row.fetched_at.replace(tzinfo=timezone.utc) if row.fetched_at and row.fetched_at.tzinfo is None else row.fetched_at
                reference_time = fetched_at.astimezone(timezone.utc) if fetched_at else datetime.now(timezone.utc)
                age_seconds = (reference_time - updated.astimezone(timezone.utc)).total_seconds()
            except (TypeError, ValueError):
                age_seconds = None
        elif row.age_seconds is not None and row.fetched_at is not None:
            age_seconds = float(row.age_seconds) + max(0.0, (now - row.fetched_at).total_seconds())
        stale = bool(row.is_stale) or age_seconds is None or age_seconds < -120 or age_seconds > 900
        event_parts = __import__("re").split(r"\s+(?:vs\.?|v)\s+", str(row.event or ""), maxsplit=1, flags=__import__("re").IGNORECASE)
        home_team = event_parts[0].strip() if len(event_parts) == 2 else None
        away_team = event_parts[1].strip() if len(event_parts) == 2 else None
        items.append({
            "event_id": row.event_id,
            "event": row.event,
            "home_team": home_team,
            "away_team": away_team,
            "league": row.league,
            "commence_time": row.commence_time.isoformat() + "Z" if row.commence_time else None,
            "market": row.market,
            "line": row.line,
            "scope": row.scope or "match",
            "period": row.period or "full_time",
            "selection": row.selection,
            "bookmaker": row.bookmaker,
            "bookmaker_country": row.bookmaker_country,
            "derived_from": row.derived_from,
            "suspension_known": bool(row.suspension_known),
            "playable_it": bool(row.playable_it),
            "odds": float(row.odds),
            "last_update": row.last_update,
            "age_seconds": max(0.0, age_seconds) if age_seconds is not None else None,
            "is_stale": stale,
            "source": row.source,
            "fetched_at": row.fetched_at.isoformat() + "Z" if row.fetched_at else None,
        })
    items.sort(key=lambda item: (item["commence_time"] or "", item["event_id"], item["market"], item["selection"]))
    latest_fetch = max((row.fetched_at for row in latest.values() if row.fetched_at), default=None)
    return {
        "items": items[:limit],
        "count": len(items[:limit]),
        "returned": len(items[:limit]),
        "source": "stored_sisal_odds_snapshots",
        "fetched_at": latest_fetch.isoformat() + "Z" if latest_fetch else None,
        "generated_at": now.isoformat() + "Z",
        "feed_complete_for_italy": None,
        "feed_completeness": "unknown",
        "archive_read": True,
        "provider_calls": 0,
        "license_notice": "Osservazioni già archiviate da un aggregatore indipendente. Non sono un feed ufficiale Sisal; verifica sempre prezzo e disponibilità sul bookmaker.",
        "methodology": "Lettura locale dell'ultima osservazione salvata per evento, mercato, selezione e linea. Nessuna richiesta al provider e nessun consumo di quota.",
    }


@router.get("/board")
def get_sisal_odds_board(
    league: str | None = Query(default=None, max_length=100),
    markets: str = Query(default="1x2", max_length=500),
    limit: int = Query(default=5000, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    if not settings.ODDS_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Sisal odds feed requires ODDS_API_KEY. Create a key with odss-api.com and store it only in the backend environment.",
        )
    cache_key = _odds_cache_key(league, markets, limit)
    cached_response = _get_cached_odds_response(cache_key)
    if cached_response is not None:
        return cached_response

    # Reserve the same persistent daily/monthly quota used by the manual probe.
    # This route is the main consumer path: protecting only /operations/probe left
    # repeated board refreshes able to exceed the free provider allowance.
    from app.api.operations import _reserve_sisal_odds_probe_budget
    quota = _reserve_sisal_odds_probe_budget(db)

    provider = SisalOddsFeed(
        api_key=settings.ODDS_API_KEY,
        bookmakers=settings.ODDS_API_BOOKMAKERS,
        base_url=settings.ODDS_API_BASE_URL,
    )
    try:
        result = provider.get_odds(league=league, markets=markets, limit=limit)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        safe_status = 503 if status in {401, 403, 429} else 502
        raise HTTPException(
            status_code=safe_status,
            detail=f"Sisal odds aggregator request failed (HTTP {status}). Check key, plan, bookmaker coverage and quota.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Sisal odds feed is temporarily unreachable.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    fetched_at = datetime.utcnow()
    items = result["items"]
    result["items"] = items = _refresh_quote_freshness(result).get("items", items)
    if result.get("feed_complete_for_italy") is True:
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
                key = _snapshot_key(row.event_id, row.bookmaker, row.market, row.selection, row.line, row.scope, row.period)
                latest_by_key.setdefault(key, row)

        snapshots = []
        seen_in_response = set()
        unchanged = 0
        for item in items:
            event_id = item.get("event_id")
            if not event_id:
                unchanged += 1
                continue
            key = _snapshot_key(
                str(event_id), item["bookmaker"], item["market"], item["selection"], item.get("line"),
                item.get("scope", "match"), item.get("period", "full_time")
            )
            if key in seen_in_response:
                continue
            seen_in_response.add(key)
            previous = latest_by_key.get(key)
            if not _observation_changed(previous, item):
                unchanged += 1
                continue
            kickoff = None
            if item.get("commence_time"):
                try:
                    kickoff = datetime.fromisoformat(item["commence_time"].replace("Z", "+00:00")).replace(tzinfo=None)
                except ValueError:
                    kickoff = None
            snapshots.append(OddsSnapshot(
                event_id=str(event_id),
                event=item["event"] or "Unknown event",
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
                source=item["source"],
                fetched_at=fetched_at,
            ))
        if snapshots:
            db.add_all(snapshots)
            db.commit()

        result["stale_snapshots_marked"] = 0
    else:
        snapshots = []
        unchanged = 0
        result["stale_snapshots_marked"] = (
            db.query(OddsSnapshot)
            .filter(
                OddsSnapshot.bookmaker == "sisal",
                OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
                OddsSnapshot.derived_from.is_(None),
                OddsSnapshot.is_stale.is_(False),
            )
            .update({OddsSnapshot.is_stale: True}, synchronize_session=False)
        )
        db.commit()
        result["feed_warning"] = "Il provider ha restituito un feed Italia parziale: le osservazioni precedenti sono marcate stale e la risposta parziale non viene archiviata."
    result["snapshots_saved"] = len(snapshots)
    result["snapshots_skipped_unchanged"] = unchanged
    result["provider_quota"] = quota
    result["cache_hit"] = False
    result["cache_age_seconds"] = 0
    result["cache_ttl_seconds"] = settings.ODDS_TTL
    _store_odds_response(cache_key, result)
    return _refresh_quote_freshness(result)


@router.get("/history/{event_id}")
def get_odds_history(
    event_id: str,
    market: str | None = Query(default=None, max_length=80),
    selection: str | None = Query(default=None, max_length=80),
    scope: str = Query(default="match", max_length=40),
    period: str = Query(default="full_time", max_length=40),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    query = db.query(OddsSnapshot).filter(
        OddsSnapshot.event_id == event_id,
        OddsSnapshot.bookmaker == "sisal",
        OddsSnapshot.derived_from.is_(None),
        OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
        OddsSnapshot.playable_it.is_(True),
    )
    if market:
        query = query.filter(OddsSnapshot.market == market)
    if selection:
        query = query.filter(OddsSnapshot.selection == selection.upper())
    query = query.filter(OddsSnapshot.scope == scope, OddsSnapshot.period == period)
    rows = query.order_by(OddsSnapshot.fetched_at.desc()).limit(limit).all()
    rows = [row for row in rows if _is_top_five_league(row.league)]
    return {
        "event_id": event_id,
        "count": len(rows),
        "items": [
            {
                "event": row.event,
                "market": row.market,
                "line": row.line,
                "scope": row.scope,
                "period": row.period,
                "selection": row.selection,
                "bookmaker": row.bookmaker,
                "bookmaker_family": row.bookmaker_family,
                "bookmaker_country": row.bookmaker_country,
                "is_exchange": row.is_exchange,
                "derived_from": row.derived_from,
                "playable_it": row.playable_it,
                "odds": row.odds,
                "last_update": row.last_update,
                "age_seconds": row.age_seconds,
                "is_stale": row.is_stale,
                "source": row.source,
                "fetched_at": row.fetched_at.isoformat() if row.fetched_at else None,
            }
            for row in rows
        ],
    }


@router.get("/movement/{event_id}")
def get_market_movement(
    event_id: str,
    market: str | None = Query(default=None, max_length=80),
    selection: str | None = Query(default=None, max_length=80),
    scope: str = Query(default="match", max_length=40),
    period: str = Query(default="full_time", max_length=40),
    bookmaker: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=500, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    """Return observed opening/latest movements; no extrapolation from a single quote."""
    if bookmaker and bookmaker.lower() != "sisal":
        raise HTTPException(status_code=422, detail="In questa versione sono disponibili soltanto osservazioni Sisal.")
    query = db.query(OddsSnapshot).filter(
        OddsSnapshot.event_id == event_id,
        OddsSnapshot.bookmaker == "sisal",
        OddsSnapshot.derived_from.is_(None),
        OddsSnapshot.playable_it.is_(True),
    )
    if market:
        query = query.filter(OddsSnapshot.market == market)
    if selection:
        query = query.filter(OddsSnapshot.selection == selection.upper())
    query = query.filter(OddsSnapshot.scope == scope, OddsSnapshot.period == period)
    rows = query.order_by(OddsSnapshot.fetched_at.desc()).limit(limit).all()
    rows = [row for row in rows if _is_top_five_league(row.league)]
    grouped = defaultdict(list)
    for row in rows:
        key = (row.bookmaker, row.market, row.line, row.selection, row.scope, row.period)
        grouped[key].append(row)

    movements = []
    for (book, market_name, line, outcome, scope_name, period_name), observations in grouped.items():
        latest = max(observations, key=lambda row: row.fetched_at)
        summary = _summarize_market_movement(observations)
        summary["latest_is_stale"] = not _snapshot_is_current(latest)
        movements.append({
            "bookmaker": book,
            "market": market_name,
            "line": line,
            "selection": outcome,
            "scope": scope_name,
            "period": period_name,
            **summary,
        })
    movements.sort(key=lambda item: (item["market"], item["selection"], item["bookmaker"]))
    return {
        "event_id": event_id,
        "count": len(movements),
        "observations_returned": len(rows),
        "items": movements,
        "methodology": "Opening means the earliest stored observation, not necessarily the market opening price. Movement is calculated only from stored snapshots.",
    }


@router.get("/pre-match-depth")
def get_sisal_pre_match_depth(db: Session = Depends(get_db)):
    """Measure observed Sisal snapshot depth before kickoff; this is not CLV."""
    rows = (
        db.query(OddsSnapshot)
        .filter(
            OddsSnapshot.bookmaker == "sisal",
            OddsSnapshot.derived_from.is_(None),
            OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
            OddsSnapshot.playable_it.is_(True),
            OddsSnapshot.scope == "match",
            OddsSnapshot.period == "full_time",
            OddsSnapshot.commence_time.is_not(None),
        )
        .order_by(OddsSnapshot.fetched_at.desc())
        .limit(50000)
        .all()
    )
    windows = (("24h", 24 * 60 * 60), ("6h", 6 * 60 * 60), ("1h", 60 * 60), ("15m", 15 * 60))
    league_events = defaultdict(lambda: defaultdict(lambda: {"events": set(), "snapshots": 0, "repeated_events": set()}))
    events_with_kickoff = set()
    events_without_pre_match = set()
    post_kickoff_snapshots = 0
    eligible_rows = 0

    for row in rows:
        if not _is_top_five_league(row.league) or not row.event_id or not row.commence_time or not row.fetched_at:
            continue
        eligible_rows += 1
        event_key = (str(row.league), row.event_id)
        events_with_kickoff.add(event_key)
        seconds_to_kickoff = (row.commence_time - row.fetched_at).total_seconds()
        if seconds_to_kickoff <= 0:
            post_kickoff_snapshots += 1
            continue
        matched_window = False
        for label, seconds in windows:
            if seconds_to_kickoff <= seconds:
                bucket = league_events[str(row.league)][label]
                bucket["events"].add(row.event_id)
                bucket["snapshots"] += 1
                matched_window = True
        if not matched_window:
            # The observation exists, but it is more than 24h before kickoff.
            pass

    for league, window_data in league_events.items():
        for label, bucket in window_data.items():
            counts = defaultdict(int)
            # Snapshot counts are retained above; distinct event coverage is the
            # primary metric because many selections can belong to one fixture.
            bucket["event_count"] = len(bucket["events"])

    leagues = []
    for league in sorted({str(row.league) for row in rows if _is_top_five_league(row.league)}):
        metrics = {}
        for label, _ in windows:
            bucket = league_events[league][label]
            metrics[label] = {
                "events_with_observation": len(bucket["events"]),
                "quote_snapshots": bucket["snapshots"],
            }
        leagues.append({"league": league, "windows": metrics})

    all_events = set()
    for window_data in league_events.values():
        for _, bucket in window_data.items():
            all_events.update((league, event_id) for event_id in bucket["events"])
    for event_key in events_with_kickoff:
        if not any(event_key[1] in league_events[event_key[0]][label]["events"] for label, _ in windows):
            events_without_pre_match.add(event_key)

    totals = {}
    for label, _ in windows:
        covered = set()
        snapshot_count = 0
        for league, window_data in league_events.items():
            bucket = window_data[label]
            covered.update((league, event_id) for event_id in bucket["events"])
            snapshot_count += bucket["snapshots"]
        totals[label] = {"events_with_observation": len(covered), "quote_snapshots": snapshot_count}

    return {
        "bookmaker": "sisal",
        "events_with_kickoff": len(events_with_kickoff),
        "events_without_pre_match_observation_within_24h": len(events_without_pre_match),
        "post_kickoff_snapshots": post_kickoff_snapshots,
        "eligible_snapshots_examined": eligible_rows,
        "windows": totals,
        "leagues": leagues,
        "limit_applied": 50000,
        "clv_available": False,
        "methodology": "Conteggia soltanto snapshot Sisal giocabili con kickoff noto e osservazione precedente al calcio d'inizio. Le finestre sono cumulative (15m incluso in 1h, 6h e 24h). Non sono quote ufficiali di chiusura e non costituiscono CLV: manca un registro di puntate effettivamente piazzate con quota e timestamp.",
    }


@router.get("/{match_id}")
def get_odds(match_id: int):
    if settings.DATA_MODE == "DISABLED":
        return {"items": [], "data_mode": "DISABLED", "message": "No odds provider is configured."}
    if settings.DATA_MODE == "LIVE":
        raise HTTPException(status_code=501, detail="Use /api/odds/board for the configured Sisal IT odds feed.")
    return {
        "items": MockOddsProvider().get_odds(match_id),
        "data_mode": "MOCK",
        "warning": "Synthetic demo odds only. Never use for betting decisions.",
    }