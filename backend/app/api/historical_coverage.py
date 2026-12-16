"""Read-only historical coverage and per-league model calibration diagnostics."""
import json
from difflib import SequenceMatcher
from datetime import datetime
import re
import unicodedata
from collections import Counter, defaultdict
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
        payload = {}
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
                "confidence_intervals_95": metrics.get("confidence_intervals_95"),
                "uncertainty_note": payload.get("uncertainty_note"),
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


def _team_identity(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", normalized.casefold())


@router.get("/coverage/audit")
def historical_archive_audit(db: Session = Depends(get_db)):
    """Read-only anomaly audit; findings are flags for review, never automatic corrections."""
    rows = (
        db.query(HistoricalMatch)
        .filter(HistoricalMatch.competition.in_(list(COMPETITIONS)))
        .order_by(HistoricalMatch.competition, HistoricalMatch.season, HistoricalMatch.match_date, HistoricalMatch.id)
        .all()
    )
    duplicate_groups = defaultdict(list)
    team_spellings = defaultdict(set)
    source_counts = Counter()
    season_dates = defaultdict(list)
    same_team = []
    extreme_scores = []
    invalid_scores = []
    for row in rows:
        home_key = _team_identity(row.home_team)
        away_key = _team_identity(row.away_team)
        identity = (row.competition, row.season, row.match_date.date(), home_key, away_key)
        duplicate_groups[identity].append(row)
        team_spellings[(row.competition, home_key)].add(row.home_team.strip())
        team_spellings[(row.competition, away_key)].add(row.away_team.strip())
        source_counts[(row.competition, row.source)] += 1
        season_dates[(row.competition, row.season)].append(row.match_date.date())
        if not home_key or not away_key or home_key == away_key:
            same_team.append({
                "id": row.id, "competition": row.competition, "season": row.season,
                "date": row.match_date.date().isoformat(),
                "home_team": row.home_team, "away_team": row.away_team,
            })
        if row.home_goals is None or row.away_goals is None or row.home_goals < 0 or row.away_goals < 0:
            invalid_scores.append({"id": row.id, "competition": row.competition, "season": row.season})
        elif row.home_goals > 10 or row.away_goals > 10:
            extreme_scores.append({
                "id": row.id, "competition": row.competition, "season": row.season,
                "date": row.match_date.date().isoformat(),
                "score": f"{row.home_goals}-{row.away_goals}",
            })

    duplicates = [
        {
            "competition": key[0], "season": key[1], "date": key[2].isoformat(),
            "home_team": values[0].home_team, "away_team": values[0].away_team,
            "record_ids": [item.id for item in values],
            "sources": sorted({item.source for item in values}),
        }
        for key, values in duplicate_groups.items() if len(values) > 1
    ]
    variants = [
        {"competition": key[0], "normalized_name": key[1], "spellings": sorted(values)}
        for key, values in team_spellings.items() if len(values) > 1
    ]
    unique_names_by_competition = defaultdict(set)
    for (competition, _), spellings in team_spellings.items():
        unique_names_by_competition[competition].update(spellings)
    alias_candidates = []
    for competition, names in unique_names_by_competition.items():
        ordered_names = sorted(names)
        for index, first in enumerate(ordered_names):
            first_key = _team_identity(first)
            if len(first_key) < 5:
                continue
            for second in ordered_names[index + 1:]:
                second_key = _team_identity(second)
                if len(second_key) < 5 or first_key == second_key:
                    continue
                similarity = SequenceMatcher(None, first_key, second_key).ratio()
                if similarity >= 0.88:
                    alias_candidates.append({
                        "competition": competition,
                        "candidate_a": first,
                        "candidate_b": second,
                        "similarity": round(similarity, 3),
                        "note": "Candidati da verificare manualmente; non vengono uniti automaticamente.",
                    })
    alias_candidates.sort(key=lambda item: (-item["similarity"], item["competition"], item["candidate_a"]))
    season_window_outliers = []
    for row in rows:
        match = re.fullmatch(r"(20\d{2})-(?:(20\d{2})|(\d{2}))", str(row.season or ""))
        if not match:
            continue
        start_year = int(match.group(1))
        end_year = int(match.group(2)) if match.group(2) else (start_year // 100) * 100 + int(match.group(3))
        if end_year != start_year + 1:
            continue
        if row.match_date.date() < datetime(start_year, 7, 1).date() or row.match_date.date() > datetime(end_year, 6, 30).date():
            season_window_outliers.append({
                "id": row.id, "competition": row.competition, "season": row.season,
                "date": row.match_date.date().isoformat(),
                "note": "Fuori dalla finestra convenzionale luglio-giugno; verificare etichetta e formato del dataset.",
            })
    conflicting_scorelines = [
        {
            "competition": key[0], "season": key[1], "date": key[2].isoformat(),
            "home_team": values[0].home_team, "away_team": values[0].away_team,
            "scorelines": sorted({f"{item.home_goals}-{item.away_goals}" for item in values}),
            "record_ids": [item.id for item in values],
        }
        for key, values in duplicate_groups.items()
        if len({(item.home_goals, item.away_goals) for item in values}) > 1
    ]
    orientation_groups = defaultdict(set)
    outcome_counts = Counter()
    total_goals = 0
    for row in rows:
        home_key, away_key = _team_identity(row.home_team), _team_identity(row.away_team)
        orientation_groups[(row.competition, row.season, row.match_date.date(), tuple(sorted((home_key, away_key))))].add((home_key, away_key))
        if row.home_goals > row.away_goals:
            outcome_counts["home_win"] += 1
        elif row.home_goals == row.away_goals:
            outcome_counts["draw"] += 1
        else:
            outcome_counts["away_win"] += 1
        if row.home_goals is not None and row.away_goals is not None:
            total_goals += max(0, row.home_goals) + max(0, row.away_goals)
    reversed_fixtures = [
        {"competition": key[0], "season": key[1], "date": key[2].isoformat(), "teams": list(key[3])}
        for key, orientations in orientation_groups.items() if len(orientations) > 1
    ]
    gaps = []
    for (competition, season), dates in season_dates.items():
        ordered = sorted(set(dates))
        for previous, current in zip(ordered, ordered[1:]):
            days = (current - previous).days
            if days > 21:
                gaps.append({
                    "competition": competition, "season": season,
                    "from": previous.isoformat(), "to": current.isoformat(),
                    "days_without_observed_result": days,
                    "note": "Gap osservato: non dimostra partite mancanti; può riflettere calendario o copertura della fonte.",
                })

    def examples(values):
        return {"count": len(values), "examples": values[:25], "truncated": len(values) > 25}

    return {
        "generated_at": datetime.utcnow().isoformat() + "Z",
        "records_audited": len(rows),
        "leagues_audited": sorted({row.competition for row in rows}),
        "checks": {
            "duplicate_fixture_identity": examples(duplicates),
            "conflicting_scorelines_for_same_fixture": examples(conflicting_scorelines),
            "possible_home_away_reversals": examples(reversed_fixtures),
            "same_or_unresolvable_home_away_team": examples(same_team),
            "extreme_score_over_10_goals": examples(extreme_scores),
            "invalid_goal_values": examples(invalid_scores),
            "team_name_variants_after_basic_normalization": examples(variants),
            "possible_team_aliases": examples(alias_candidates[:50]),
            "season_label_date_outliers": examples(season_window_outliers),
            "observed_date_gaps_over_21_days": examples(gaps),
            "outcome_distribution": {
                "home_wins": outcome_counts["home_win"],
                "draws": outcome_counts["draw"],
                "away_wins": outcome_counts["away_win"],
                "average_total_goals": round(total_goals / len(rows), 3) if rows else None,
            },
            "source_distribution": [
                {"competition": competition, "source": source, "records": count}
                for (competition, source), count in sorted(source_counts.items())
            ],
        },
        "policy": "Audit descrittivo e read-only. Nessun record viene corretto, eliminato, unito o dichiarato incompleto automaticamente. Le varianti dei nomi richiedono una mappatura verificata.",
    }
