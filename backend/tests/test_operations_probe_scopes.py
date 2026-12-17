import pytest
from fastapi import HTTPException

from app.api import operations


def setup_function():
    operations._LAST_PROBE_AT = 0.0
    operations._LAST_PROBE_AT_BY_PROVIDER.clear()


def test_fixture_and_odds_probes_have_independent_cooldowns():
    assert operations._claim_probe_slot(now=1000, provider="fixtures_and_results") == 0
    assert operations._claim_probe_slot(now=1000, provider="sisal_odds") == 0

    assert operations._claim_probe_slot(now=1001, provider="fixtures_and_results") > 0
    assert operations._claim_probe_slot(now=1001, provider="sisal_odds") > 0


def test_fixture_probe_cooldown_does_not_block_odds_probe():
    assert operations._claim_probe_slot(now=2000, provider="fixtures_and_results") == 0
    assert operations._claim_probe_slot(now=2001, provider="sisal_odds") == 0


def test_probe_rejects_unknown_scope_before_database_access():
    with pytest.raises(HTTPException) as exc:
        operations.probe_live_data(scope="unknown", db=None)

    assert exc.value.status_code == 422

def test_unchanged_quotes_are_snapshotted_for_events_with_open_bets():
    from datetime import datetime, timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.operations import _save_odds_observations
    from app.database.models import Base, BetPlacement, OddsSnapshot

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime.utcnow()
    kickoff = now + timedelta(hours=3)
    with Session(engine) as db:
        db.add(OddsSnapshot(
            event_id="event-1", event="Roma vs Lazio", league="Serie A",
            commence_time=kickoff, market="1x2", line=None, scope="match",
            period="full_time", selection="HOME", bookmaker="sisal",
            bookmaker_family="sisal", bookmaker_country="IT", is_exchange=False,
            derived_from=None, suspension_known=True, playable_it=True,
            odds=2.1, last_update=now.isoformat() + "Z", age_seconds=10,
            is_stale=False, source="odss-api.com", fetched_at=now - timedelta(minutes=5),
        ))
        db.add(BetPlacement(
            event_id="event-1", event="Roma vs Lazio", league="Serie A",
            market="1x2", selection="HOME", bookmaker="sisal", odds=2.1,
            stake=10, placed_at=now - timedelta(minutes=2), kickoff=kickoff,
            status="open",
        ))
        db.commit()
        items = [{
            "event_id": "event-1", "event": "Roma vs Lazio",
            "home_team": "Roma", "away_team": "Lazio", "league": "Serie A",
            "commence_time": kickoff.isoformat() + "Z", "market": "1x2",
            "selection": "HOME", "bookmaker": "sisal", "bookmaker_family": "sisal",
            "bookmaker_country": "IT", "is_exchange": False, "derived_from": None,
            "suspension_known": True, "playable_it": True, "odds": 2.1,
            "last_update": now.isoformat() + "Z", "age_seconds": 10, "is_stale": False,
            "source": "odss-api.com", "scope": "match", "period": "full_time",
        }]
        saved, skipped = _save_odds_observations(db, items, now)
        db.commit()
        assert saved == 1
        assert skipped == 0
        assert db.query(OddsSnapshot).filter(OddsSnapshot.event_id == "event-1").count() == 2
    engine.dispose()
