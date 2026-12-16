import httpx

from app.api import operations


def test_provider_state_distinguishes_configuration_from_live_reachability():
    assert operations._provider_state(False, False) == "disabled"
    assert operations._provider_state(True, False) == "missing_credentials"
    assert operations._provider_state(True, True) == "configured_not_probed"
    assert operations._provider_state(True, True, mode_enabled=False) == "configured_but_mode_disabled"


def test_probe_cooldown_limits_repeated_upstream_calls():
    operations._LAST_PROBE_AT = 0.0

    assert operations._claim_probe_slot(now=100.0) == 0
    assert operations._claim_probe_slot(now=200.0) == 801
    assert operations._claim_probe_slot(now=1000.0) == 0


def test_provider_errors_are_sanitized_and_do_not_expose_request_headers():
    request = httpx.Request("GET", "https://provider.example/api", headers={"x-api-key": "never-expose"})
    response = httpx.Response(401, request=request)
    error = httpx.HTTPStatusError("unauthorized", request=request, response=response)

    result = operations._safe_provider_error(error)

    assert result == {
        "status": "error",
        "http_status": 401,
        "message": "Credenziali o permessi non validi.",
    }
    assert "never-expose" not in str(result)


def test_provider_network_errors_return_safe_message():
    request = httpx.Request("GET", "https://provider.example/api")
    error = httpx.ConnectError("network failure", request=request)

    assert operations._safe_provider_error(error) == {
        "status": "error",
        "message": "Provider temporaneamente irraggiungibile.",
    }



