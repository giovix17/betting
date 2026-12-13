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
    assert dossier["quota_policy"]["estimated_provider_calls_per_dossier"] == 7
    assert dossier["quota_policy"]["maximum_dossiers_per_process_day"] == 10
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
