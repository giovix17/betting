from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.historical import prepare_top_five_research_models
from app.database.models import Base, HistoricalMatch, HistoricalModelRun


def test_top_five_preparation_blocks_each_league_below_minimum():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(HistoricalMatch(
            fingerprint="a" * 64,
            competition="SA",
            season="2024-2025",
            match_date=datetime(2024, 8, 17),
            home_team="Inter",
            away_team="Milan",
            home_goals=2,
            away_goals=1,
            source="test fixture",
        ))
        db.commit()

        result = prepare_top_five_research_models(min_matches=250, db=db)

        assert result["competitions_ready"] == 0
        assert result["competitions_blocked"] == 5
        serie_a = next(item for item in result["results"] if item["competition"] == "SA")
        premier_league = next(item for item in result["results"] if item["competition"] == "PL")
        assert serie_a["status"] == "INSUFFICIENT_DATA"
        assert serie_a["matches_available"] == 1
        assert premier_league["status"] == "INSUFFICIENT_DATA"
        assert premier_league["matches_available"] == 0
        assert not db.query(HistoricalModelRun).count()
    engine.dispose()
