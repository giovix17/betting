"""Evidence-first fixture matching, immutable prediction archive and research dashboards.

Matching is deterministic and fail-closed. Predictions and their observed outcomes
are append-only; missing evidence is represented as unavailable, never as zero.
"""
import hashlib
import json
import math
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import (
    Match, TeamIdentity, TeamAlias, OddsSnapshot, HistoricalMatch,
    HistoricalBacktestRun, HistoricalModelRun, BetPlacement,
    PredictionArchive, PredictionOutcome,
)

router = APIRouter()
COMPETITIONS = {"SA", "PL", "BL1", "PD", "FL1"}
OUTCOMES = {"HOME", "DRAW", "AWAY"}


def _norm(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _utc_naive(value):
    if value is None:
        return None
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if value.tzinfo:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _team_identity(db, competition, name):
    key = _norm(name)
    canonical = db.query(TeamIdentity).filter(
        TeamIdentity.competition == competition, TeamIdentity.canonical_key == key
    ).first()
    if canonical:
        return canonical.id, canonical.canonical_key, "canonical_registry"
    alias = db.query(TeamAlias).filter(
        TeamAlias.competition == competition, TeamAlias.alias_key == key
    ).first()
    if alias:
        team = db.query(TeamIdentity).filter(TeamIdentity.id == alias.team_identity_id).first()
        if team:
            return team.id, team.canonical_key, "verified_alias"
    return None, key, "exact_normalized_name"


class FixtureMatchRequest(BaseModel):
    competition: str = Field(min_length=2, max_length=8)
    home_team: str = Field(min_length=2, max_length=120)
    away_team: str = Field(min_length=2, max_length=120)
    kickoff: datetime
    provider_fixture_id: str | None = Field(default=None, max_length=160)
    window_minutes: int = Field(default=180, ge=0, le=1440)
    limit: int = Field(default=10, ge=1, le=50)


@router.get("/fixtures/available")
def available_research_fixtures(
    competition: str | None = None,
    days: int = Query(default=21, ge=1, le=60),
    limit: int = Query(default=150, ge=1, le=300),
    db: Session = Depends(get_db),
):
    """List real upcoming fixtures and disclose whether an isolated model can evaluate them."""
    from app.api.analysis import _canonical_competition, _resolve_model_team

    now = datetime.utcnow()
    end = now + timedelta(days=days)
    query = db.query(Match).filter(
        func.coalesce(Match.kickoff, Match.date) >= now,
        func.coalesce(Match.kickoff, Match.date) <= end,
    )
    if competition:
        code = _canonical_competition(competition)
        if code not in COMPETITIONS:
            raise HTTPException(status_code=422, detail="Unsupported competition.")
        query = query.filter(Match.competition.in_([code, competition.strip()]))
    rows = query.order_by(func.coalesce(Match.kickoff, Match.date).asc(), Match.id.asc()).limit(limit).all()

    model_runs = (
        db.query(HistoricalModelRun)
        .filter(HistoricalModelRun.season == "all", HistoricalModelRun.competition.in_(list(COMPETITIONS)))
        .order_by(HistoricalModelRun.trained_at.desc(), HistoricalModelRun.id.desc())
        .all()
    )
    models = {}
    for run in model_runs:
        models.setdefault(run.competition, run)

    items = []
    for row in rows:
        code = _canonical_competition(row.competition)
        if code not in COMPETITIONS:
            continue
        model = models.get(code)
        readiness = "MODEL_NOT_TRAINED"
        if model:
            try:
                fitted = json.loads(model.model_json or "{}")
                teams = fitted.get("teams") or {}
                home = _resolve_model_team(row.home_team, teams)
                away = _resolve_model_team(row.away_team, teams)
                readiness = "READY_FOR_RESEARCH" if home and away and home != away else "TEAM_MAPPING_UNAVAILABLE"
            except (TypeError, ValueError):
                readiness = "MODEL_INVALID"
        kickoff = _utc_naive(row.kickoff or row.date)
        items.append({
            "match_id": row.id,
            "competition": code,
            "competition_label": {"SA": "Serie A", "PL": "Premier League", "BL1": "Bundesliga", "PD": "La Liga", "FL1": "Ligue 1"}[code],
            "home_team": row.home_team,
            "away_team": row.away_team,
            "kickoff": kickoff.isoformat() if kickoff else None,
            "source": row.source,
            "source_updated_at": row.source_updated_at.isoformat() if row.source_updated_at else None,
            "evaluation_status": readiness,
            "model_run_id": model.id if model else None,
            "model_matches_used": model.matches_used if model else None,
        })
    return {
        "items": items,
        "count": len(items),
        "window_days": days,
        "generated_at": now.isoformat() + "Z",
        "policy": "Solo fixture reali già presenti nel database. I modelli sono isolati per competizione; nessun dato sintetico, fuzzy matching o riuso cross-league.",
    }


@router.post("/fixtures/match")
def match_fixture(payload: FixtureMatchRequest, db: Session = Depends(get_db)):
    """Return ranked evidence; never writes links or auto-selects an ambiguous candidate."""
    competition = payload.competition.strip().upper()
    if competition not in COMPETITIONS:
        raise HTTPException(status_code=422, detail="Competition must be one of SA, PL, BL1, PD, FL1.")
    kickoff = _utc_naive(payload.kickoff)
    if kickoff is None:
        raise HTTPException(status_code=422, detail="Invalid kickoff timestamp.")
    home_id, home_key, home_method = _team_identity(db, competition, payload.home_team)
    away_id, away_key, away_method = _team_identity(db, competition, payload.away_team)
    if not home_key or not away_key or home_key == away_key:
        raise HTTPException(status_code=422, detail="Home and away team identities must be distinct and non-empty.")

    start, end = kickoff - timedelta(minutes=payload.window_minutes), kickoff + timedelta(minutes=payload.window_minutes)
    rows = db.query(Match).filter(
        Match.competition == competition,
        Match.kickoff >= start,
        Match.kickoff <= end,
    ).order_by(Match.kickoff.asc(), Match.id.asc()).limit(500).all()
    candidates = []
    for row in rows:
        row_home_id, row_home_key, row_home_method = _team_identity(db, competition, row.home_team)
        row_away_id, row_away_key, row_away_method = _team_identity(db, competition, row.away_team)
        home_match = (home_id is not None and row_home_id == home_id) or (home_id is None and row_home_id is None and row_home_key == home_key)
        away_match = (away_id is not None and row_away_id == away_id) or (away_id is None and row_away_id is None and row_away_key == away_key)
        if not home_match or not away_match:
            continue
        row_kickoff = _utc_naive(row.kickoff or row.date)
        if row_kickoff is None:
            continue
        delta_minutes = abs((row_kickoff - kickoff).total_seconds()) / 60
        time_score = 20 if delta_minutes <= 5 else 15 if delta_minutes <= 15 else 10 if delta_minutes <= 30 else 5
        score = 20 + 30 + 30 + time_score
        evidence = [
            {"field": "competition", "status": "exact", "points": 20},
            {"field": "home_team", "status": home_method if home_match else "mismatch", "points": 30},
            {"field": "away_team", "status": away_method if away_match else "mismatch", "points": 30},
            {"field": "kickoff", "status": "within_5m" if delta_minutes <= 5 else "within_15m" if delta_minutes <= 15 else "within_30m" if delta_minutes <= 30 else "within_window", "points": time_score, "delta_minutes": round(delta_minutes, 2)},
        ]
        candidates.append({
            "match_id": row.id, "competition": row.competition,
            "home_team": row.home_team, "away_team": row.away_team,
            "kickoff": row_kickoff.isoformat(), "source": row.source,
            "source_updated_at": row.source_updated_at.isoformat() if row.source_updated_at else None,
            "score": score, "evidence": evidence,
        })
    candidates.sort(key=lambda item: (-item["score"], item["match_id"]))
    top = candidates[:payload.limit]
    unambiguous = len(candidates) == 1
    best_score = top[0]["score"] if top else 0
    status = "MATCHED_HIGH_CONFIDENCE" if unambiguous and best_score >= 95 else "REVIEW_REQUIRED" if top else "UNMATCHED"
    return {
        "status": status,
        "selected_match_id": top[0]["match_id"] if status == "MATCHED_HIGH_CONFIDENCE" else None,
        "candidates": top,
        "candidate_count": len(candidates),
        "input": {"competition": competition, "home_team": payload.home_team, "away_team": payload.away_team, "kickoff": kickoff.isoformat(), "provider_fixture_id": payload.provider_fixture_id},
        "policy": "No fuzzy matching, no inferred provider-ID equivalence and no automatic database linking. A candidate is selected only when exactly one high-confidence result exists.",
    }


class PredictionArchiveCreate(BaseModel):
    event_id: str = Field(min_length=1, max_length=160)
    competition: str = Field(min_length=2, max_length=8)
    home_team: str = Field(min_length=2, max_length=120)
    away_team: str = Field(min_length=2, max_length=120)
    kickoff: datetime | None = None
    market: str = Field(default="1X2", min_length=2, max_length=40)
    probabilities: dict[str, float]
    model_name: str = Field(min_length=2, max_length=80)
    model_version: str = Field(min_length=1, max_length=80)
    model_run_id: int | None = Field(default=None, gt=0)
    data_provenance: list[str] = Field(min_length=1, max_length=30)
    input_hash: str = Field(min_length=16, max_length=64)


class PredictionOutcomeCreate(BaseModel):
    actual_outcome: str
    source: str = Field(min_length=2, max_length=160)
    source_reference: str = Field(min_length=3, max_length=500)


def _serialize_prediction(row):
    return {
        "id": row.id, "event_id": row.event_id, "competition": row.competition,
        "home_team": row.home_team, "away_team": row.away_team,
        "kickoff": row.kickoff.isoformat() if row.kickoff else None,
        "market": row.market, "probabilities": json.loads(row.probabilities_json),
        "model": {"name": row.model_name, "version": row.model_version, "run_id": row.model_run_id},
        "data_provenance": json.loads(row.data_provenance_json),
        "input_hash": row.input_hash, "fingerprint": row.fingerprint,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@router.post("/predictions/archive", status_code=201)
def archive_prediction(payload: PredictionArchiveCreate, db: Session = Depends(get_db)):
    competition = payload.competition.strip().upper()
    if competition not in COMPETITIONS:
        raise HTTPException(status_code=422, detail="Competition must be one of SA, PL, BL1, PD, FL1.")
    probabilities = {key.upper(): float(value) for key, value in payload.probabilities.items()}
    if set(probabilities) != OUTCOMES or any(not math.isfinite(v) or v < 0 or v > 1 for v in probabilities.values()):
        raise HTTPException(status_code=422, detail="1X2 probabilities must contain HOME, DRAW and AWAY in [0,1].")
    if abs(sum(probabilities.values()) - 1.0) > 0.001:
        raise HTTPException(status_code=422, detail="1X2 probabilities must sum to 1 within 0.001.")
    if payload.model_run_id and db.query(HistoricalModelRun).filter(HistoricalModelRun.id == payload.model_run_id).first() is None:
        raise HTTPException(status_code=404, detail="Referenced model run does not exist.")
    normalized = {
        "event_id": payload.event_id.strip(), "competition": competition,
        "home_team": payload.home_team.strip(), "away_team": payload.away_team.strip(),
        "kickoff": _utc_naive(payload.kickoff).isoformat() if payload.kickoff else None,
        "market": payload.market.strip().upper(), "probabilities": probabilities,
        "model_name": payload.model_name.strip(), "model_version": payload.model_version.strip(),
        "model_run_id": payload.model_run_id, "data_provenance": payload.data_provenance,
        "input_hash": payload.input_hash,
    }
    fingerprint = hashlib.sha256(json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    existing = db.query(PredictionArchive).filter(PredictionArchive.fingerprint == fingerprint).first()
    if existing:
        return {"prediction": _serialize_prediction(existing), "created": False, "message": "Identical prediction snapshot already archived; no duplicate row created."}
    row = PredictionArchive(
        fingerprint=fingerprint, event_id=normalized["event_id"], competition=competition,
        home_team=normalized["home_team"], away_team=normalized["away_team"],
        kickoff=_utc_naive(payload.kickoff), market=normalized["market"],
        probabilities_json=json.dumps(probabilities, sort_keys=True),
        model_name=normalized["model_name"], model_version=normalized["model_version"],
        model_run_id=payload.model_run_id,
        data_provenance_json=json.dumps(payload.data_provenance),
        input_hash=payload.input_hash,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.query(PredictionArchive).filter(PredictionArchive.fingerprint == fingerprint).first()
        if row is None:
            raise HTTPException(status_code=409, detail="Prediction archive conflict; retry safely.")
        return {"prediction": _serialize_prediction(row), "created": False}
    db.refresh(row)
    return {"prediction": _serialize_prediction(row), "created": True, "message": "Immutable prediction snapshot stored with model and data provenance."}


@router.post("/predictions/archive-from-evaluation/{match_id}", status_code=201)
def archive_from_research_evaluation(match_id: int, db: Session = Depends(get_db)):
    """Archive the actual stored-model evaluation for a fixture without manual probability re-entry."""
    from app.api.analysis import research_evaluation

    evaluation = research_evaluation(match_id, db)
    if evaluation.get("status") != "RESEARCH_ONLY" or not evaluation.get("probabilities"):
        raise HTTPException(
            status_code=409,
            detail={
                "message": "A complete research-only model evaluation is not available for this fixture.",
                "evaluation_status": evaluation.get("status"),
            },
        )
    match = db.query(Match).filter(Match.id == match_id).first()
    model_run_id = evaluation.get("model_run_id")
    model_run = db.query(HistoricalModelRun).filter(HistoricalModelRun.id == model_run_id).first()
    if match is None or model_run is None:
        raise HTTPException(status_code=409, detail="Fixture or source model run is no longer available.")
    model_digest = hashlib.sha256((model_run.model_json or "").encode()).hexdigest()
    kickoff = match.kickoff or match.date
    source_stamp = match.source_updated_at.isoformat() if match.source_updated_at else "unknown"
    input_material = {
        "match_id": match.id, "competition": match.competition,
        "home_team": match.home_team, "away_team": match.away_team,
        "kickoff": kickoff.isoformat() if kickoff else None,
        "fixture_source": match.source or "unknown",
        "fixture_source_updated_at": source_stamp,
        "model_run_id": model_run.id, "model_json_sha256": model_digest,
        "probabilities": evaluation["probabilities"],
    }
    input_hash = hashlib.sha256(json.dumps(input_material, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    payload = PredictionArchiveCreate(
        event_id=f"fixture:{match.id}",
        competition=model_run.competition,
        home_team=match.home_team,
        away_team=match.away_team,
        kickoff=kickoff,
        market="1X2",
        probabilities={
            "HOME": evaluation["probabilities"]["home_win"],
            "DRAW": evaluation["probabilities"]["draw"],
            "AWAY": evaluation["probabilities"]["away_win"],
        },
        model_name="Dixon-Coles",
        model_version=f"historical-run:{model_run.id}",
        model_run_id=model_run.id,
        data_provenance=[
            f"historical_model_run:{model_run.id}",
            f"model_json_sha256:{model_digest}",
            f"fixture_id:{match.id}",
            f"fixture_source:{match.source or 'unknown'}",
            f"fixture_source_updated_at:{source_stamp}",
        ],
        input_hash=input_hash,
    )
    result = archive_prediction(payload, db)
    result["source_evaluation_status"] = evaluation["status"]
    result["message"] = "La previsione è stata acquisita direttamente dal modello storico associato alla fixture; nessuna probabilità è stata reinserita manualmente."
    return result


@router.get("/predictions/archive")
def list_prediction_archive(
    competition: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(PredictionArchive)
    if competition:
        code = competition.strip().upper()
        if code not in COMPETITIONS:
            raise HTTPException(status_code=422, detail="Unsupported competition.")
        query = query.filter(PredictionArchive.competition == code)
    rows = query.order_by(PredictionArchive.created_at.desc(), PredictionArchive.id.desc()).limit(limit).all()
    return {"items": [_serialize_prediction(row) for row in rows], "count": len(rows), "immutable": True}


@router.post("/predictions/archive/{prediction_id}/outcome", status_code=201)
def record_prediction_outcome(prediction_id: int, payload: PredictionOutcomeCreate, db: Session = Depends(get_db)):
    outcome = payload.actual_outcome.strip().upper()
    if outcome not in OUTCOMES:
        raise HTTPException(status_code=422, detail="actual_outcome must be HOME, DRAW or AWAY.")
    prediction = db.query(PredictionArchive).filter(PredictionArchive.id == prediction_id).first()
    if prediction is None:
        raise HTTPException(status_code=404, detail="Archived prediction not found.")
    existing = db.query(PredictionOutcome).filter(PredictionOutcome.prediction_id == prediction_id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Outcome already recorded; archived predictions and outcomes are immutable.")
    row = PredictionOutcome(
        prediction_id=prediction_id, actual_outcome=outcome,
        source=payload.source.strip(), source_reference=payload.source_reference.strip(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Outcome already recorded.") from exc
    db.refresh(row)
    return {"prediction_id": prediction_id, "actual_outcome": outcome, "source": row.source, "source_reference": row.source_reference, "observed_at": row.observed_at.isoformat()}


@router.get("/quality/overview")
def data_quality_overview(db: Session = Depends(get_db)):
    now = datetime.utcnow()
    matches = db.query(Match).all()
    historical = db.query(HistoricalMatch).all()
    odds = db.query(OddsSnapshot).all()
    fixtures_missing_source = sum(not bool((row.source or "").strip()) for row in matches)
    fixtures_missing_timestamp = sum(row.source_updated_at is None for row in matches)
    upcoming_matches = [
        row for row in matches
        if _utc_naive(row.kickoff or row.date) is not None
        and _utc_naive(row.kickoff or row.date) >= now
        and str(row.status or "").casefold() not in {"finished", "complete", "completed"}
    ]
    fixtures_stale = sum(row.source_updated_at is None or row.source_updated_at < now - timedelta(hours=24) for row in upcoming_matches)
    historical_missing_source = sum(not bool((row.source or "").strip()) for row in historical)
    odds_stale = sum(bool(row.is_stale) for row in odds)
    odds_missing_provenance = sum(not bool((row.source or "").strip()) or row.derived_from is not None for row in odds)
    dimensions = [
        {"id": "fixtures_source", "label": "Fixture con fonte dichiarata", "observed": len(matches)-fixtures_missing_source, "total": len(matches), "missing": fixtures_missing_source, "status": "unavailable" if not matches else "pass" if fixtures_missing_source == 0 else "warning"},
        {"id": "fixtures_freshness", "label": "Fixture future aggiornate nelle ultime 24 ore", "observed": len(upcoming_matches)-fixtures_stale, "total": len(upcoming_matches), "missing": fixtures_stale, "status": "unavailable" if not upcoming_matches else "warning" if fixtures_stale else "pass"},
        {"id": "fixtures_source_timestamp", "label": "Timestamp fonte fixture", "observed": len(matches)-fixtures_missing_timestamp, "total": len(matches), "missing": fixtures_missing_timestamp, "status": "unavailable" if not matches else "warning" if fixtures_missing_timestamp else "pass"},
        {"id": "historical_source", "label": "Risultati storici con fonte", "observed": len(historical)-historical_missing_source, "total": len(historical), "missing": historical_missing_source, "status": "unavailable" if not historical else "warning" if historical_missing_source else "pass"},
        {"id": "odds_freshness", "label": "Quote non marcate obsolete", "observed": len(odds)-odds_stale, "total": len(odds), "missing": odds_stale, "status": "unavailable" if not odds else "warning" if odds_stale else "pass"},
        {"id": "odds_provenance", "label": "Quote con fonte dichiarata e non derivata", "observed": len(odds)-odds_missing_provenance, "total": len(odds), "missing": odds_missing_provenance, "status": "unavailable" if not odds else "warning" if odds_missing_provenance else "pass"},
    ]
    total = sum(item["total"] for item in dimensions)
    known = sum(item["total"] for item in dimensions if item["status"] != "unavailable")
    return {
        "generated_at": now.isoformat() + "Z",
        "overall_status": (
            "NO_DATA" if not total
            else "WARNINGS" if any(item["status"] == "warning" for item in dimensions)
            else "PARTIAL" if any(item["status"] == "unavailable" for item in dimensions)
            else "HEALTHY"
        ),
        "dimensions": dimensions,
        "counts": {"fixtures": len(matches), "historical_results": len(historical), "odds_snapshots": len(odds)},
        "unknowns": [item["id"] for item in dimensions if item["status"] == "unavailable"],\n        "known_dimensions": known,\n        "total_dimensions": len(dimensions),
        "policy": "Lo stato complessivo distingue assenza totale di dati, copertura parziale, anomalie e controlli superati. Ogni dimensione resta visibile; dati assenti non vengono trasformati in zero o in qualità positiva. La fonte dichiarata non implica che il feed sia first-party.",
    }


@router.get("/validation/comparisons")
def validation_comparisons(
    competition: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    query = db.query(HistoricalBacktestRun)
    if competition:
        code = competition.strip().upper()
        if code not in COMPETITIONS:
            raise HTTPException(status_code=422, detail="Unsupported competition.")
        query = query.filter(HistoricalBacktestRun.competition == code)
    rows = query.order_by(HistoricalBacktestRun.created_at.desc(), HistoricalBacktestRun.id.desc()).limit(limit).all()
    items = []
    for row in rows:
        try:
            payload = json.loads(row.metrics_json or "{}")
        except (TypeError, ValueError):
            payload = {}
        metrics = payload.get("aggregate_metrics") or payload.get("metrics") or {}
        if not isinstance(metrics, dict):
            metrics = {}
        items.append({
            "run_id": row.id, "competition": row.competition, "season": row.season,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "status": row.status, "training_matches": row.training_matches,
            "test_matches_available": row.test_matches_available,
            "test_matches_evaluated": row.test_matches_evaluated,
            "cutoff_date": row.cutoff_date.date().isoformat() if row.cutoff_date else None,
            "metrics": {key: metrics.get(key) for key in ("log_loss", "brier_score", "brier_skill_vs_uniform", "top_class_expected_calibration_error", "uniform_baseline_log_loss")},
            "folds_completed": payload.get("folds_completed", len(payload.get("fold_results") or [])),
            "model_comparison": payload.get("model_comparison"),
        })
    return {"items": items, "count": len(items), "policy": "Run cronologici salvati; valori mancanti sono null, non stimati. Confronti validi solo a parità di competizione, periodo e protocollo."}


@router.get("/performance/overview")
def performance_overview(db: Session = Depends(get_db)):
    bets = db.query(BetPlacement).order_by(BetPlacement.placed_at.asc()).all()
    settled = sorted([row for row in bets if row.status in {"won", "lost", "void"} and row.profit is not None], key=lambda row: row.settled_at or row.placed_at)
    stake = sum(float(row.stake) for row in settled)
    profit = sum(float(row.profit) for row in settled)
    peak = 0.0
    cumulative = 0.0
    drawdown = 0.0
    for row in settled:
        cumulative += float(row.profit)
        peak = max(peak, cumulative)
        drawdown = max(drawdown, peak-cumulative)
    from app.api.bet_ledger import _clv_for_bets
    clv_results = _clv_for_bets(db, bets)
    clv = [
        result["clv_percent"]
        for result in clv_results.values()
        if result.get("available")
    ]
    outcome_rows = (
        db.query(PredictionArchive, PredictionOutcome)
        .join(PredictionOutcome, PredictionOutcome.prediction_id == PredictionArchive.id)
        .order_by(PredictionOutcome.observed_at.asc(), PredictionOutcome.id.asc())
        .all()
    )
    brier_values, log_losses = [], []
    for prediction, outcome in outcome_rows:
        probs = json.loads(prediction.probabilities_json)
        actual = outcome.actual_outcome
        if set(probs) != OUTCOMES or actual not in OUTCOMES:
            continue
        brier_values.append(sum((probs[key] - (1.0 if key == actual else 0.0)) ** 2 for key in OUTCOMES))
        log_losses.append(-math.log(max(probs[actual], 1e-15)))
    return {
        "bets": {"total": len(bets), "settled": len(settled), "open": sum(row.status == "open" for row in bets), "stake": round(stake, 2) if settled else None, "net_profit": round(profit, 2) if settled else None, "roi_percent": round(profit/stake*100, 4) if stake else None, "max_drawdown_currency": round(drawdown, 2) if settled else None},
        "clv": {"observations": len(clv), "coverage_percent": round(len(clv)/len(bets)*100, 2) if bets else None, "average_percent": round(sum(clv)/len(clv), 4) if clv else None, "status": "available" if clv else "unavailable"},
        "prediction_quality": {"settled_predictions": len(brier_values), "brier_score": round(sum(brier_values)/len(brier_values), 6) if brier_values else None, "log_loss": round(sum(log_losses)/len(log_losses), 6) if log_losses else None, "status": "available" if brier_values else "unavailable", "outcome_source": "user-registered sourced outcome"},
        "methodology": "ROI and drawdown use manually recorded settled wagers only. CLV uses matching playable Sisal snapshots. Brier and Log Loss use archived 1X2 probabilities and separately sourced outcomes. No missing metric is imputed.",
    }
