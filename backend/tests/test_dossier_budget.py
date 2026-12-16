from datetime import datetime, timedelta

import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dossier import _get_cached_dossier, _store_dossier_cache
from app.database.models import Base, DossierCache, Match


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_dossier_cache_is_persistent_and_shared_in_database(db_session):
    now = datetime(2026, 12, 14, 12, 0)
    match = Match(
        id=9001, competition="PL", season="2026", kickoff=datetime(2026, 12, 15, 20, 0),
        home_team="Arsenal", away_team="Chelsea", status="scheduled",
    )
    db_session.add(match)
    db_session.commit()
    payload = {
        "match": {"id": 9001, "home_team": "Arsenal", "away_team": "Chelsea"},
        "coverage": {"warnings": ["lineups not available"]},
        "statistics": {"home": {"goals_for_avg": 1.8}},
    }

    _store_dossier_cache(db_session, match, payload, now)
    db_session.expire_all()

    restored = _get_cached_dossier(db_session, match, now + timedelta(minutes=5))
    assert restored == payload
    assert db_session.query(DossierCache).filter_by(match_id=9001).count() == 1


def test_dossier_cache_expires_and_invalidates_changed_fixture(db_session):
    now = datetime(2026, 12, 14, 12, 0)
    match = Match(
        id=9002, competition="SA", season="2026", kickoff=datetime(2026, 12, 15, 20, 0),
        home_team="Roma", away_team="Milan", status="scheduled",
    )
    db_session.add(match)
    db_session.commit()
    _store_dossier_cache(db_session, match, {"source": "test"}, now)

    assert _get_cached_dossier(db_session, match, now + timedelta(hours=5)) == {"source": "test"}
    assert _get_cached_dossier(db_session, match, now + timedelta(hours=7)) is None

    match.kickoff = datetime(2026, 12, 15, 20, 30)
    db_session.commit()
    assert _get_cached_dossier(db_session, match, now + timedelta(hours=1)) is None


def test_dossier_cache_replaces_old_signature_without_duplicate_rows(db_session):
    now = datetime(2026, 12, 14, 12, 0)
    match = Match(
        id=9003, competition="BL1", season="2026", kickoff=datetime(2026, 12, 15, 20, 0),
        home_team="Bayern", away_team="Dortmund", status="scheduled",
    )
    db_session.add(match)
    db_session.commit()
    _store_dossier_cache(db_session, match, {"version": 1}, now)
    match.home_team = "Bayern Munich"
    db_session.commit()
    _store_dossier_cache(db_session, match, {"version": 2}, now + timedelta(minutes=1))

    assert db_session.query(DossierCache).filter_by(match_id=9003).count() == 1
    assert _get_cached_dossier(db_session, match, now + timedelta(minutes=2)) == {"version": 2}
