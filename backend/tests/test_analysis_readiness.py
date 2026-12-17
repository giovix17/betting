from datetime import datetime, timezone
from types import SimpleNamespace

from app.api.analysis import _canonical_competition, _complete_sisal_market_count


def _quote(event_id, selection, updated_at, *, scope="match", period="full_time"):
    return SimpleNamespace(
        event_id=event_id,
        market="1x2",
        line=None,
        bookmaker="sisal",
        odds=2.0,
        suspension_known=True,
        bookmaker_country="IT",
        playable_it=True,
        is_stale=False,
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
        economic = next(item for item in result["checks"] if item["id"] == "economic_backtest")
        assert economic["status"] == "fail"
        assert result["safety"]["economic_edge_confirmed"] is False
    finally:
        engine.dispose()


def test_quote_fixture_matching_requires_ordered_teams_competition_and_kickoff():
    from datetime import datetime
    from types import SimpleNamespace
    from app.api.analysis import _quote_matches_fixture

    quote = SimpleNamespace(
        home_team="AS Roma", away_team="Lazio", league="Serie A",
        commence_time="2026-12-20T19:45:00Z",
    )
    fixture = SimpleNamespace(
        home_team="Roma", away_team="Lazio", competition="SA",
        kickoff=datetime(2026, 12, 20, 19, 50),
        date=None,
    )

    assert _quote_matches_fixture(quote, [fixture]) is True
    assert _quote_matches_fixture(quote, [fixture, fixture]) is False

    wrong_order = SimpleNamespace(**{**fixture.__dict__, "home_team": "Lazio", "away_team": "Roma"})
    wrong_league = SimpleNamespace(**{**fixture.__dict__, "competition": "PL"})
    wrong_time = SimpleNamespace(**{**fixture.__dict__, "kickoff": datetime(2026, 12, 20, 20, 5)})
    finished = SimpleNamespace(**{**fixture.__dict__, "kickoff": datetime(2026, 12, 1, 19, 45)})
    assert _quote_matches_fixture(quote, [wrong_order]) is False
    assert _quote_matches_fixture(quote, [wrong_league]) is False
    assert _quote_matches_fixture(quote, [wrong_time]) is False
    assert _quote_matches_fixture(quote, [finished]) is False



def test_complete_market_rejects_unknown_suspension_status():
    rows = [
        SimpleNamespace(
            event_id="unknown", market="1x2", line=None, bookmaker="sisal",
            odds=2.0, suspension_known=False, bookmaker_country="IT",
            playable_it=True, is_stale=False, derived_from=None,
            scope="match", period="full_time", selection=selection,
            last_update="2026-12-14T12:00:00Z",
        )
        for selection in ("HOME", "DRAW", "AWAY")
    ]
    assert _complete_sisal_market_count(rows) == 0



def test_value_scanner_does_not_pool_historical_matches_across_competitions():
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.analysis import value_scanner
    from app.database.models import Base, HistoricalBacktestRun, HistoricalMatch

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for index in range(500):
            db.add(HistoricalMatch(
                fingerprint=f"{index:064x}", competition="PL", season="2025-2026",
                match_date=datetime(2025, 8, 1), home_team=f"Home {index}",
                away_team=f"Away {index}", home_goals=1, away_goals=0,
                source="verified-test-source",
            ))
        db.add(HistoricalBacktestRun(
            competition="SA", season="2025-2026", training_matches=400,
            test_matches_available=100, test_matches_evaluated=100,
            cutoff_date=datetime(2025, 8, 1), metrics_json="{}",
            status="expanding_window_walk_forward_research",
        ))
        db.commit()
        result = value_scanner(db)
    historical = next(item for item in result["checks"] if item["id"] == "historical_data")
    assert historical["observed"] == 0
    assert historical["status"] == "fail"
    assert result["data"]["historical_matches_all_competitions"] == 500
    engine.dispose()

def test_quote_fixture_matching_uses_persisted_event_label_when_team_columns_are_absent():
    from datetime import datetime
    from types import SimpleNamespace
    from app.api.analysis import _quote_matches_fixture

    quote = SimpleNamespace(
        event="Roma vs Lazio", league="Serie A",
        commence_time="2026-12-20T19:45:00Z",
    )
    fixture = SimpleNamespace(
        home_team="Roma", away_team="Lazio", competition="SA",
        kickoff=datetime(2026, 12, 20, 19, 50), date=None,
    )
    assert _quote_matches_fixture(quote, [fixture], now=datetime(2026, 12, 17, 12, 0)) is True
