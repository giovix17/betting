from datetime import datetime, timezone
from types import SimpleNamespace

from app.api.analysis import _canonical_competition, _complete_sisal_market_count


def _quote(event_id, selection, updated_at, *, scope="match", period="full_time"):
    return SimpleNamespace(
        event_id=event_id,
        market="1x2",
        line=None,
        bookmaker="sisal",
        scope=scope,
        period=period,
        selection=selection,
        last_update=updated_at,
    )


def test_complete_market_requires_same_full_time_scope_and_coherent_provider_updates():
    rows = [
        _quote("coherent", "HOME", "2026-12-14T12:00:00Z"),
        _quote("coherent", "DRAW", "2026-12-14T12:02:00Z"),
        _quote("coherent", "AWAY", "2026-12-14T12:04:00Z"),
        _quote("wide-window", "HOME", "2026-12-14T12:00:00Z"),
        _quote("wide-window", "DRAW", "2026-12-14T12:07:00Z"),
        _quote("wide-window", "AWAY", "2026-12-14T12:01:00Z"),
        _quote("first-half", "HOME", "2026-12-14T12:00:00Z", period="first_half"),
        _quote("first-half", "DRAW", "2026-12-14T12:01:00Z", period="first_half"),
        _quote("first-half", "AWAY", "2026-12-14T12:02:00Z", period="first_half"),
    ]

    assert _complete_sisal_market_count(rows) == 1


def test_competition_aliases_are_canonicalized_for_scanner_matching():
    assert _canonical_competition("Serie A") == "SA"
    assert _canonical_competition("Premier League") == "PL"
    assert _canonical_competition("Bundesliga") == "BL1"
    assert _canonical_competition("La Liga") == "PD"
    assert _canonical_competition("Ligue 1") == "FL1"
    assert _canonical_competition("UEFA Champions League") is None


def test_value_scanner_fails_closed_when_no_model_or_backtest_exists():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.analysis import value_scanner
    from app.database.models import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            result = value_scanner(db)
        assert result["status"] == "DATA_PIPELINE_NOT_READY"
        assert result["items"] == []
        assert result["checks"]
        assert result["safety"]["signals_emitted"] is False
    finally:
        engine.dispose()
