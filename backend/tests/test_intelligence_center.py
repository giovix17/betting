from datetime import datetime, timedelta
import json

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.models import (
    Base, Match, HistoricalMatch, HistoricalBacktestRun, HistoricalModelRun, OddsSnapshot,
)
from app.api.intelligence_center import (
    FixtureMatchRequest, PredictionArchiveCreate, PredictionOutcomeCreate,
    match_fixture, archive_prediction, list_prediction_archive,
    record_prediction_outcome, data_quality_overview,
    validation_comparisons, performance_overview,
)


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_fixture_matching_requires_exact_order_and_unique_high_confidence_candidate():
    engine = _db()
    with Session(engine) as db:
        kickoff = datetime(2026, 12, 20, 19, 45)
        db.add(Match(
            id=101, competition="SA", season="2026-2027", date=kickoff,
            kickoff=kickoff, home_team="Inter", away_team="Milan",
            source="football-data.org", source_updated_at=kickoff-timedelta(minutes=2),
        ))
        db.commit()
        payload = FixtureMatchRequest(
            competition="SA", home_team="Inter", away_team="Milan",
            kickoff=kickoff, window_minutes=60,
        )
        result = match_fixture(payload, db)
        assert result["status"] == "MATCHED_HIGH_CONFIDENCE"
        assert result["selected_match_id"] == 101
        assert result["candidates"][0]["score"] == 100

        reversed_result = match_fixture(FixtureMatchRequest(
            competition="SA", home_team="Milan", away_team="Inter",
            kickoff=kickoff, window_minutes=60,
        ), db)
        assert reversed_result["status"] == "UNMATCHED"
        assert reversed_result["selected_match_id"] is None
    engine.dispose()


def test_fixture_matching_does_not_select_when_multiple_candidates_even_with_limit_one():
    engine = _db()
    with Session(engine) as db:
        kickoff = datetime(2026, 12, 20, 19, 45)
        for match_id in (201, 202):
            db.add(Match(
                id=match_id, competition="PL", season="2026-2027",
                date=kickoff, kickoff=kickoff, home_team="Arsenal",
                away_team="Chelsea", source="feed",
            ))
        db.commit()
        result = match_fixture(FixtureMatchRequest(
            competition="PL", home_team="Arsenal", away_team="Chelsea",
            kickoff=kickoff, window_minutes=10, limit=1,
        ), db)
        assert result["candidate_count"] == 2
        assert result["status"] == "REVIEW_REQUIRED"
        assert result["selected_match_id"] is None
    engine.dispose()


def test_prediction_archive_is_idempotent_immutable_and_requires_valid_probabilities():
    engine = _db()
    with Session(engine) as db:
        payload = PredictionArchiveCreate(
            event_id="evt-1", competition="SA", home_team="Inter",
            away_team="Milan", kickoff=datetime(2026, 12, 20, 19, 45),
            market="1X2", probabilities={"HOME": 0.55, "DRAW": 0.25, "AWAY": 0.20},
            model_name="Dixon-Coles", model_version="v2.1",
            data_provenance=["historical_model_run:42", "fixture_feed:football-data.org"],
            input_hash="a" * 64,
        )
        created = archive_prediction(payload, db)
        duplicate = archive_prediction(payload, db)
        assert created["created"] is True
        assert duplicate["created"] is False
        assert duplicate["prediction"]["fingerprint"] == created["prediction"]["fingerprint"]
        assert list_prediction_archive(None, 100, db)["count"] == 1
        try:
            archive_prediction(PredictionArchiveCreate(
                event_id="evt-2", competition="SA", home_team="Roma",
                away_team="Lazio", market="1X2",
                probabilities={"HOME": 0.5, "DRAW": 0.3, "AWAY": 0.3},
                model_name="Dixon-Coles", model_version="v2.1",
                data_provenance=["test"], input_hash="b" * 64,
            ), db)
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 422
        else:
            raise AssertionError("Invalid probability distribution must be rejected.")
    engine.dispose()


