from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.odds import get_sisal_archive_coverage
from app.database.models import Base, OddsSnapshot


def _snapshot(event_id, league, selection, minute):
    return OddsSnapshot(
        event_id=event_id,
        event=f"{event_id} home vs away",
        league=league,
        market="1x2",
        selection=selection,
        bookmaker="sisal", bookmaker_country="IT",
        playable_it=True,
        odds=2.0 + minute / 100,
        source="odss-api.com",
        fetched_at=datetime(2026, 12, 1, 12, 0) + timedelta(minutes=minute),
    )


def test_sisal_archive_coverage_distinguishes_repeated_and_single_observations():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            _snapshot("evt-1", "Serie A", "HOME", 0),
            _snapshot("evt-1", "Serie A", "HOME", 10),
            _snapshot("evt-1", "Serie A", "DRAW", 10),
            _snapshot("evt-2", "Premier League", "HOME", 5),
            _snapshot("evt-3", "MLS", "HOME", 5),
        ])
        db.commit()

        result = get_sisal_archive_coverage(db)
        assert result["quotes_observed"] == 4
        assert result["events_observed"] == 2
        serie_a = next(item for item in result["leagues"] if item["league"] == "Serie A")
        premier = next(item for item in result["leagues"] if item["league"] == "Premier League")
        assert serie_a["quotes_observed"] == 3
        assert serie_a["events_observed"] == 1
        assert serie_a["series_with_multiple_observations"] == 1
        assert serie_a["status"] == "history_available"
        assert premier["status"] == "single_observation_only"
    engine.dispose()
