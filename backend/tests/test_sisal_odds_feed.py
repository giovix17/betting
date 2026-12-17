from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.collectors.sisal_odds_feed import SisalOddsFeed


def _future_kickoff():
    return (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()


def test_sisal_feed_normalizes_only_requested_bookmaker_and_playable_prices(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "count": 1,
        "offset": 0,
        "returned": 1,
        "state": "prematch",
        "odds": [{
            "event_id": "event-123",
            "event": "Roma - Lazio",
            "home_team": "Roma",
            "away_team": "Lazio",
            "commence_time": _future_kickoff(),
            "league": "Serie A",
            "market": "1x2",
            "bookmakers": [
                {
                    "key": "sisal",
                    "family": "flutter",
                    "country": "IT",
                    "is_exchange": False,
                    "playable_it": True,
                    "outcomes": {"HOME": 2.1, "DRAW": 3.2, "AWAY": 3.4},
                    "suspended": ["AWAY"],
                    "last_update": now,
                },
                {
                    "key": "snai",
                    "playable_it": True,
                    "outcomes": {"HOME": 2.2},
                    "last_update": now,
                },
            ],
        }],
    }

    def fake_get(url, params, headers, timeout):
        assert url.endswith("/api/v1/odds")
        assert params["bookmakers"] == "sisal"
        assert headers["x-api-key"] == "test-key"
        return httpx.Response(
            200,
            json=payload,
            headers={"X-RateLimit-Remaining": "42"},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert len(result["items"]) == 2
    assert {item["selection"] for item in result["items"]} == {"HOME", "DRAW"}
    assert all(item["bookmaker"] == "sisal" for item in result["items"])
    assert all(item["is_stale"] is False for item in result["items"])
    assert all(item["bookmaker_country"] == "IT" for item in result["items"])
    assert all(item["derived_from"] is None for item in result["items"])
    assert result["rate_limit_remaining"] == "42"


def test_sisal_feed_rejects_synthetic_response(monkeypatch):
    def fake_get(url, params, headers, timeout):
        return httpx.Response(
            200,
            json={"mock": True, "odds": []},
            request=httpx.Request("GET", url),
        )

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    with pytest.raises(ValueError, match="Synthetic odds response rejected"):
        SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)


def test_legacy_odds_snapshot_table_gets_provenance_columns(monkeypatch, tmp_path):
    from sqlalchemy import create_engine, inspect, text
    import app.database.db as database

    legacy_engine = create_engine(f"sqlite:///{tmp_path / 'legacy.sqlite'}")
    with legacy_engine.begin() as connection:
        connection.execute(text("""
            CREATE TABLE odds_snapshots (
                id INTEGER PRIMARY KEY,
                event_id VARCHAR NOT NULL,
                event VARCHAR NOT NULL,
                market VARCHAR NOT NULL,
                selection VARCHAR NOT NULL,
                bookmaker VARCHAR NOT NULL,
                odds FLOAT NOT NULL,
                source VARCHAR NOT NULL,
                fetched_at DATETIME NOT NULL
            )
        """))

    monkeypatch.setattr(database, "engine", legacy_engine)
    database._migrate_odds_snapshot_provenance()

    columns = {column["name"] for column in inspect(legacy_engine).get_columns("odds_snapshots")}
    assert {"bookmaker_country", "is_exchange", "derived_from", "playable_it"} <= columns
    legacy_engine.dispose()


def test_unchanged_odds_observation_is_not_recorded_again():
    from types import SimpleNamespace
    from app.api.odds import _observation_changed

    previous = SimpleNamespace(
        odds=2.15,
        bookmaker_country="IT",
        is_exchange=False,
        derived_from="pokerstars",
        playable_it=True,
    )
    same = {
        "odds": 2.15,
        "bookmaker_country": "IT",
        "is_exchange": False,
        "derived_from": "pokerstars",
        "playable_it": True,
    }
    assert _observation_changed(previous, same) is False


def test_price_or_provenance_change_creates_new_odds_observation():
    from types import SimpleNamespace
    from app.api.odds import _observation_changed

    previous = SimpleNamespace(
        odds=2.15,
        bookmaker_country="IT",
        is_exchange=False,
        derived_from="pokerstars",
        playable_it=True,
    )
    assert _observation_changed(previous, { "odds": 2.20 }) is True
    assert _observation_changed(previous, {
        "odds": 2.15,
        "bookmaker_country": "IT",
        "is_exchange": False,
        "derived_from": "another-source",
        "playable_it": True,
    }) is True


def test_snapshot_identity_includes_market_line_and_selection():
    from app.api.odds import _snapshot_key

    assert _snapshot_key("e1", "sisal", "1x2", "HOME", None) != _snapshot_key("e1", "sisal", "1x2", "DRAW", None)
    assert _snapshot_key("e1", "sisal", "over_under", "OVER", 2.5) != _snapshot_key("e1", "sisal", "over_under", "OVER", 3.5)


def test_sisal_feed_canonicalizes_total_outcomes_and_deduplicates(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "event-total",
        "commence_time": _future_kickoff(),
        "event": "Roma - Lazio",
        "league": "Serie A",
        "market": "ou",
        "bookmakers": [{
            "key": "sisal",
            "playable_it": True,
            "country": "IT",
            "outcomes": {"Over 2.5": 1.85, "UNDER 2,5": 1.95, "OVER 2.5": 1.85},
            "last_update": now,
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="totals", limit=10)

    assert len(result["items"]) == 2
    assert {(item["market"], item["selection"], item["line"]) for item in result["items"]} == {
        ("totals", "OVER", 2.5), ("totals", "UNDER", 2.5)
    }


def test_sisal_feed_canonicalizes_1x2_aliases(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "event-1x2",
        "commence_time": _future_kickoff(),
        "event": "Inter - Milan",
        "league": "Serie A",
        "market": "match_winner",
        "bookmakers": [{
            "key": "sisal",
            "playable_it": True,
            "country": "IT",
            "outcomes": {"1": 2.0, "X": 3.2, "2": 3.8},
            "last_update": now,
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert {item["selection"] for item in result["items"]} == {"HOME", "DRAW", "AWAY"}
    assert {item["market"] for item in result["items"]} == {"1x2"}


def test_sisal_feed_marks_future_timestamp_stale_and_skips_missing_event_id(monkeypatch):
    from datetime import timedelta

    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()
    payload = {"odds": [
        {"event_id": "future-event", "event": "Roma - Lazio", "commence_time": _future_kickoff(), "league": "Serie A", "market": "1x2",
         "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT", "last_update": future,
                         "outcomes": {"HOME": 2.0}}]},
        {"event": "No event id", "league": "Serie A", "market": "1x2",
         "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT", "last_update": future,
                         "outcomes": {"HOME": 2.0}}]},
    ]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert len(result["items"]) == 1
    assert result["items"][0]["is_stale"] is True
    assert result["items"][0]["age_seconds"] is None


def test_ticket_builder_endpoint_returns_explicit_safe_disabled_state():
    from app.api.tickets import build_ticket

    result = build_ticket(mode="CONSERVATIVE")

    assert result["status"] == "disabled"
    assert result["ticket_created"] is False
    assert result["selections"] == []
    assert result["reason_code"] == "NO_VERIFIED_CALIBRATED_CANDIDATES"


def test_sisal_feed_rejects_quotes_not_explicitly_playable_in_italy(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "event-not-playable",
        "commence_time": _future_kickoff(),
        "event": "Roma - Lazio",
        "league": "Serie A",
        "market": "1x2",
        "bookmakers": [{
            "key": "sisal",
            "playable_it": "false",
            "country": "IT",
            "last_update": now,
            "outcomes": {"HOME": 2.0},
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert result["items"] == []


def test_sisal_feed_excludes_competitions_outside_top_five(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [
        {
            "event_id": "serie-a-event", "event": "Roma - Lazio", "commence_time": _future_kickoff(), "league": "Serie A", "market": "1x2",
            "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT", "last_update": now,
                            "outcomes": {"HOME": 2.0}}],
        },
        {
            "event_id": "champions-league-event", "event": "Inter - Bayern", "commence_time": _future_kickoff(), "league": "UEFA Champions League", "market": "1x2",
            "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT", "last_update": now,
                            "outcomes": {"HOME": 2.0}}],
        },
    ]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert len(result["items"]) == 1
    assert result["items"][0]["event_id"] == "serie-a-event"


def test_sisal_feed_excludes_canonical_suspended_totals_outcome(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "suspended-total",
        "commence_time": _future_kickoff(),
        "event": "Roma - Lazio",
        "league": "Serie A",
        "market": "totals",
        "bookmakers": [{
            "key": "sisal", "playable_it": True, "country": "IT",
            "last_update": now, "suspended": ["OVER"],
            "outcomes": {"Over 2.5": 1.85, "Under 2.5": 1.95},
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="totals", limit=10)

    assert len(result["items"]) == 1
    assert result["items"][0]["selection"] == "UNDER"
    assert result["items"][0]["suspension_known"] is True


def test_sisal_feed_deduplicates_by_real_utc_time_and_keeps_periods_separate(monkeypatch):
    payload = {"odds": [
        {
            "event_id": "same-event", "event": "Roma - Lazio", "commence_time": _future_kickoff(), "league": "Serie A",
            "market": "1x2", "scope": "match", "period": "full_time",
            "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT",
                "last_update": "2026-12-14T13:00:00+01:00", "outcomes": {"HOME": 2.0}}],
        },
        {
            "event_id": "same-event", "event": "Roma - Lazio", "commence_time": _future_kickoff(), "league": "Serie A",
            "market": "1x2", "scope": "match", "period": "full_time",
            "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT",
                "last_update": "2026-12-14T12:30:00Z", "outcomes": {"HOME": 2.2}}],
        },
        {
            "event_id": "same-event", "event": "Roma - Lazio", "commence_time": _future_kickoff(), "league": "Serie A",
            "market": "1x2", "scope": "match", "period": "first_half",
            "bookmakers": [{"key": "sisal", "playable_it": True, "country": "IT",
                "last_update": "2026-12-14T12:30:00Z", "outcomes": {"HOME": 1.9}}],
        },
    ]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert len(result["items"]) == 2
    full_time = next(item for item in result["items"] if item["period"] == "full_time")
    first_half = next(item for item in result["items"] if item["period"] == "first_half")
    assert full_time["odds"] == 2.2
    assert first_half["odds"] == 1.9


def test_snapshot_identity_separates_scope_and_period():
    from app.api.odds import _snapshot_key

    full_time = _snapshot_key("e1", "sisal", "1x2", "HOME", None, "match", "full_time")
    first_half = _snapshot_key("e1", "sisal", "1x2", "HOME", None, "match", "first_half")
    team_total = _snapshot_key("e1", "sisal", "totals", "OVER", 1.5, "team", "full_time")

    assert full_time != first_half
    assert full_time != team_total


def test_sisal_feed_excludes_prices_copied_from_another_bookmaker(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "copied-sisal",
        "commence_time": _future_kickoff(),
        "event": "Roma - Lazio",
        "league": "Serie A",
        "market": "1x2",
        "bookmakers": [{
            "key": "sisal", "playable_it": True, "country": "IT",
            "derived_from": "pokerstars", "last_update": now,
            "outcomes": {"HOME": 2.0, "DRAW": 3.2, "AWAY": 4.0},
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert result["items"] == []


def test_sisal_feed_requires_explicit_italian_bookmaker_country(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "country-unknown",
        "commence_time": _future_kickoff(),
        "event": "Roma - Lazio",
        "league": "Serie A",
        "market": "1x2",
        "bookmakers": [{
            "key": "sisal", "playable_it": True,
            "last_update": now, "outcomes": {"HOME": 2.0},
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert result["items"] == []


def test_sisal_feed_uses_provider_generated_at_to_reject_started_prematch_rows(monkeypatch):
    now = datetime.now(timezone.utc)
    payload = {
        "generated_at": (now + timedelta(minutes=5)).isoformat(),
        "odds": [{
            "event_id": "already-started-in-provider-snapshot",
            "event": "Roma - Lazio",
            "commence_time": (now + timedelta(minutes=2)).isoformat(),
            "league": "Serie A",
            "market": "1x2",
            "bookmakers": [{
                "key": "sisal", "playable_it": True, "country": "IT",
                "last_update": now.isoformat(), "outcomes": {"HOME": 2.0},
            }],
        }],
    }

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert result["items"] == []
    assert result["generated_at"] == payload["generated_at"]


def test_sisal_feed_reports_partial_italian_lane_separately_from_foreign_lane(monkeypatch):
    payload = {
        "state": "prematch",
        "partial_sources": ["italy"],
        "odds": [{
            "event_id": "partial-italy",
            "event": "Roma - Lazio",
            "commence_time": _future_kickoff(),
            "league": "Serie A",
            "market": "1x2",
            "state": "prematch",
            "bookmakers": [{
                "key": "sisal", "playable_it": True, "country": "IT",
                "last_update": datetime.now(timezone.utc).isoformat(),
                "outcomes": {"HOME": 2.0},
            }],
        }],
    }

    def fake_get(url, params, headers, timeout):
        assert params["country"] == "IT"
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert result["feed_complete_for_italy"] is False
    assert result["partial_sources"] == ["italy"]
    assert len(result["items"]) == 1


def test_sisal_feed_rejects_non_prematch_response_state(monkeypatch):
    payload = {"state": "live", "odds": []}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    with pytest.raises(ValueError, match="prematch required"):
        SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)


def test_fresh_quote_after_partial_feed_creates_new_observation():
    from types import SimpleNamespace
    from app.api.odds import _observation_changed

    previous = SimpleNamespace(
        odds=2.0, last_update="2026-12-14T12:00:00Z",
        bookmaker_country="IT", is_exchange=False, derived_from=None,
        playable_it=True, is_stale=True, scope="match", period="full_time",
    )
    incoming = {
        "odds": 2.0, "last_update": "2026-12-14T12:00:00Z",
        "bookmaker_country": "IT", "is_exchange": False, "derived_from": None,
        "playable_it": True, "is_stale": False, "scope": "match", "period": "full_time",
    }

    assert _observation_changed(previous, incoming) is True


@pytest.mark.parametrize("kwargs", [
    {"api_key": ""},
    {"api_key": None},
    {"api_key": "test-key", "bookmakers": ""},
    {"api_key": "test-key", "bookmakers": "sisal;other"},
    {"api_key": "test-key", "timeout": True},
    {"api_key": "test-key", "timeout": float("nan")},
    {"api_key": "test-key", "timeout": float("inf")},
    {"api_key": "test-key", "timeout": 0},
    {"api_key": "test-key", "timeout": 121},
    {"api_key": "test-key", "base_url": "file:///tmp"},
])
def test_sisal_feed_rejects_invalid_configuration(kwargs):
    with pytest.raises(ValueError):
        SisalOddsFeed(**kwargs)


@pytest.mark.parametrize("limit", [True, False, 0, -1, 5001, 1.5, "10", None])
def test_sisal_feed_rejects_invalid_limit_types_and_ranges(limit):
    feed = SisalOddsFeed(api_key="test-key")
    with pytest.raises(ValueError, match="limit must be an integer"):
        feed.get_odds(limit=limit)


@pytest.mark.parametrize("sport,markets", [
    ("", "1x2"), ("calcio", ""), (None, "1x2"), ("calcio", None),
])
def test_sisal_feed_rejects_empty_sport_or_market(sport, markets):
    feed = SisalOddsFeed(api_key="test-key")
    with pytest.raises(ValueError):
        feed.get_odds(sport=sport, markets=markets)


def test_empty_suspension_metadata_is_not_reported_as_verified(monkeypatch):
    now = datetime.now(timezone.utc).isoformat()
    payload = {"odds": [{
        "event_id": "empty-suspension-metadata",
        "commence_time": _future_kickoff(),
        "league": "Serie A",
        "market": "1x2",
        "bookmakers": [{
            "key": "sisal", "playable_it": True, "country": "IT",
            "last_update": now, "suspended": "",
            "outcomes": {"HOME": 2.0},
        }],
    }]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)
    assert len(result["items"]) == 1
    assert result["items"][0]["suspension_known"] is False


@pytest.mark.parametrize("payload", [
    [],
    "not-an-object",
    {"odds": {}},
    {"odds": "not-a-list"},
    {"partial_sources": {"italy": True}, "odds": []},
])
def test_sisal_feed_fails_closed_on_malformed_top_level_payload(payload, monkeypatch):
    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    with pytest.raises(ValueError, match="Malformed odds response"):
        SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)


def test_sisal_feed_skips_malformed_rows_and_marks_unparseable_timestamps_stale(monkeypatch):
    payload = {"odds": [
        None,
        {"event_id": "bad-bookmakers", "commence_time": _future_kickoff(), "league": "Serie A",
         "market": "1x2", "bookmakers": "not-a-list"},
        {"event_id": "bad-outcomes", "commence_time": _future_kickoff(), "league": "Serie A",
         "market": "1x2", "bookmakers": [{"key": "sisal", "country": "IT", "playable_it": True,
         "last_update": {"unexpected": "object"}, "outcomes": ["HOME", 2.0]}]},
    ]}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)
    assert result["items"] == []

def test_sisal_feed_reports_unknown_coverage_without_partial_source_manifest(monkeypatch):
    payload = {"odds": []}

    def fake_get(url, params, headers, timeout):
        return httpx.Response(200, json=payload, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.collectors.sisal_odds_feed.httpx.get", fake_get)
    result = SisalOddsFeed(api_key="test-key").get_odds(markets="1x2", limit=10)

    assert result["feed_complete_for_italy"] is None
    assert result["partial_sources"] == []
