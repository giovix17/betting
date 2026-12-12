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
