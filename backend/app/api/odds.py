from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.collectors.mock_provider import MockOddsProvider
from app.collectors.sisal_odds_feed import SisalOddsFeed
from app.config import settings
from app.database.db import get_db
from app.database.models import OddsSnapshot

router = APIRouter()


def _snapshot_key(event_id: str, bookmaker: str, market: str, selection: str, line: float | None):
    return (event_id, bookmaker, market, selection, line)


@router.get("/board")
def get_sisal_odds_board(
    league: str | None = Query(default=None, max_length=100),
    markets: str = Query(
        default="1x2",
        max_length=500,
    ),
    limit: int = Query(default=5000, ge=1, le=5000),
    db: Session = Depends(get_db),
):
    if not settings.ODDS_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Sisal odds feed requires ODDS_API_KEY. Create a key with odss-api.com and store it only in the backend environment.",
        )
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

    # Load the latest known observation for each market outcome in this response.
    # Repeated polling of an unchanged feed must not manufacture fake history.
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
            key = _snapshot_key(
                row.event_id, row.bookmaker, row.market, row.selection, row.line
            )
            latest_by_key.setdefault(key, row)

    snapshots = []
    seen_in_response = set()
    unchanged = 0
    for item in items:
        event_id = item.get("event_id")
        if not event_id:
            # Without a stable event identifier, persistence could merge unrelated matches.
            unchanged += 1
            continue
        key = _snapshot_key(
            str(event_id), item["bookmaker"], item["market"], item["selection"], item.get("line")
        )
        if key in seen_in_response:
            continue
        seen_in_response.add(key)
        previous = latest_by_key.get(key)
        current_provenance = (
            item.get("bookmaker_country"),
            bool(item.get("is_exchange", False)),
            item.get("derived_from"),
            bool(item.get("playable_it", False)),
        )
        previous_provenance = (
            previous.bookmaker_country,
            bool(previous.is_exchange),
            previous.derived_from,
            bool(previous.playable_it),
        ) if previous else None
        price_changed = previous is None or abs(float(previous.odds) - float(item["odds"])) > 1e-9
        provenance_changed = previous is not None and current_provenance != previous_provenance
        if not price_changed and not provenance_changed:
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
    result["snapshots_saved"] = len(snapshots)
    result["snapshots_skipped_unchanged"] = unchanged
    return result


@router.get("/history/{event_id}")
def get_odds_history(
    event_id: str,
    market: str | None = Query(default=None, max_length=80),
    selection: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    query = db.query(OddsSnapshot).filter(OddsSnapshot.event_id == event_id)
    if market:
        query = query.filter(OddsSnapshot.market == market)
    if selection:
        query = query.filter(OddsSnapshot.selection == selection.upper())
    rows = query.order_by(OddsSnapshot.fetched_at.desc()).limit(limit).all()
    return {
        "event_id": event_id,
        "count": len(rows),
        "items": [
            {
                "event": row.event,
                "market": row.market,
                "line": row.line,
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
