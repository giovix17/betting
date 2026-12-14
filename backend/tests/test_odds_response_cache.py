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


def test_partial_italian_odds_feed_marks_prior_snapshots_stale(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api import operations
    from app.database.models import Base, OddsSnapshot

    class PartialFeed:
        def __init__(self, **kwargs):
            pass
        def get_odds(self, **kwargs):
            return {
                "items": [], "source": "odss-api.com", "bookmaker_filter": "sisal",
                "fetched_at": datetime.now(timezone.utc).isoformat(),
                "partial_sources": ["italy"], "feed_complete_for_italy": False,
                "count": 0, "returned": 0, "mock": False, "license_notice": "test",
            }

    monkeypatch.setattr(odds.settings, "ODDS_API_KEY", "configured-test-key")
    monkeypatch.setattr(odds.settings, "ODDS_API_BOOKMAKERS", "sisal")
    monkeypatch.setattr(odds.settings, "ODDS_API_BASE_URL", "https://odss-api.com")
    monkeypatch.setattr(odds, "SisalOddsFeed", PartialFeed)
    monkeypatch.setattr(operations, "_reserve_sisal_odds_probe_budget", lambda db: {"reserved": True})
    odds._ODDS_RESPONSE_CACHE.clear()

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as db:
            db.add(OddsSnapshot(
                event_id="previous", event="Roma - Lazio", market="1x2", selection="HOME",
                bookmaker="sisal", bookmaker_country="IT", playable_it=True,
                odds=2.0, source="odss-api.com", is_stale=False,
                commence_time=datetime.utcnow() + timedelta(days=1), fetched_at=datetime.utcnow(),
            ))
            db.commit()

            result = odds.get_sisal_odds_board(league="partial-feed-test", markets="1x2", limit=1, db=db)
            db.expire_all()
            saved = db.query(OddsSnapshot).filter(OddsSnapshot.event_id == "previous").one()
            count = db.query(OddsSnapshot).count()

        assert result["feed_complete_for_italy"] is False
        assert result["snapshots_saved"] == 0
        assert result["stale_snapshots_marked"] == 1
        assert "parziale" in result["feed_warning"].lower()
        assert saved.is_stale is True
        assert count == 1
    finally:
        odds._ODDS_RESPONSE_CACHE.clear()
        engine.dispose()



def test_suspension_status_change_is_archived_as_a_new_quote_observation():
    from types import SimpleNamespace
    from app.api.odds import _observation_changed

    previous = SimpleNamespace(
        odds=2.0, last_update="2026-12-14T12:00:00Z",
        bookmaker_country="IT", is_exchange=False, derived_from=None,
        suspension_known=False, playable_it=True, is_stale=False,
        scope="match", period="full_time",
    )
    incoming = {
        "odds": 2.0, "last_update": "2026-12-14T12:00:00Z",
        "bookmaker_country": "IT", "is_exchange": False, "derived_from": None,
        "suspension_known": True, "playable_it": True, "is_stale": False,
        "scope": "match", "period": "full_time",
    }
    assert _observation_changed(previous, incoming) is True
