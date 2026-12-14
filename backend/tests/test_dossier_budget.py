from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dossier import _get_cached_dossier, _reserve_budget, _store_dossier_cache
from app.database.models import Base, DossierCache, Match, ProviderDailyUsage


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


def test_daily_dossier_budget_persists_and_caps_seven_complete_dossiers(db_session):
    today = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)

    for _ in range(7):
        _reserve_budget(db_session, today)

    usage = db_session.query(ProviderDailyUsage).filter_by(
        provider="api_football", usage_date="2026-12-13"
    ).one()
    assert usage.calls == 63

    with pytest.raises(HTTPException) as exc:
        _reserve_budget(db_session, today)

    assert exc.value.status_code == 429
    db_session.refresh(usage)
    assert usage.calls == 63


def test_daily_dossier_budget_resets_by_utc_calendar_day(db_session):
    day_one = datetime(2026, 12, 13, 23, 59, tzinfo=timezone.utc)
    day_two = datetime(2026, 12, 14, 0, 1, tzinfo=timezone.utc)

    _reserve_budget(db_session, day_one)
    _reserve_budget(db_session, day_two)

    rows = db_session.query(ProviderDailyUsage).order_by(ProviderDailyUsage.usage_date).all()
    assert [(row.usage_date, row.calls) for row in rows] == [
        ("2026-12-13", 9),
        ("2026-12-14", 9),
    ]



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
