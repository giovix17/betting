"""Expanding-window walk-forward validation endpoint."""
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import HistoricalMatch, HistoricalBacktestRun
from app.models.backtest import run_walk_forward_backtest, run_calibrated_ensemble_backtest

router = APIRouter()


@router.post("/walk-forward")
def run_historical_walk_forward(
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=3, max_length=20),
    n_splits: int = Query(4, ge=2, le=8),
    initial_train_fraction: float = Query(0.6, ge=0.4, le=0.8),
    db: Session = Depends(get_db),
):
    """Refit Dixon-Coles on expanding past-only windows and score future blocks."""
    rows_query = db.query(HistoricalMatch).filter(
        HistoricalMatch.competition == competition.strip().upper()
    )
    if season.strip().lower() != "all":
        rows_query = rows_query.filter(HistoricalMatch.season == season.strip())
    rows = rows_query.order_by(HistoricalMatch.match_date.asc(), HistoricalMatch.id.asc()).all()
    observations = [{
        "date": row.match_date.date().isoformat(),
        "home_team": row.home_team,
        "away_team": row.away_team,
        "home_goals": row.home_goals,
        "away_goals": row.away_goals,
    } for row in rows]
    try:
        result = run_walk_forward_backtest(
            observations,
            n_splits=n_splits,
            initial_train_fraction=initial_train_fraction,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f"Walk-forward validation unavailable: {exc}") from exc

    total_test_available = sum(fold["test_matches_available"] for fold in result["fold_results"])
    first_cutoff = result["fold_results"][0]["cutoff_date"]
    run = HistoricalBacktestRun(
        competition=competition.strip().upper(),
        season="all" if season.strip().lower() == "all" else season.strip(),
        training_matches=result["training_matches_first_fold"],
        test_matches_available=total_test_available,
        test_matches_evaluated=result["test_matches_evaluated"],
        cutoff_date=datetime.fromisoformat(first_cutoff),
        metrics_json=json.dumps(result, separators=(",", ":")),
        status=result["status"],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"backtest_run_id": run.id, **result}



@router.post("/calibrated-ensemble")
def run_historical_calibrated_ensemble(
    competition: str = Query(..., min_length=2, max_length=80),
    season: str = Query(..., min_length=3, max_length=20),
    train_fraction: float = Query(0.6, ge=0.5, le=0.75),
    validation_fraction: float = Query(0.2, ge=0.1, le=0.3),
    db: Session = Depends(get_db),
):
    """Fit on train, calibrate on validation, and report only a later untouched test."""
    rows_query = db.query(HistoricalMatch).filter(
        HistoricalMatch.competition == competition.strip().upper()
    )
    if season.strip().lower() != "all":
        rows_query = rows_query.filter(HistoricalMatch.season == season.strip())
    rows = rows_query.order_by(HistoricalMatch.match_date.asc(), HistoricalMatch.id.asc()).all()
    observations = [{
        "date": row.match_date.date().isoformat(),
        "home_team": row.home_team,
        "away_team": row.away_team,
        "home_goals": row.home_goals,
        "away_goals": row.away_goals,
    } for row in rows]
    try:
        result = run_calibrated_ensemble_backtest(
            observations,
            train_fraction=train_fraction,
            validation_fraction=validation_fraction,
        )
    except (ValueError, ArithmeticError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Calibrated ensemble validation unavailable: {exc}",
        ) from exc

    partitions = result["partitions"]
    run = HistoricalBacktestRun(
        competition=competition.strip().upper(),
        season="all" if season.strip().lower() == "all" else season.strip(),
        training_matches=partitions["training"]["matches"],
        test_matches_available=partitions["test"]["matches_available"],
        test_matches_evaluated=partitions["test"]["matches_evaluated"],
        cutoff_date=datetime.fromisoformat(partitions["validation"]["from"]),
        metrics_json=json.dumps(result, separators=(",", ":")),
        status=result["status"],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return {"backtest_run_id": run.id, **result}
