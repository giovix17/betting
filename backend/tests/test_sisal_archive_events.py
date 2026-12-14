from datetime import datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.odds import get_archived_sisal_events
from app.database.models import Base, OddsSnapshot


def _snapshot(event_id, league, selection, kickoff, *, bookmaker="sisal", bookmaker_country="IT", playable=True, stale=False):
    return OddsSnapshot(
        event_id=event_id,
        event=f"{event_id} home vs away",
        league=league,
        commence_time=kickoff,
        market="1x2",
        selection=selection,
        bookmaker=bookmaker,
        bookmaker_country=bookmaker_country,
        playable_it=playable,
        is_stale=stale,
        odds=2.0,
        source="odds-aggregator",
        fetched_at=datetime.utcnow(),
    )


def test_archive_event_selector_uses_only_upcoming_playable_top_five_sisal_rows():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime.utcnow() + timedelta(days=2)
    with Session(engine) as db:
        db.add_all([
            _snapshot("serie-a-1", "Serie A", "HOME", kickoff),
            _snapshot("serie-a-1", "Serie A", "DRAW", kickoff),
            _snapshot("serie-a-1", "Serie A", "AWAY", kickoff),
            _snapshot("not-playable", "Serie A", "HOME", kickoff, playable=False),
            _snapshot("stale", "Serie A", "HOME", kickoff, stale=True),
            _snapshot("other-book", "Serie A", "HOME", kickoff, bookmaker="bet365"),
            _snapshot("other-league", "MLS", "HOME", kickoff),
            _snapshot("finished", "Serie A", "HOME", datetime.utcnow() - timedelta(days=1)),
        ])
        db.commit()

        result = get_archived_sisal_events(league=None, limit=100, db=db)
        assert result["provider_calls"] == 0
        assert result["events_available"] == 1
        assert result["count"] == 1
        assert result["items"][0]["event_id"] == "serie-a-1"
        assert len(result["items"][0]["selections"]) == 3
    engine.dispose()
