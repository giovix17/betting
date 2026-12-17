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


def test_archive_board_reads_latest_sisal_snapshots_without_provider_calls():
    from app.api.odds import get_sisal_odds_archive_board

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime.utcnow() + timedelta(days=2)
    now = datetime.utcnow()
    with Session(engine) as db:
        fresh = _snapshot("serie-a-board", "Serie A", "HOME", kickoff)
        fresh.last_update = now.isoformat() + "Z"
        fresh.age_seconds = 12
        db.add_all([
            fresh,
            _snapshot("serie-a-board", "Serie A", "DRAW", kickoff),
            _snapshot("other-country", "Serie A", "HOME", kickoff, bookmaker_country="GB"),
            _snapshot("not-playable", "Serie A", "HOME", kickoff, playable=False),
            _snapshot("other-book", "Serie A", "HOME", kickoff, bookmaker="bet365"),
            _snapshot("other-league", "MLS", "HOME", kickoff),
        ])
        db.commit()

        result = get_sisal_odds_archive_board(league=None, markets="1x2", limit=100, db=db)

        assert result["provider_calls"] == 0
        assert result["archive_read"] is True
        assert result["count"] == 2
        assert {item["event_id"] for item in result["items"]} == {"serie-a-board"}
        home = next(item for item in result["items"] if item["selection"] == "HOME")
        assert home["age_seconds"] >= 0
        assert home["is_stale"] is False
        assert home["playable_it"] is True
        assert home["home_team"] == "serie-a-board home"
        assert home["away_team"] == "away"
        assert result["feed_complete_for_italy"] is None
        assert result["feed_completeness"] == "unknown"
    engine.dispose()


def test_stored_calendar_reads_local_fixtures_without_provider_calls():
    from zoneinfo import ZoneInfo
    from app.api.matches import get_stored_calendar
    from app.database.models import Match

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    local_date = datetime.now(ZoneInfo("Europe/Rome")).date()
    kickoff = datetime.combine(local_date, datetime.min.time(), tzinfo=ZoneInfo("Europe/Rome")).astimezone(ZoneInfo("UTC")).replace(tzinfo=None) + timedelta(hours=18)
    with Session(engine) as db:
        db.add(Match(
            id=991234,
            competition="Serie A",
            season="2026",
            date=kickoff.replace(hour=0, minute=0, second=0, microsecond=0),
            kickoff=kickoff,
            home_team="Roma",
            away_team="Lazio",
            status="scheduled",
            source="football-data.org",
            source_updated_at=datetime.utcnow(),
        ))
        db.add(Match(
            id=991235,
            competition="Serie A",
            season="2026",
            date=kickoff.replace(hour=0, minute=0, second=0, microsecond=0),
            kickoff=kickoff + timedelta(hours=2),
            home_team="Milan",
            away_team="Inter",
            status="scheduled",
            source="football-data.org",
            source_updated_at=datetime.utcnow() - timedelta(hours=30),
        ))
        db.commit()

        result = get_stored_calendar(days=7, db=db)

        assert result["provider_calls"] == 0
        assert result["data_mode"] == "LOCAL_ARCHIVE"
        assert result["count"] == 2
        by_id = {item["id"]: item for item in result["items"]}
        assert by_id[991234]["home_team"] == "Roma"
        assert by_id[991234]["is_stale"] is False
        assert by_id[991235]["is_stale"] is True
        assert result["is_stale"] is False
    engine.dispose()
