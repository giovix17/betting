from datetime import datetime, timedelta

from types import SimpleNamespace

from app.api.odds import _summarize_market_movement


def snapshot(price, minutes, stale=False):
    return SimpleNamespace(
        odds=price,
        fetched_at=datetime(2026, 12, 12, 12, 0) + timedelta(minutes=minutes),
        source="odss",
        bookmaker_country="IT",
        derived_from="pokerstars",
        playable_it=True,
        is_stale=stale,
    )


def test_market_movement_reports_shortening_from_real_observations():
    result = _summarize_market_movement([
        snapshot(2.40, 0),
        snapshot(2.25, 10),
        snapshot(2.10, 20),
    ])

    assert result["observations"] == 3
    assert result["opening_odds"] == 2.4
    assert result["latest_odds"] == 2.1
    assert result["delta"] == -0.3
    assert result["change_percent"] == -12.5
    assert result["direction"] == "shortening"
    assert result["minimum_odds"] == 2.1
    assert result["maximum_odds"] == 2.4
    assert result["latest_derived_from"] == "pokerstars"


def test_single_observation_does_not_invent_market_movement():
    result = _summarize_market_movement([snapshot(1.95, 0)])

    assert result["observations"] == 1
    assert result["opening_odds"] == 1.95
    assert result["latest_odds"] == 1.95
    assert result["delta"] is None
    assert result["change_percent"] is None
    assert result["direction"] == "insufficient_history"


def test_market_movement_reports_drifting_and_unchanged_prices():
    drifting = _summarize_market_movement([snapshot(1.8, 0), snapshot(2.0, 5)])
    unchanged = _summarize_market_movement([snapshot(2.0, 0), snapshot(2.0, 5)])

    assert drifting["direction"] == "drifting"
    assert drifting["change_percent"] == 11.1111
    assert unchanged["direction"] == "unchanged"
    assert unchanged["delta"] == 0.0
