from datetime import datetime, timedelta
from types import SimpleNamespace

from app.api.odds import _summarize_market_movement


def row(price, minutes, *, stale=False, origin="pokerstars", playable=True):
    return SimpleNamespace(
        odds=price,
        fetched_at=datetime(2026, 12, 12, 12, 0) + timedelta(minutes=minutes),
        source="odss",
        bookmaker_country="IT",
        derived_from=origin,
        playable_it=playable,
        is_stale=stale,
    )


def test_movement_sorts_observations_chronologically():
    result = _summarize_market_movement([row(2.1, 20), row(2.4, 0), row(2.25, 10)])
    assert result["opening_odds"] == 2.4
    assert result["latest_odds"] == 2.1
    assert result["direction"] == "shortening"


def test_movement_exposes_observed_range_and_timestamps():
    result = _summarize_market_movement([row(3.0, 0), row(2.8, 10), row(3.2, 20, stale=True)])
    assert result["minimum_odds"] == 2.8
    assert result["maximum_odds"] == 3.2
    assert result["first_seen_at"].endswith("12:00:00")
    assert result["last_seen_at"].endswith("12:20:00")
    assert result["latest_is_stale"] is True


def test_movement_preserves_latest_provenance_and_playability():
    result = _summarize_market_movement([
        row(1.9, 0, origin="unknown", playable=False),
        row(1.8, 5, origin="pokerstars", playable=True),
    ])
    assert result["latest_derived_from"] == "pokerstars"
    assert result["latest_playable_it"] is True
    assert result["latest_bookmaker_country"] == "IT"


def test_zero_opening_price_does_not_divide_by_zero():
    result = _summarize_market_movement([row(0.0, 0), row(1.5, 1)])
    assert result["delta"] == 1.5
    assert result["change_percent"] is None
    assert result["direction"] == "drifting"


def test_single_observation_retains_price_but_not_direction():
    result = _summarize_market_movement([row(1.75, 0)])
    assert result["latest_odds"] == 1.75
    assert result["minimum_odds"] == 1.75
    assert result["maximum_odds"] == 1.75
    assert result["direction"] == "insufficient_history"
    assert result["change_percent"] is None


def test_flat_market_has_zero_delta_and_percentage():
    result = _summarize_market_movement([row(2.0, 0), row(2.0, 5)])
    assert result["delta"] == 0.0
    assert result["change_percent"] == 0.0
    assert result["direction"] == "unchanged"


def test_market_movement_keeps_full_precision_before_rounding():
    result = _summarize_market_movement([row(2.333333, 0), row(2.222222, 5)])
    assert result["delta"] == -0.111111
    assert result["change_percent"] == -4.7619


def test_missing_origin_is_not_fabricated():
    result = _summarize_market_movement([
        row(2.0, 0, origin=None),
        row(1.9, 1, origin=None),
    ])
    assert result["latest_derived_from"] is None
