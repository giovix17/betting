"""Read-only historical coverage and per-league model calibration diagnostics."""
import json
from sqlalchemy import func
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends

from app.database.db import get_db
from app.database.models import HistoricalMatch, HistoricalBacktestRun, HistoricalModelRun

router = APIRouter()

COMPETITIONS = {
    "SA": "Serie A",
    "PL": "Premier League",
    "BL1": "Bundesliga",
    "PD": "La Liga",
    "FL1": "Ligue 1",
}


@router.get("/coverage")
def top_five_historical_coverage(db: Session = Depends(get_db)):
    """Return observed historical rows only; never infer missing fixtures or completeness."""
    rows = (
        db.query(
            HistoricalMatch.competition,
            HistoricalMatch.season,
            func.count(HistoricalMatch.id),
            func.min(HistoricalMatch.match_date),
            func.max(HistoricalMatch.match_date),
            func.count(func.distinct(HistoricalMatch.source)),
        )
        .filter(HistoricalMatch.competition.in_(list(COMPETITIONS)))
        .group_by(HistoricalMatch.competition, HistoricalMatch.season)
        .order_by(HistoricalMatch.competition, HistoricalMatch.season)
        .all()
    )

    by_competition = {code: [] for code in COMPETITIONS}
    total_matches = 0
    for code, season, count, first_date, last_date, source_count in rows:
        count = int(count)
        total_matches += count
        by_competition[code].append({
            "season": season,
            "matches": count,
            "from": first_date.date().isoformat(),
            "to": last_date.date().isoformat(),
            "distinct_sources": int(source_count),
            "status": "available",
        })

    leagues = []
    for code, name in COMPETITIONS.items():
        seasons = by_competition[code]
        leagues.append({
            "competition": code,
            "name": name,
            "matches": sum(item["matches"] for item in seasons),
            "seasons_available": len(seasons),
            "first_match": min((item["from"] for item in seasons), default=None),
            "last_match": max((item["to"] for item in seasons), default=None),
            "seasons": seasons,
            "status": "available" if seasons else "no_data",
        })

    return {
        "leagues": leagues,
        "total_matches": total_matches,
        "seasons_available": sum(item["seasons_available"] for item in leagues),
        "source_policy": "Observed completed results only; no missing matches are estimated or synthesized.",
    }


def _model_converged(model_json: str | None):
    if not model_json:
        return None
    try:
        payload = json.loads(model_json)
        return payload.get("converged") if isinstance(payload, dict) else None
    except (TypeError, ValueError):
        return None

@router.get("/calibration")
def top_five_model_calibration(db: Session = Depends(get_db)):
    """Expose the latest chronological validation per league; never enable betting."""
    validations = (
        db.query(HistoricalBacktestRun)
        .filter(HistoricalBacktestRun.competition.in_(list(COMPETITIONS)))
        .order_by(HistoricalBacktestRun.created_at.desc(), HistoricalBacktestRun.id.desc())
        .all()
    )
    models = (
        db.query(HistoricalModelRun)
        .filter(HistoricalModelRun.competition.in_(list(COMPETITIONS)))
        .order_by(HistoricalModelRun.trained_at.desc(), HistoricalModelRun.id.desc())
        .all()
    )
    latest_validation = {}
    latest_model = {}
    for row in validations:
        latest_validation.setdefault(row.competition, row)
    for row in models:
        latest_model.setdefault(row.competition, row)

    results = []
    for code, name in COMPETITIONS.items():
        validation = latest_validation.get(code)
        model = latest_model.get(code)
        metrics = {}
        fold_results = []
        if validation:
            try:
                payload = json.loads(validation.metrics_json)
                metrics = payload.get("aggregate_metrics") or {}
                fold_results = payload.get("fold_results") or []
            except (TypeError, ValueError, AttributeError):
                metrics = {}
        sample = int(validation.test_matches_evaluated) if validation else 0
        log_loss = metrics.get("log_loss")
        brier = metrics.get("brier_score")
        calibration_error = metrics.get("top_class_expected_calibration_error")
        brier_skill = metrics.get("brier_skill_vs_uniform")
        complete = all(isinstance(value, (int, float)) for value in (log_loss, brier, calibration_error, brier_skill))
        results.append({
            "competition": code,
            "name": name,
            "status": "evaluated" if complete and sample > 0 else ("validation_unavailable" if validation else "not_prepared"),
            "validation": {
                "run_id": validation.id,
                "created_at": validation.created_at.isoformat() if validation.created_at else None,
                "cutoff_date": validation.cutoff_date.date().isoformat() if validation.cutoff_date else None,
                "training_matches": validation.training_matches,
                "test_matches_evaluated": sample,
                "folds_completed": len(fold_results),
                "log_loss": log_loss,
                "brier_score": brier,
                "brier_skill_vs_uniform": brier_skill,
                "calibration_error": calibration_error,
                "status": validation.status,
            } if validation else None,
            "model": {
                "run_id": model.id,
                "trained_at": model.trained_at.isoformat() if model.trained_at else None,
                "matches_used": model.matches_used,
                "status": model.model_status,
                "converged": _model_converged(model.model_json),
            } if model else None,
            "interpretation": (
                "Metriche di validazione cronologica disponibili; uso di ricerca, non autorizzazione al betting."
                if complete else
                "Metriche insufficienti o non disponibili; nessuna inferenza sulla qualità predittiva."
            ),
        })
    return {
        "leagues": results,
        "evaluated_leagues": sum(item["status"] == "evaluated" for item in results),
        "value_scanner_enabled": False,
        "policy": "Le metriche sono riferite all'ultima validazione walk-forward salvata per campionato. Non sono probabilità di vincita né garanzie di profitto; il Value Scanner resta disabilitato.",
    }
