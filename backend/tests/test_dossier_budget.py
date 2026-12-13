from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api.dossier import _reserve_budget
from app.database.models import Base, ProviderDailyUsage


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