def test_data_status_reports_dossier_provider_configuration_and_budget(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", "configured-test-key")
    with Session(engine) as db:
        result = operations.get_data_status(db)

    dossier = result["providers"]["pre_match_dossier"]
    assert dossier["provider"] == "API-Football v3"
    assert dossier["status"] == "configured_not_probed"
    assert dossier["quota_policy"]["estimated_provider_calls_per_dossier"] == 9
    assert dossier["quota_policy"]["maximum_dossiers_per_day"] == 7
    assert dossier["quota_policy"]["automatic_polling"] is False
    assert result["capabilities"]["value_scanner_enabled"] is False
    engine.dispose()


def test_provider_400_diagnostic_includes_safe_upstream_hint():
    request = httpx.Request("GET", "https://provider.example/api")
    response = httpx.Response(400, json={"message": "dateTo must be used with dateFrom"}, request=request)
    error = httpx.HTTPStatusError("bad request", request=request, response=response)

    result = operations._safe_provider_error(error)

    assert result["http_status"] == 400
    assert "dateTo must be used with dateFrom" in result["message"]


def test_data_status_reports_duplicate_fixtures_and_unknown_quote_age():
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, Match, OddsSnapshot

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        kickoff = datetime(2026, 12, 14, 19, 45)
        db.add_all([
            Match(id=501, competition="Serie A", season="2026", kickoff=kickoff, home_team="Roma", away_team="Milan", status="scheduled"),
            Match(id=502, competition="Serie A", season="2026", kickoff=kickoff, home_team="Roma", away_team="Milan", status="scheduled"),
            OddsSnapshot(event_id="event-1", event="Roma - Milan", market="1x2", selection="HOME", bookmaker="sisal",
                         odds=2.0, source="test", fetched_at=datetime.utcnow(), age_seconds=None, is_stale=True),
        ])
        db.commit()

        result = operations.get_data_status(db)
        stored = result["stored_data"]

        assert stored["duplicate_match_groups"] == 1
        assert stored["duplicate_match_rows"] == 1
        assert stored["odds_snapshots_unknown_age"] == 1
        assert stored["odds_stale_ratio_pct"] == 100.0
        assert any("duplicate" in warning.lower() or "duplicate" in warning.lower() for warning in result["warnings"])

    engine.dispose()



def test_probe_checks_api_football_key_with_single_status_call(monkeypatch):
    from app.api import operations
    from app.collectors.api_football_provider import ApiFootballProvider

    calls = []
    class FakeApiFootball:
        def __init__(self, api_key):
            assert api_key == "configured-test-key"
        def validate_credentials(self):
            calls.append("status")

    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", "configured-test-key")
    monkeypatch.setattr(operations.settings, "DATA_MODE", "DISABLED")
    monkeypatch.setattr(operations.settings, "FOOTBALL_DATA_API_KEY", None)
    monkeypatch.setattr(operations.settings, "ODDS_API_KEY", None)
    monkeypatch.setattr(operations, "ApiFootballProvider", FakeApiFootball)
    monkeypatch.setattr(operations, "_claim_probe_slot", lambda: 0)
    operations._LAST_PROBE_SUMMARY = None

    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        result = operations.probe_live_data(db)

    assert calls == ["status"]
    assert result["api_football"]["status"] == "reachable"
    assert result["api_football"]["quota_note"].startswith("Preflight account-status only")
    engine.dispose()


def test_probe_sanitizes_invalid_api_football_key(monkeypatch):
    from app.api import operations
    from app.collectors.api_football_provider import ApiFootballInvalidKey

    class InvalidKeyProvider:
        def __init__(self, api_key):
            pass
        def validate_credentials(self):
            raise ApiFootballInvalidKey("do not expose token material")

    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", "secret-value")
    monkeypatch.setattr(operations.settings, "DATA_MODE", "DISABLED")
    monkeypatch.setattr(operations.settings, "FOOTBALL_DATA_API_KEY", None)
    monkeypatch.setattr(operations.settings, "ODDS_API_KEY", None)
    monkeypatch.setattr(operations, "ApiFootballProvider", InvalidKeyProvider)
    monkeypatch.setattr(operations, "_claim_probe_slot", lambda: 0)
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        result = operations.probe_live_data(db)

    assert result["api_football"]["status"] == "error"
    assert "secret-value" not in str(result)
    assert "do not expose token material" not in str(result)
    engine.dispose()



def test_sisal_odds_probe_budget_persists_daily_and_monthly_caps():
    from datetime import datetime
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.operations import _reserve_sisal_odds_probe_budget
    from app.database.models import Base, ProviderDailyUsage, ProviderMonthlyUsage

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 14, 12, 0)
    with Session(engine) as db:
        for expected in range(1, 15):
            result = _reserve_sisal_odds_probe_budget(db, now)
            assert result["daily_calls_reserved"] == expected
            assert result["monthly_calls_reserved"] == expected
        with pytest.raises(HTTPException) as exc:
            _reserve_sisal_odds_probe_budget(db, now)
        assert exc.value.status_code == 429
        assert db.query(ProviderDailyUsage).filter_by(provider="odds_aggregator").one().calls == 14
        assert db.query(ProviderMonthlyUsage).filter_by(provider="odds_aggregator").one().calls == 14

        # A new UTC day resets the daily budget but retains the monthly total.
        next_day = datetime(2026, 12, 15, 0, 1)
        next_result = _reserve_sisal_odds_probe_budget(db, next_day)
        assert next_result["daily_calls_reserved"] == 1
        assert next_result["monthly_calls_reserved"] == 15

    engine.dispose()


def test_sisal_odds_probe_budget_stops_before_monthly_free_plan_ceiling():
    from datetime import datetime
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.operations import _reserve_sisal_odds_probe_budget
    from app.database.models import Base, ProviderDailyUsage, ProviderMonthlyUsage

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 14, 12, 0)
    with Session(engine) as db:
        db.add(ProviderMonthlyUsage(provider="odds_aggregator", usage_month="2026-12", calls=450))
        db.commit()
        with pytest.raises(HTTPException) as exc:
            _reserve_sisal_odds_probe_budget(db, now)
        assert exc.value.status_code == 429
        assert "450" in str(exc.value.detail)
        assert db.query(ProviderMonthlyUsage).filter_by(provider="odds_aggregator").one().calls == 450
        assert db.query(ProviderDailyUsage).filter_by(provider="odds_aggregator").count() == 0

    engine.dispose()


