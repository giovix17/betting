from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.api import dossier as dossier_api
from app.collectors.api_football_provider import ApiFootballProvider
from app.database.models import Match, ProviderDailyUsage


def test_open_suspension_circuit_uses_fallback_without_reserving_api_football_budget(monkeypatch):
    engine = create_engine("sqlite://")
    Match.__table__.create(engine)
    ProviderDailyUsage.__table__.create(engine)
    factory = sessionmaker(bind=engine)
    dossier_api._CACHE.clear()

    with factory() as db:
        db.add(Match(
            id=991, competition="Serie A", season="2026-2027",
            date=datetime(2026, 12, 20), kickoff=datetime(2026, 12, 20, 19, 45),
            home_team="Inter", away_team="Juventus", status="scheduled",
        ))
        db.commit()

        monkeypatch.setattr(dossier_api.settings, "API_FOOTBALL_KEY", "configured-test-key")
        monkeypatch.setattr(
            ApiFootballProvider, "suspension_state",
            classmethod(lambda cls: (True, "Account API-Football sospeso")),
        )
        monkeypatch.setattr(
            dossier_api, "_fallback_dossier",
            lambda match, reason: {"fallback": {"active": True}, "reason": reason},
        )
        monkeypatch.setattr(
            dossier_api, "_reserve_budget",
            lambda db: pytest.fail("A suspended provider must not consume the daily API-Football budget"),
        )

        result = dossier_api.get_pre_match_dossier(991, db)

        assert result["fallback"]["active"] is True
        assert "sospeso" in result["reason"].lower()
        usage = db.query(ProviderDailyUsage).filter_by(provider="api_football").first()
        assert usage is None

    dossier_api._CACHE.clear()
    engine.dispose()
