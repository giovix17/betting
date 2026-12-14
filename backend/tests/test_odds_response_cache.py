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