def test_data_status_exposes_pitchapi_configuration_and_daily_budget(monkeypatch):
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, ProviderDailyUsage, ProviderMonthlyUsage, OddsSnapshot

    monkeypatch.setattr(operations.settings, "PITCHAPI_API_KEY", "configured-pitchapi-key")
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    usage_date = datetime.utcnow().date().isoformat()
    with Session(engine) as db:
        db.add_all([
            ProviderDailyUsage(provider="pitchapi", usage_date=usage_date, calls=45),
            ProviderDailyUsage(provider="odds_aggregator", usage_date=usage_date, calls=7),
            ProviderMonthlyUsage(provider="odds_aggregator", usage_month=datetime.utcnow().strftime("%Y-%m"), calls=123),
            OddsSnapshot(event_id="direct", event="Roma - Lazio", market="1x2", selection="HOME",
                         bookmaker="sisal", bookmaker_country="IT", playable_it=True, odds=2.0, source="test", fetched_at=datetime.utcnow()),
            OddsSnapshot(event_id="official", event="Juventus - Inter", market="1x2", selection="HOME",
                         bookmaker="sisal", bookmaker_country="IT", playable_it=True, odds=2.0,
                         source="SISAL.COM", fetched_at=datetime.utcnow()),
            OddsSnapshot(event_id="copied", event="Inter - Milan", market="1x2", selection="HOME",
                         bookmaker="sisal", bookmaker_country="IT", odds=2.0, source="test", fetched_at=datetime.utcnow(),
                         derived_from="pokerstars"),
            OddsSnapshot(event_id="unknown-country", event="Milan - Napoli", market="1x2", selection="HOME",
                         bookmaker="sisal", playable_it=True, odds=2.0, source="test", fetched_at=datetime.utcnow()),
        ])
        db.commit()
        result = operations.get_data_status(db)

    provider = result["providers"]["pitchapi"]
    assert provider["status"] == "configured_not_probed"
    assert provider["credential_configured"] is True
    assert provider["quota_policy"]["calls_reserved_today"] == 45
    assert provider["quota_policy"]["calls_reserved_per_dossier"] == 15
    assert provider["quota_policy"]["application_daily_call_budget"] == 3000
    assert "non" in provider["licensing_note"].lower()
    odds_quota = result["providers"]["sisal_odds"]["quota_policy"]
    assert odds_quota["daily_calls_reserved"] == 7
    assert odds_quota["monthly_calls_reserved"] == 123
    assert odds_quota["shared_across_board_and_probe"] is True
    assert result["stored_data"]["odds_snapshots_sisal_direct"] == 1
    assert result["stored_data"]["odds_snapshots_sisal_aggregated"] == 2
    assert result["stored_data"]["odds_snapshots_sisal_derived"] == 1
    assert result["stored_data"]["odds_snapshots_sisal_unknown_country"] == 1
    assert any("copiati da altri bookmaker" in warning for warning in result["warnings"])
    assert any("paese di licenza IT verificato" in warning for warning in result["warnings"])
    engine.dispose()


def test_saved_odds_kickoff_is_normalized_to_utc_and_invalid_timestamp_is_rejected():
    from datetime import datetime, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.operations import _save_odds_observations
    from app.database.models import Base, OddsSnapshot

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    items = [
        {
            "event_id": "utc-normalized", "event": "Roma - Milan", "league": "Serie A",
            "commence_time": "2026-12-15T20:00:00+01:00",
            "market": "1x2", "selection": "HOME", "bookmaker": "sisal",
            "odds": 2.1, "playable_it": True, "is_stale": False,
            "last_update": "2026-12-15T18:55:00+00:00", "source": "odss-api.com",
        },
        {
            "event_id": "bad-timestamp", "event": "Inter - Juventus", "league": "Serie A",
            "commence_time": "not-a-date",
            "market": "1x2", "selection": "HOME", "bookmaker": "sisal",
            "odds": 2.0, "playable_it": True, "is_stale": False,
            "last_update": "2026-12-15T18:55:00+00:00", "source": "odss-api.com",
        },
    ]
    with Session(engine) as db:
        inserted, skipped = _save_odds_observations(
            db, items, datetime(2026, 12, 15, 19, 0)
        )
        db.commit()
        saved = db.query(OddsSnapshot).one()
        assert inserted == 1
        assert skipped == 1
        assert saved.event_id == "utc-normalized"
        assert saved.commence_time == datetime(2026, 12, 15, 19, 0)
    engine.dispose()


