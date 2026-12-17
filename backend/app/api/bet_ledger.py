"""Actual wager ledger and conservative closing-line-value diagnostics.

Records are entered by the user after a wager is placed. No recommendation is
silently treated as a bet, and CLV is computed only from a real stored pre-kickoff
Sisal observation for the same event, market, selection and line within the final 15 minutes after placement.
"""
from datetime import datetime, timedelta, timezone
from typing import Literal
import random

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import BetPlacement, OddsSnapshot

router = APIRouter()


def _utc_naive(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


class BetCreate(BaseModel):
    event_id: str = Field(min_length=1, max_length=160)
    event: str = Field(min_length=3, max_length=240)
    league: str | None = Field(default=None, max_length=80)
    market: str = Field(min_length=1, max_length=40)
    selection: str = Field(min_length=1, max_length=80)
    line: float | None = None
    odds: float = Field(gt=1.0, le=1000)
    stake: float = Field(gt=0, le=100000)
    placed_at: datetime | None = None
    kickoff: datetime | None = None
    notes: str | None = Field(default=None, max_length=1000)


class BetSettlement(BaseModel):
    result: Literal["won", "lost", "void"]


def _clv_unavailable(reason: str) -> dict:
    return {
        "available": False,
        "reason": reason,
        "closing_odds": None,
        "closing_observed_at": None,
        "clv_percent": None,
    }


def _clv_for_bets(db: Session, bets: list[BetPlacement]) -> dict[int, dict]:
    """Compute CLV for many bets with bounded bulk queries instead of N+1 reads."""
    results = {
        bet.id: _clv_unavailable("kickoff_missing")
        for bet in bets
        if not bet.kickoff
    }
    eligible = [bet for bet in bets if bet.kickoff]
    if not eligible:
        return results

    event_ids = sorted({str(bet.event_id) for bet in eligible})
    earliest = min(bet.kickoff - timedelta(minutes=15) for bet in eligible)
    latest = max(bet.kickoff for bet in eligible)
    snapshots_by_event: dict[str, list[OddsSnapshot]] = {}

    # Chunk IN clauses to remain below conservative SQLite parameter limits.
    for offset in range(0, len(event_ids), 500):
        chunk = event_ids[offset:offset + 500]
        snapshots = (
            db.query(OddsSnapshot)
            .filter(
                OddsSnapshot.event_id.in_(chunk),
                OddsSnapshot.bookmaker == "sisal",
                OddsSnapshot.playable_it.is_(True),
                OddsSnapshot.is_stale.is_(False),
                OddsSnapshot.derived_from.is_(None),
                OddsSnapshot.bookmaker_country.in_(["IT", "ITALY"]),
                OddsSnapshot.scope == "match",
                OddsSnapshot.period == "full_time",
                OddsSnapshot.fetched_at >= earliest,
                OddsSnapshot.fetched_at < latest,
            )
            .order_by(OddsSnapshot.fetched_at.desc())
            .all()
        )
        for snapshot in snapshots:
            snapshots_by_event.setdefault(str(snapshot.event_id), []).append(snapshot)

    for bet in eligible:
        lower_bound = max(bet.kickoff - timedelta(minutes=15), bet.placed_at)
        candidates = [
            row for row in snapshots_by_event.get(str(bet.event_id), [])
            if row.market == bet.market
            and row.selection == bet.selection
            and row.fetched_at is not None
            and lower_bound <= row.fetched_at < bet.kickoff
            and (
                row.line is None if bet.line is None
                else row.line is not None and abs(float(row.line) - float(bet.line)) <= 1e-9
            )
        ]
        if not candidates:
            results[bet.id] = _clv_unavailable(
                "no_matching_sisal_observation_within_15m_after_placement"
            )
            continue

        closing = max(candidates, key=lambda row: row.fetched_at)
        close_odds = float(closing.odds)
        if close_odds <= 1:
            results[bet.id] = _clv_unavailable("invalid_closing_price")
            continue
        clv = (float(bet.odds) / close_odds - 1.0) * 100.0
        results[bet.id] = {
            "available": True,
            "reason": None,
            "closing_odds": round(close_odds, 4),
            "closing_observed_at": closing.fetched_at.isoformat(),
            "clv_percent": round(clv, 4),
            "method": "decimal_price_ratio_vs_latest_stored_playable_sisal_snapshot_before_kickoff",
        }
    return results


def _clv_for_bet(db: Session, bet: BetPlacement) -> dict:
    return _clv_for_bets(db, [bet]).get(bet.id, _clv_unavailable("kickoff_missing"))


def _serialize_bet(db: Session, bet: BetPlacement, clv: dict | None = None) -> dict:
    return {
        "id": bet.id,
        "event_id": bet.event_id,
        "event": bet.event,
        "league": bet.league,
        "market": bet.market,
        "selection": bet.selection,
        "line": bet.line,
        "bookmaker": bet.bookmaker,
        "odds": bet.odds,
        "stake": bet.stake,
        "placed_at": bet.placed_at.isoformat() if bet.placed_at else None,
        "kickoff": bet.kickoff.isoformat() if bet.kickoff else None,
        "status": bet.status,
        "result": bet.result,
        "profit": bet.profit,
        "settled_at": bet.settled_at.isoformat() if bet.settled_at else None,
        "notes": bet.notes,
        "clv": clv if clv is not None else _clv_for_bet(db, bet),
    }


@router.post("")
def create_bet(payload: BetCreate, db: Session = Depends(get_db)):
    """Create a manual record only after the user has actually placed the bet."""
    placed_at = _utc_naive(payload.placed_at) or datetime.utcnow()
    kickoff = _utc_naive(payload.kickoff)
    if placed_at > datetime.utcnow():
        raise HTTPException(status_code=422, detail="placed_at cannot be in the future.")
    if kickoff and kickoff <= placed_at:
        raise HTTPException(status_code=422, detail="kickoff must be after the placement timestamp.")
    if payload.market.strip().lower() not in {"1x2", "h2h", "match_winner", "over_under", "totals", "btts"}:
        raise HTTPException(status_code=422, detail="Unsupported market for the first ledger version.")
    if payload.market.strip().lower() in {"1x2", "h2h", "match_winner"} and payload.selection.strip().upper() not in {"HOME", "DRAW", "AWAY", "1", "X", "2"}:
        raise HTTPException(status_code=422, detail="For 1X2 use HOME, DRAW or AWAY.")
    snapshot = (
        db.query(OddsSnapshot)
        .filter(
            OddsSnapshot.event_id == payload.event_id,
            OddsSnapshot.bookmaker == "sisal",
            OddsSnapshot.market == payload.market.strip().lower(),
            OddsSnapshot.selection == (payload.selection.strip().upper() if payload.market.strip().lower() in {"1x2", "h2h", "match_winner"} else payload.selection.strip()),
        )
        .order_by(OddsSnapshot.fetched_at.desc())
        .first()
    )
    if kickoff is None and snapshot is not None:
        kickoff = snapshot.commence_time
    bet = BetPlacement(
        event_id=payload.event_id.strip(),
        event=payload.event.strip(),
        league=payload.league.strip() if payload.league else (snapshot.league if snapshot else None),
        market=payload.market.strip().lower(),
        selection=(payload.selection.strip().upper() if payload.market.strip().lower() in {"1x2", "h2h", "match_winner"} else payload.selection.strip()),
        line=payload.line,
        bookmaker="sisal",
        odds=float(payload.odds),
        stake=float(payload.stake),
        placed_at=placed_at,
        kickoff=kickoff,
        status="open",
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(bet)
    db.commit()
    db.refresh(bet)
    return {"bet": _serialize_bet(db, bet), "message": "Bet recorded as manually entered; not imported from a bookmaker account."}


@router.get("")
def list_bets(
    status: str | None = Query(default=None, pattern="^(open|won|lost|void)$"),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(BetPlacement)
    if status:
        query = query.filter(BetPlacement.status == status)
    rows = query.order_by(BetPlacement.placed_at.desc()).limit(limit).all()
    clv_by_bet = _clv_for_bets(db, rows)
    return {
        "items": [_serialize_bet(db, row, clv_by_bet.get(row.id)) for row in rows],
        "count": len(rows),
    }


@router.post("/{bet_id}/settle")
def settle_bet(bet_id: int, payload: BetSettlement, db: Session = Depends(get_db)):
    bet = db.query(BetPlacement).filter(BetPlacement.id == bet_id).first()
    if bet is None:
        raise HTTPException(status_code=404, detail="Bet not found.")
    if bet.status != "open":
        raise HTTPException(status_code=409, detail="Only open bets can be settled.")
    bet.result = payload.result
    bet.status = payload.result
    bet.settled_at = datetime.utcnow()
    bet.profit = (
        round(bet.stake * (bet.odds - 1.0), 2) if payload.result == "won"
        else round(-bet.stake, 2) if payload.result == "lost"
        else 0.0
    )
    db.commit()
    db.refresh(bet)
    return {"bet": _serialize_bet(db, bet)}


@router.get("/analytics")
def bet_ledger_analytics(db: Session = Depends(get_db)):
    rows = db.query(BetPlacement).order_by(BetPlacement.placed_at.asc()).all()
    settled = [row for row in rows if row.status in {"won", "lost", "void"} and row.profit is not None]
    settled.sort(key=lambda row: row.settled_at or row.placed_at)
    total_staked = sum(float(row.stake) for row in settled)
    net_profit = sum(float(row.profit) for row in settled)
    wins = sum(1 for row in settled if row.status == "won")
    losses = sum(1 for row in settled if row.status == "lost")
    voids = sum(1 for row in settled if row.status == "void")
    cumulative = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for row in settled:
        cumulative += float(row.profit or 0)
        peak = max(peak, cumulative)
        max_drawdown = max(max_drawdown, peak - cumulative)

    # Cluster bootstrap by event, not by individual selection, to reduce the
    # false precision caused by multiple bets on the same match.
    event_clusters = {}
    for row in settled:
        cluster = event_clusters.setdefault(row.event_id, [0.0, 0.0])
        cluster[0] += float(row.profit or 0)
        cluster[1] += float(row.stake or 0)
    roi_ci = None
    if len(event_clusters) >= 30:
        clusters = list(event_clusters.values())
        rng = random.Random(20261214)
        bootstrap_rois = []
        for _ in range(2000):
            sample = [clusters[rng.randrange(len(clusters))] for _ in range(len(clusters))]
            sampled_profit = sum(item[0] for item in sample)
            sampled_stake = sum(item[1] for item in sample)
            if sampled_stake > 0:
                bootstrap_rois.append(sampled_profit / sampled_stake * 100.0)
        bootstrap_rois.sort()
        if bootstrap_rois:
            roi_ci = {
                "level": 0.95,
                "lower_percent": round(bootstrap_rois[int(0.025 * (len(bootstrap_rois) - 1))], 4),
                "upper_percent": round(bootstrap_rois[int(0.975 * (len(bootstrap_rois) - 1))], 4),
                "method": "2000 deterministic bootstrap resamples clustered by event_id",
                "independent_events": len(event_clusters),
            }
    clv_by_bet = _clv_for_bets(db, rows)
    available_clv = [item["clv_percent"] for item in clv_by_bet.values() if item.get("available")]
    league_groups = {}
    for row in settled:
        group = league_groups.setdefault(row.league or "Campionato non indicato", {
            "bets_settled": 0, "wins": 0, "losses": 0, "voids": 0,
            "stake": 0.0, "profit": 0.0, "events": set(),
        })
        group["bets_settled"] += 1
        group[{"won": "wins", "lost": "losses", "void": "voids"}[row.status]] += 1
        group["stake"] += float(row.stake or 0)
        group["profit"] += float(row.profit or 0)
        group["events"].add(row.event_id)
    by_league = []
    for league, group in sorted(league_groups.items()):
        by_league.append({
            "league": league,
            "bets_settled": group["bets_settled"],
            "wins": group["wins"],
            "losses": group["losses"],
            "voids": group["voids"],
            "stake": round(group["stake"], 2),
            "net_profit": round(group["profit"], 2),
            "roi_percent": round(group["profit"] / group["stake"] * 100.0, 4) if group["stake"] else None,
            "independent_events": len(group["events"]),
            "confidence_interval_status": "requires_30_independent_events" if len(group["events"]) < 30 else "see_aggregate_interval",
        })
    return {
        "bets_total": len(rows),
        "bets_open": sum(1 for row in rows if row.status == "open"),
        "bets_settled": len(settled),
        "wins": wins,
        "losses": losses,
        "voids": voids,
        "total_staked": round(total_staked, 2),
        "net_profit": round(net_profit, 2),
        "roi_percent": round(net_profit / total_staked * 100.0, 4) if total_staked else None,
        "roi_confidence_interval_95": roi_ci,
        "confidence_interval_status": "available" if roi_ci else "insufficient_independent_events_requires_30",
        "yield_percent": round(net_profit / total_staked * 100.0, 4) if total_staked else None,
        "max_drawdown_currency": round(max_drawdown, 2),
        "by_league": by_league,
        "clv_observations": len(available_clv),
        "clv_coverage_percent": round(len(available_clv) / len(rows) * 100.0, 2) if rows else None,
        "average_clv_percent": round(sum(available_clv) / len(available_clv), 4) if available_clv else None,
        "methodology": "ROI/yield use settled stakes only; drawdown is peak-to-trough cumulative net profit in settlement order. ROI confidence interval uses 2,000 deterministic bootstrap resamples clustered by event_id and is withheld below 30 independent events. CLV uses only a matching playable Sisal snapshot observed after placement and within 15 minutes before known kickoff.",
    }
