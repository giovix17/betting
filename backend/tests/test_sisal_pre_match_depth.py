from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.odds import get_sisal_pre_match_depth
from app.database.models import Base, OddsSnapshot


def _snapshot(event_id, league, fetched_at, kickoff, *, playable=True):
    return OddsSnapshot(
        event_id=event_id,
        event=f"{event_id} home vs away",
        league=league,
        commence_time=kickoff,
        market="1x2",
        selection="HOME",
        bookmaker="sisal", bookmaker_country="IT",
        playable_it=playable,
        odds=2.0,
        source="odss-api.com",
        fetched_at=fetched_at,
    )


def test_pre_match_depth_counts_cumulative_windows_and_excludes_invalid_rows():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime(2026, 12, 1, 20, 0)
    with Session(engine) as db:
        db.add_all([
            _snapshot("serie-a-1", "Serie A", kickoff - timedelta(minutes=10), kickoff),
            _snapshot("serie-a-1", "Serie A", kickoff - timedelta(hours=5), kickoff),
            _snapshot("serie-a-1", "Serie A", kickoff + timedelta(minutes=5), kickoff),
            _snapshot("serie-a-2", "Serie A", kickoff - timedelta(hours=30), kickoff),
            _snapshot("premier-1", "Premier League", kickoff - timedelta(minutes=30), kickoff),
            _snapshot("not-playable", "Serie A", kickoff - timedelta(minutes=5), kickoff, playable=False),
            _snapshot("not-top-five", "MLS", kickoff - timedelta(minutes=5), kickoff),
        ])
        db.commit()

        result = get_sisal_pre_match_depth(db)

        assert result["events_with_kickoff"] == 3
        assert result["events_without_pre_match_observation_within_24h"] == 1
        assert result["post_kickoff_snapshots"] == 1
        assert result["windows"]["24h"]["events_with_observation"] == 2
        assert result["windows"]["6h"]["events_with_observation"] == 2
        assert result["windows"]["1h"]["events_with_observation"] == 2
        assert result["windows"]["15m"]["events_with_observation"] == 1
        assert result["clv_available"] is False
        serie_a = next(item for item in result["leagues"] if item["league"] == "Serie A")
        assert serie_a["windows"]["24h"]["events_with_observation"] == 1
    engine.dispose()
