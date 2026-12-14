from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.historical_coverage import top_five_historical_coverage
from app.database.models import Base, HistoricalMatch


def test_top_five_coverage_reports_observed_rows_without_inventing_missing_leagues():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalMatch(
                fingerprint="a" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="Team A", away_team="Team B",
                home_goals=2, away_goals=1, source="openfootball/football.json CC0",
            ),
            HistoricalMatch(
                fingerprint="b" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 24), home_team="Team C", away_team="Team D",
                home_goals=0, away_goals=0, source="openfootball/football.json CC0",
            ),
        ])
        db.commit()

        result = top_five_historical_coverage(db)

        assert result["total_matches"] == 2
        assert result["seasons_available"] == 1
        serie_a = next(item for item in result["leagues"] if item["competition"] == "SA")
        premier_league = next(item for item in result["leagues"] if item["competition"] == "PL")
        assert serie_a["matches"] == 2
        assert serie_a["seasons"][0]["matches"] == 2
        assert serie_a["seasons"][0]["from"] == "2024-08-17"
        assert serie_a["seasons"][0]["to"] == "2024-08-24"
        assert serie_a["seasons"][0]["distinct_sources"] == 1
        assert premier_league["matches"] == 0
        assert premier_league["status"] == "no_data"
        assert premier_league["seasons"] == []
    engine.dispose()
