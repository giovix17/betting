from app.api import odds


def test_odds_response_cache_returns_a_copy_and_tracks_age(monkeypatch):
    monkeypatch.setattr(odds.settings, "ODDS_TTL", 300)
    odds._ODDS_RESPONSE_CACHE.clear()
    key = ("serie a", ("1x2",), 100, "sisal", "https://odss-api.com")
    odds._store_odds_response(key, {"items": [{"odds": 2.0}]}, now=10.0)

    cached = odds._get_cached_odds_response(key, now=42.5)

    assert cached["cache_hit"] is True
    assert cached["cache_age_seconds"] == 32.5
    assert cached["cache_ttl_seconds"] == 300
    cached["items"][0]["odds"] = 99.0
    assert odds._get_cached_odds_response(key, now=43.0)["items"][0]["odds"] == 2.0


def test_odds_response_cache_expires_at_ttl(monkeypatch):
    monkeypatch.setattr(odds.settings, "ODDS_TTL", 30)
    odds._ODDS_RESPONSE_CACHE.clear()
    key = ("", ("1x2",), 5000, "sisal", "https://odss-api.com")
    odds._store_odds_response(key, {"items": []}, now=10.0)

    assert odds._get_cached_odds_response(key, now=39.9) is not None
    assert odds._get_cached_odds_response(key, now=40.0) is None
    assert key not in odds._ODDS_RESPONSE_CACHE


def test_odds_response_cache_is_bounded_and_evicts_least_recently_used(monkeypatch):
    monkeypatch.setattr(odds.settings, "ODDS_TTL", 300)
    monkeypatch.setattr(odds, "ODDS_RESPONSE_CACHE_MAX_ENTRIES", 2)
    odds._ODDS_RESPONSE_CACHE.clear()
    first = ("a", ("1x2",), 10, "sisal", "https://odss-api.com")
    second = ("b", ("1x2",), 10, "sisal", "https://odss-api.com")
    third = ("c", ("1x2",), 10, "sisal", "https://odss-api.com")

    odds._store_odds_response(first, {"items": [{"odds": 1.8}]}, now=1.0)
    odds._store_odds_response(second, {"items": [{"odds": 2.0}]}, now=2.0)
    assert odds._get_cached_odds_response(first, now=3.0) is not None
    odds._store_odds_response(third, {"items": [{"odds": 2.2}]}, now=4.0)

    assert len(odds._ODDS_RESPONSE_CACHE) == 2
    assert first in odds._ODDS_RESPONSE_CACHE
    assert third in odds._ODDS_RESPONSE_CACHE
    assert second not in odds._ODDS_RESPONSE_CACHE


def test_odds_cache_prunes_expired_unrequested_entries(monkeypatch):
    monkeypatch.setattr(odds.settings, "ODDS_TTL", 30)
    odds._ODDS_RESPONSE_CACHE.clear()
    expired = ("expired", ("1x2",), 10, "sisal", "https://odss-api.com")
    fresh = ("fresh", ("1x2",), 10, "sisal", "https://odss-api.com")
    odds._store_odds_response(expired, {"items": []}, now=1.0)
    odds._store_odds_response(fresh, {"items": []}, now=20.0)

    assert odds._get_cached_odds_response(fresh, now=31.0) is not None
    assert expired not in odds._ODDS_RESPONSE_CACHE


def test_live_odds_board_reserves_shared_quota_only_on_cache_miss(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base
    from app.api import operations

    calls = []
    class FakeFeed:
        def __init__(self, **kwargs):
            pass
        def get_odds(self, **kwargs):
            calls.append("provider")
            return {
                "items": [], "source": "odss-api.com", "bookmaker_filter": "sisal",
                "fetched_at": "2026-12-14T12:00:00+00:00", "count": 0, "returned": 0,
                "mock": False, "license_notice": "test",
            }

    quota_calls = []
    def reserve(db):
        quota_calls.append("reserved")
        return {"daily_calls_reserved": len(quota_calls), "daily_limit": 15,
                "monthly_calls_reserved": len(quota_calls), "monthly_limit": 450}

    monkeypatch.setattr(odds.settings, "ODDS_API_KEY", "configured-test-key")
    monkeypatch.setattr(odds.settings, "ODDS_API_BOOKMAKERS", "sisal")
    monkeypatch.setattr(odds.settings, "ODDS_API_BASE_URL", "https://odss-api.com")
    monkeypatch.setattr(odds, "SisalOddsFeed", FakeFeed)
    monkeypatch.setattr(operations, "_reserve_sisal_odds_probe_budget", reserve)
    odds._ODDS_RESPONSE_CACHE.clear()

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            first = odds.get_sisal_odds_board(league="quota-test-league", markets="1x2", limit=1, db=db)
            second = odds.get_sisal_odds_board(league="quota-test-league", markets="1x2", limit=1, db=db)

        assert calls == ["provider"]
        assert quota_calls == ["reserved"]
        assert first["provider_quota"]["daily_calls_reserved"] == 1
        assert second["cache_hit"] is True
    finally:
        odds._ODDS_RESPONSE_CACHE.clear()
        engine.dispose()