def test_data_status_reports_observed_top_five_coverage_and_unknown_competitions():
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, HistoricalMatch, Match, OddsSnapshot

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalMatch(fingerprint="a" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="Roma", away_team="Milan",
                home_goals=2, away_goals=1, source="OpenFootball CC0"),
            HistoricalMatch(fingerprint="b" * 64, competition="Serie A", season="2024-2025",
                match_date=datetime(2024, 8, 24), home_team="Milan", away_team="Roma",
                home_goals=0, away_goals=0, source="OpenFootball CC0"),
            HistoricalMatch(fingerprint="c" * 64, competition="Unknown Cup", season="2024",
                match_date=datetime(2024, 1, 1), home_team="A", away_team="B",
                home_goals=1, away_goals=0, source="unknown-source"),
            Match(id=9001, competition="Premier League", season="2025", kickoff=datetime(2025, 1, 1),
                home_team="Arsenal", away_team="Chelsea", status="scheduled"),
            OddsSnapshot(event_id="odds-1", event="Roma - Milan", league="Serie A", market="1x2",
                selection="HOME", bookmaker="sisal", odds=2.1, source="odss-api.com",
                fetched_at=datetime(2026, 12, 16)),
        ])
        db.commit()
        result = operations.get_data_status(db)

    leagues = {item["competition"]: item for item in result["league_coverage"]}
    assert set(leagues) == {"SA", "PL", "BL1", "PD", "FL1"}
    assert leagues["SA"]["historical_matches"] == 2
    assert leagues["SA"]["historical_seasons"][0]["distinct_sources"] == 1
    assert leagues["SA"]["quote_snapshots"] == 1
    assert leagues["PL"]["fixtures_stored"] == 1
    assert leagues["BL1"]["status"] == "no_data"
    assert result["unclassified_competition_records"]["historical_matches"] == 1
    assert result["historical_sources"][0] == {"source": "OpenFootball CC0", "records": 2}
    engine.dispose()


def test_data_status_reports_fixture_provenance_coverage():
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, Match

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            Match(id=901, competition="Serie A", season="2026", kickoff=datetime(2026, 12, 16, 19, 45),
                home_team="Roma", away_team="Milan", status="scheduled",
                source="football-data.org", source_updated_at=datetime(2026, 12, 16, 10, 0)),
            Match(id=902, competition="Serie A", season="2026", kickoff=datetime(2026, 12, 17, 19, 45),
                home_team="Lazio", away_team="Napoli", status="scheduled"),
        ])
        db.commit()
        result = operations.get_data_status(db)
    stored = result["stored_data"]
    assert stored["matches_with_source"] == 1
    assert stored["matches_with_source_timestamp"] == 1
    assert stored["latest_fixture_source_update_at"] == "2026-12-16T10:00:00Z"
    assert {item["source"]: item["records"] for item in stored["fixture_sources"]} == {"unknown": 1, "football-data.org": 1}
    engine.dispose()


def test_fixture_probe_persists_provider_provenance_and_normalizes_utc():
    from datetime import datetime, timezone, timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.operations import _persist_fixture_observations
    from app.database.models import Base, Match

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        count = _persist_fixture_observations(db, [{
            "id": 42001, "competition": "Serie A", "season": "2026",
            "kickoff": datetime(2026, 12, 16, 20, 45, tzinfo=timezone(timedelta(hours=1))),
            "home_team": "Roma", "away_team": "Milan", "status": "scheduled",
            "source": "football-data.org",
            "source_updated_at": "2026-12-16T18:00:00+00:00",
        }])
        db.commit()
        match = db.get(Match, 42001)
        assert count == 1
        assert match.kickoff == datetime(2026, 12, 16, 19, 45)
        assert match.date == datetime(2026, 12, 16, 0, 0)
        assert match.source == "football-data.org"
        assert match.source_updated_at == datetime(2026, 12, 16, 18, 0)
    engine.dispose()