def test_prediction_outcome_is_append_only_and_performance_metrics_use_sourced_results():
    engine = _db()
    with Session(engine) as db:
        archived = archive_prediction(PredictionArchiveCreate(
            event_id="evt-score", competition="SA", home_team="Roma",
            away_team="Lazio", market="1X2",
            probabilities={"HOME": 0.6, "DRAW": 0.25, "AWAY": 0.15},
            model_name="Dixon-Coles", model_version="test-1",
            data_provenance=["historical dataset test"],
            input_hash="c" * 64,
        ), db)
        prediction_id = archived["prediction"]["id"]
        record_prediction_outcome(prediction_id, PredictionOutcomeCreate(
            actual_outcome="HOME", source="official results",
            source_reference="https://example.test/match/1",
        ), db)
        try:
            record_prediction_outcome(prediction_id, PredictionOutcomeCreate(
                actual_outcome="AWAY", source="other source",
                source_reference="https://example.test/match/1",
            ), db)
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 409
        else:
            raise AssertionError("An archived outcome cannot be overwritten.")
        quality = performance_overview(db)["prediction_quality"]
        assert quality["status"] == "available"
        assert quality["settled_predictions"] == 1
        assert quality["brier_score"] == 0.245
        assert quality["log_loss"] is not None
    engine.dispose()


def test_data_quality_reports_unknown_instead_of_fabricating_zero_quality():
    engine = _db()
    with Session(engine) as db:
        result = data_quality_overview(db)
        assert result["overall_status"] == "NO_DATA"
        assert result["unknowns"]
        assert all(item["status"] == "unavailable" for item in result["dimensions"])
    engine.dispose()


def test_walk_forward_comparison_preserves_missing_metrics_as_null():
    engine = _db()
    with Session(engine) as db:
        db.add(HistoricalBacktestRun(
            competition="SA", season="2025-2026", training_matches=300,
            test_matches_available=100, test_matches_evaluated=95,
            cutoff_date=datetime(2025, 1, 1),
            metrics_json=json.dumps({"aggregate_metrics": {"log_loss": 1.02, "brier_score": 0.61}, "folds_completed": 3}),
            status="expanding_window_walk_forward_research",
        ))
        db.commit()
        result = validation_comparisons("SA", 100, db)
        assert result["count"] == 1
        assert result["items"][0]["metrics"]["log_loss"] == 1.02
        assert result["items"][0]["metrics"]["brier_skill_vs_uniform"] is None
        assert result["items"][0]["folds_completed"] == 3
    engine.dispose()



def test_archive_from_research_evaluation_captures_model_and_fixture_provenance(monkeypatch):
    engine = _db()
    with Session(engine) as db:
        kickoff = datetime(2026, 12, 21, 19, 45)
        model = HistoricalModelRun(
            competition="SA", season="all", matches_used=700,
            first_match_date=datetime(2019, 8, 1),
            last_match_date=datetime(2026, 5, 24),
            model_json='{"teams": {}}', model_status="research_only_walk_forward_evaluated",
        )
        match = Match(
            id=901, competition="Serie A", season="2026-2027",
            date=kickoff, kickoff=kickoff, home_team="Inter", away_team="Milan",
            source="football-data.org", source_updated_at=kickoff-timedelta(hours=1),
        )
        db.add_all([model, match])
        db.commit()
        db.refresh(model)

        def fake_evaluation(match_id, session):
            assert match_id == 901
            return {
                "status": "RESEARCH_ONLY", "model_run_id": model.id,
                "probabilities": {"home_win": 0.52, "draw": 0.27, "away_win": 0.21},
            }

        monkeypatch.setattr("app.api.analysis.research_evaluation", fake_evaluation)
        from app.api.intelligence_center import archive_from_research_evaluation
        result = archive_from_research_evaluation(901, db)
        assert result["created"] is True
        snapshot = result["prediction"]
        assert snapshot["model"]["run_id"] == model.id
        assert snapshot["model"]["version"] == f"historical-run:{model.id}"
        assert snapshot["probabilities"] == {"AWAY": 0.21, "DRAW": 0.27, "HOME": 0.52}
        assert any(item.startswith("fixture_source:football-data.org") for item in snapshot["data_provenance"])
        repeated = archive_from_research_evaluation(901, db)
        assert repeated["created"] is False
    engine.dispose()

def test_data_quality_is_partial_when_some_dimensions_have_no_data():
    engine = _db()
    with Session(engine) as db:
        kickoff = datetime.utcnow() + timedelta(days=1)
        db.add(Match(
            id=9901, competition="SA", season="2026-2027",
            date=kickoff, kickoff=kickoff, home_team="Roma", away_team="Lazio",
            status="scheduled", source="football-data.org",
            source_updated_at=datetime.utcnow(),
        ))
        db.commit()
        result = data_quality_overview(db)
        assert result["overall_status"] == "PARTIAL"
        assert result["known_dimensions"] < result["total_dimensions"]
        assert "historical_source" in result["unknowns"]
        odds_provenance = next(item for item in result["dimensions"] if item["id"] == "odds_provenance")
        assert odds_provenance["label"] == "Quote con fonte dichiarata e non derivata"
    engine.dispose()
