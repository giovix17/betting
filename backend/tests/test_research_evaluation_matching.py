from app.api.analysis import _canonical_team, _event_matches, _market_consensus_from_bookmaker_quotes, _market_price_assessment, _resolve_model_team, _team_key


def test_team_key_removes_club_prefixes_and_accents():
    assert _team_key("AC Milan") == "milan"
    assert _team_key("Hellas Verona") == "hellasverona"
    assert _team_key("Internazionale") == "internazionale"


def test_known_serie_a_aliases_resolve_to_same_club():
    assert _canonical_team("Inter") == _canonical_team("FC Internazionale Milano")
    assert _canonical_team("AC Milan") == _canonical_team("Milan")
    assert _canonical_team("Hellas Verona") == _canonical_team("Verona")


def test_event_matching_requires_exact_home_away_order():
    assert _event_matches("Inter", "Milan", "FC Internazionale Milano vs AC Milan")
    assert _event_matches("Roma", "Lazio", "Roma - Lazio")
    assert not _event_matches("Inter", "Milan", "AC Milan vs FC Internazionale Milano")
    assert not _event_matches("Inter", "Milan", "Inter vs Juventus")
    assert not _event_matches("Inter", "Milan", "Serie A: Inter vs Milan")


def test_event_matching_fails_closed_for_unknown_format():
    assert not _event_matches("Roma", "Milan", "Roma Milan")


def test_model_team_resolution_accepts_unique_known_aliases_only():
    teams = {"Internazionale": {}, "Milan": {}, "Roma": {}}
    assert _resolve_model_team("Inter", teams) == "Internazionale"
    assert _resolve_model_team("AC Milan", teams) == "Milan"
    assert _resolve_model_team("Juventus", teams) is None


def test_model_team_resolution_prefers_exact_dataset_name():
    teams = {"Inter": {}, "Internazionale": {}}
    assert _resolve_model_team("Inter", teams) == "Inter"


def test_market_consensus_uses_only_complete_same_bookmaker_triples():
    from datetime import datetime, timedelta
    from types import SimpleNamespace

    now = datetime(2026, 12, 13, 12, 0)
    quotes = {
        "complete": {
            "HOME": SimpleNamespace(odds=2.0, fetched_at=now),
            "DRAW": SimpleNamespace(odds=4.0, fetched_at=now + timedelta(seconds=30)),
            "AWAY": SimpleNamespace(odds=4.0, fetched_at=now + timedelta(seconds=60)),
        },
        "partial": {
            "HOME": SimpleNamespace(odds=2.0, fetched_at=now),
            "DRAW": SimpleNamespace(odds=3.0, fetched_at=now),
        },
        "incoherent": {
            "HOME": SimpleNamespace(odds=2.0, fetched_at=now),
            "DRAW": SimpleNamespace(odds=3.0, fetched_at=now + timedelta(minutes=8)),
            "AWAY": SimpleNamespace(odds=4.0, fetched_at=now + timedelta(minutes=9)),
        },
    }

    consensus, complete = _market_consensus_from_bookmaker_quotes(quotes)

    assert complete == 1
    assert consensus["HOME"] == 0.5
    assert consensus["DRAW"] == 0.25
    assert consensus["AWAY"] == 0.25


def test_market_consensus_returns_none_without_complete_bookmaker_triples():
    consensus, complete = _market_consensus_from_bookmaker_quotes({"partial": {"HOME": object()}})
    assert complete == 0
    assert consensus == {"HOME": None, "DRAW": None, "AWAY": None}


def test_market_price_assessment_compares_best_price_to_no_vig_fair_price():
    result = _market_price_assessment(2.20, 0.50)
    assert result == {
        "market_fair_odds": 2.0,
        "price_vs_market_fair_pct": 10.0,
        "market_price_status": "ABOVE_MARKET_FAIR",
    }


def test_market_price_assessment_fails_closed_without_market_reference():
    result = _market_price_assessment(2.20, None)
    assert result["market_fair_odds"] is None
    assert result["price_vs_market_fair_pct"] is None
    assert result["market_price_status"] == "MARKET_REFERENCE_UNAVAILABLE"


def test_market_price_assessment_does_not_label_equal_or_worse_prices_as_value():
    assert _market_price_assessment(2.0, 0.50)["market_price_status"] == "AT_OR_BELOW_MARKET_FAIR"
    assert _market_price_assessment(1.9, 0.50)["price_vs_market_fair_pct"] == -5.0


def test_sisal_only_scanner_counts_latest_coherent_snapshots_not_multiple_books():
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from app.api.analysis import _complete_sisal_market_count

    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)

    def quote(event_id, selection, seconds, *, bookmaker="sisal", period="full_time"):
        return SimpleNamespace(
            event_id=event_id, market="1x2", line=None, selection=selection,
            bookmaker=bookmaker, odds=2.0, scope="match", period=period,
            bookmaker_country="IT", playable_it=True, is_stale=False, suspension_known=True,
            derived_from=None, last_update=(now + timedelta(seconds=seconds)).isoformat(),
        )

    rows = [
        quote("e1", "HOME", 0), quote("e1", "DRAW", 30), quote("e1", "AWAY", 60),
        quote("e1", "HOME", 90),
        quote("e1", "HOME", 0, bookmaker="snai"),
        quote("e2", "HOME", 0), quote("e2", "DRAW", 0),
        quote("e3", "HOME", 0), quote("e3", "X", 8 * 60), quote("e3", "2", 9 * 60),
        quote("e4", "HOME", 0, period="first_half"),
        quote("e4", "DRAW", 30, period="first_half"),
        quote("e4", "AWAY", 60, period="first_half"),
    ]
    assert _complete_sisal_market_count(rows) == 1

def test_walk_forward_calibration_gate_requires_multiple_folds_and_beats_baseline():
    from app.api.analysis import _walk_forward_calibration_passes

    good = {
        "folds_completed": 4,
        "aggregate_metrics": {
            "matches_evaluated": 160,
            "brier_skill_vs_uniform": 0.03,
            "log_loss": 1.05,
            "uniform_baseline_log_loss": 1.098612,
        },
    }
    assert _walk_forward_calibration_passes(good) is True
    good["folds_completed"] = 1
    assert _walk_forward_calibration_passes(good) is False


def test_walk_forward_calibration_gate_fails_when_model_underperforms_uniform_baseline():
    from app.api.analysis import _walk_forward_calibration_passes

    weak = {
        "folds_completed": 4,
        "aggregate_metrics": {
            "matches_evaluated": 160,
            "brier_skill_vs_uniform": -0.01,
            "log_loss": 1.12,
            "uniform_baseline_log_loss": 1.098612,
        },
    }
    assert _walk_forward_calibration_passes(weak) is False



def test_sisal_market_count_rejects_unknown_suspension_state():
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.api.analysis import _complete_sisal_market_count

    now = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    rows = [
        SimpleNamespace(
            event_id="e1", market="1x2", line=None, selection=selection,
            bookmaker="sisal", odds=2.0, scope="match", period="full_time",
            bookmaker_country="IT", playable_it=True, is_stale=False,
            derived_from=None, suspension_known=False, last_update=now.isoformat(),
        )
        for selection in ("HOME", "DRAW", "AWAY")
    ]
    assert _complete_sisal_market_count(rows) == 0
