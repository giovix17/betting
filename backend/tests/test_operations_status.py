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


def test_api_football_dossier_status_is_reported_without_claiming_reachability(monkeypatch):
    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", "configured-test-key")
    assert operations._provider_state(True, bool(operations.settings.API_FOOTBALL_KEY)) == "configured_not_probed"