def test_fixture_probe_skips_invalid_kickoff_and_keeps_unknown_timestamp_explicit():
    from datetime import datetime, timezone
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.operations import _persist_fixture_observations
    from app.database.models import Base, Match

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        count = _persist_fixture_observations(db, [
            {"id": 42002, "competition": "Serie A", "kickoff": "not-a-date",
             "home_team": "Roma", "away_team": "Milan", "source": "football-data.org"},
            {"id": 42003, "competition": "Serie A", "kickoff": datetime(2026, 12, 16, 19, 45, tzinfo=timezone.utc),
             "home_team": "Roma", "away_team": "Lazio", "source": "football-data.org",
             "source_updated_at": "invalid-timestamp"},
        ])
        db.commit()
        assert count == 1
        match = db.get(Match, 42003)
        assert match.source == "football-data.org"
        assert match.source_updated_at is None
        assert db.get(Match, 42002) is None
    engine.dispose()


def test_central_provider_registry_separates_config_from_verified_reachability():
    from types import SimpleNamespace
    from app.collectors.provider_registry import build_provider_registry

    config = SimpleNamespace(
        DATA_MODE="LIVE", FOOTBALL_DATA_API_KEY="fixture-key",
        API_FOOTBALL_KEY=None, PITCHAPI_API_KEY="pitch-key",
        ODDS_API_KEY="odds-key", SISAL_API_KEY="direct-key", SISAL_ENDPOINT="https://sisal.example",
    )
    registry = {item["id"]: item for item in build_provider_registry(config, {
        "checked_at": "2026-12-16T10:00:00Z",
        "fixtures_and_results": {"status": "reachable"},
        "sisal_odds": {"status": "error"},
    })}
    assert registry["football_data"]["status"] == "reachable"
    assert registry["football_data"]["credential_configured"] is True
    assert registry["api_football"]["status"] == "missing_credentials"
    assert registry["pitchapi"]["status"] == "configured_not_probed"
    assert registry["odds_aggregator"]["status"] == "error"
    assert registry["sisal_direct"]["status"] == "not_implemented"
    assert registry["sisal_direct"]["enabled"] is False
    assert registry["thesportsdb_legacy"]["status"] == "disabled"



def test_data_status_restores_latest_provider_probe_from_database(monkeypatch):
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, ProviderProbeStatus

    monkeypatch.setattr(operations, "_LAST_PROBE_SUMMARY", None)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(ProviderProbeStatus(
            provider="api_football", status="error",
            checked_at=datetime(2026, 12, 16, 10, 30),
            payload_json='{"status":"error","message":"Account sospeso"}',
        ))
        db.commit()
        result = operations.get_data_status(db)
    assert result["last_probe"]["api_football"]["status"] == "error"
    assert result["last_probe"]["api_football"]["message"] == "Account sospeso"
    assert result["last_probe"]["checked_at"] == "2026-12-16T10:30:00Z"
    assert "persistite nel database" in result["capabilities"]["note"]
    engine.dispose()


def test_probe_persists_provider_status_for_restart_recovery(monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, ProviderProbeStatus

    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", None)
    monkeypatch.setattr(operations.settings, "DATA_MODE", "DISABLED")
    monkeypatch.setattr(operations.settings, "FOOTBALL_DATA_API_KEY", None)
    monkeypatch.setattr(operations.settings, "ODDS_API_KEY", None)
    monkeypatch.setattr(operations, "_claim_probe_slot", lambda: 0)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        result = operations.probe_live_data(db)
        rows = {row.provider: row for row in db.query(ProviderProbeStatus).all()}
    assert set(rows) == {"fixtures_and_results", "sisal_odds", "api_football"}
    assert rows["api_football"].status == result["api_football"]["status"] == "skipped"
    assert rows["fixtures_and_results"].payload_json
    engine.dispose()



def test_probe_cooldown_survives_backend_restart(monkeypatch):
    from datetime import datetime, timedelta
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database.models import Base, ProviderProbeStatus

    monkeypatch.setattr(operations, "_LAST_PROBE_AT", 0.0)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(ProviderProbeStatus(
            provider="sisal_odds", status="reachable",
            checked_at=datetime.utcnow() - timedelta(seconds=30),
            payload_json='{"status":"reachable"}',
        ))
        db.commit()
        with pytest.raises(HTTPException) as exc:
            operations.probe_live_data(db)
    assert exc.value.status_code == 429
    assert "Riprova tra circa" in exc.value.detail
    engine.dispose()
