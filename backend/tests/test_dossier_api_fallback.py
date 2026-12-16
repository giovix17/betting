from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api import dossier as dossier_api
from app.database.models import Base, Match


def test_dossier_uses_partial_fallback_and_optional_enrichment_without_legacy_provider(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Match(
            id=991, competition="Serie A", season="2026-2027",
            date=datetime(2026, 12, 20), kickoff=datetime(2026, 12, 20, 19, 45),
            home_team="Inter", away_team="Juventus", status="scheduled",
        ))
        db.commit()

        monkeypatch.setattr(dossier_api.settings, "DATA_MODE", "DISABLED")
        monkeypatch.setattr(dossier_api, "_fallback_dossier", lambda match, reason: {"coverage": {"warnings": []}, "reason": reason})
        monkeypatch.setattr(
            dossier_api, "_attach_pitchapi_data",
            lambda result, match, db: (result.update({"pitchapi": {"status": "disabled_by_mode"}}) or result),
        )
        monkeypatch.setattr(dossier_api, "_store_dossier_cache", lambda *args, **kwargs: None)

        result = dossier_api.get_pre_match_dossier(991, db)

        assert result["pitchapi"]["status"] == "disabled_by_mode"
        assert "football-data.org" in result["reason"]
        assert not hasattr(dossier_api.settings, "API_FOOTBALL_KEY")

    engine.dispose()
