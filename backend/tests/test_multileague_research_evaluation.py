from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.models import Base, Match, HistoricalModelRun
from app.api.analysis import research_evaluation
from app.api.intelligence_center import available_research_fixtures


def _db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def _model(competition, teams=None):
    return HistoricalModelRun(
        competition=competition,
        season="all",
        matches_used=650,
        first_match_date=datetime(2018, 8, 1),
        last_match_date=datetime(2026, 5, 24),
        model_json='{"teams": {"Team A": {}, "Team B": {}}}' if teams is None else teams,
        model_status="research_only_walk_forward_evaluated",
    )


def test_research_evaluator_supports_each_top_five_competition_without_cross_league_fallback(monkeypatch):
    engine = _db()
    probabilities = {
        "home_win": 0.51, "draw": 0.27, "away_win": 0.22, "btts": 0.49,
    }
    monkeypatch.setattr("app.api.analysis.predict_match_probabilities", lambda fitted, home, away: probabilities)
    competitions = ("SA", "PL", "BL1", "PD", "FL1")
    with Session(engine) as db:
        for index, competition in enumerate(competitions, start=1):
            db.add(_model(competition))
            db.add(Match(
                id=1000 + index,
                competition=competition,
                season="2026-2027",
                date=datetime(2026, 12, 20, 19, 45),
                home_team="Team A",
                away_team="Team B",
            ))
        db.commit()

        for index, competition in enumerate(competitions, start=1):
            result = research_evaluation(1000 + index, db)
            assert result["status"] == "RESEARCH_ONLY"
            assert result["model_run_id"] is not None
            assert result["match"]["competition"] == competition
            assert result["probabilities"]["home_win"] == 0.51

    engine.dispose()


def test_research_evaluator_never_borrows_a_model_from_another_competition(monkeypatch):
    engine = _db()
    monkeypatch.setattr(
        "app.api.analysis.predict_match_probabilities",
        lambda fitted, home, away: {"home_win": 0.5, "draw": 0.25, "away_win": 0.25, "btts": 0.5},
    )
    with Session(engine) as db:
        db.add(_model("SA"))
        db.add(Match(
            id=2001, competition="PL", season="2026-2027",
            date=datetime(2026, 12, 20), home_team="Team A", away_team="Team B",
        ))
        db.commit()
        result = research_evaluation(2001, db)
        assert result["status"] == "MODEL_NOT_TRAINED"
        assert result["probabilities"] is None
    engine.dispose()


def test_available_fixture_picker_exposes_real_fixture_and_model_readiness():
    engine = _db()
    with Session(engine) as db:
        kickoff = datetime.utcnow() + timedelta(days=2)
        db.add(_model("PL"))
        db.add(Match(
            id=3001, competition="PL", season="2026-2027",
            date=kickoff, kickoff=kickoff, home_team="Team A", away_team="Team B",
            source="football-data.org",
        ))
        db.commit()
        result = available_research_fixtures(None, 21, 150, db)
        assert result["count"] == 1
        assert result["items"][0]["match_id"] == 3001
        assert result["items"][0]["evaluation_status"] == "READY_FOR_RESEARCH"
    engine.dispose()
