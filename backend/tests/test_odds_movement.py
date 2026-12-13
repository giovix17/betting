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


def test_market_analytics_compares_only_complete_1x2_bookmakers():
    from app.api.odds import _build_market_analytics

    from datetime import timezone
    now = datetime.now(timezone.utc)
    rows = []
    for book, prices in {
        "sisal": {"HOME": 2.0, "DRAW": 3.2, "AWAY": 4.0},
        "bet365": {"HOME": 2.1, "DRAW": 3.1, "AWAY": 3.8},
        "partial": {"HOME": 2.2, "DRAW": 3.0},
    }.items():
        for selection, price in prices.items():
            rows.append(SimpleNamespace(
                event_id="evt-1", event="Roma vs Milan", league="Serie A",
                market="1x2", line=None, bookmaker=book, selection=selection,
                odds=price, fetched_at=now.replace(tzinfo=None),
                playable_it=True, is_stale=False, last_update=now.isoformat(),
            ))

    result = _build_market_analytics(rows)
    assert len(result) == 1
    market = result[0]
    assert market["complete_bookmakers"] == 1
    assert market["selections"]["HOME"]["best_odds"] == 2.0
    assert market["selections"]["HOME"]["best_bookmaker"] == "sisal"
    assert market["selections"]["HOME"]["bookmakers_compared"] == 1
    assert market["average_overround"] > 0


def test_market_analytics_ignores_unknown_outcomes_and_non_1x2_markets():
    from app.api.odds import _build_market_analytics

    now = datetime(2026, 12, 12, 12, 0)
    rows = [
        SimpleNamespace(event_id="evt-2", event="Test", league="L", market="1x2",
            line=None, bookmaker="book", selection=selection, odds=price, fetched_at=now)
        for selection, price in [("HOME", 2.0), ("DRAW", 3.0), ("UNKNOWN", 4.0)]
    ]
    rows += [
        SimpleNamespace(event_id="evt-3", event="Test 2", league="L", market="over_under",
            line=2.5, bookmaker="book", selection=selection, odds=price, fetched_at=now)
        for selection, price in [("OVER", 2.0), ("UNDER", 2.0)]
    ]
    assert _build_market_analytics(rows) == []


def test_snapshot_freshness_expires_even_when_persisted_stale_flag_is_false():
    from datetime import timezone
    from app.api.odds import _snapshot_is_current

    now = datetime.now(timezone.utc)
    fresh = SimpleNamespace(
        bookmaker="sisal", playable_it=True, is_stale=False,
        last_update=now.isoformat(),
    )
    old = SimpleNamespace(
        bookmaker="sisal", playable_it=True, is_stale=False,
        last_update=(now - timedelta(minutes=16)).isoformat(),
    )
    unavailable = SimpleNamespace(
        bookmaker="sisal", playable_it=False, is_stale=False,
        last_update=now.isoformat(),
    )

    assert _snapshot_is_current(fresh, now) is True
    assert _snapshot_is_current(old, now) is False
    assert _snapshot_is_current(unavailable, now) is False


def test_cached_quote_freshness_is_recomputed_from_last_update():
    from datetime import timezone
    from app.api.odds import _refresh_quote_freshness

    now = datetime.now(timezone.utc)
    payload = {"items": [
        {"playable_it": True, "last_update": (now - timedelta(minutes=2)).isoformat()},
        {"playable_it": True, "last_update": (now - timedelta(minutes=16)).isoformat()},
        {"playable_it": False, "last_update": now.isoformat()},
        {"playable_it": True, "last_update": None},
    ]}

    result = _refresh_quote_freshness(payload, now)

    assert result["items"][0]["is_stale"] is False
    assert 119 <= result["items"][0]["age_seconds"] <= 121
    assert result["items"][1]["is_stale"] is True
    assert result["items"][2]["is_stale"] is True
    assert result["items"][3]["is_stale"] is True
