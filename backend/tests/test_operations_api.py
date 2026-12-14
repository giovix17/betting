import pytest

from app.api import operations
from app.collectors.api_football_provider import ApiFootballInvalidKey


def _disable_other_providers(monkeypatch):
    monkeypatch.setattr(operations.settings, "DATA_MODE", "DISABLED")
    monkeypatch.setattr(operations.settings, "FOOTBALL_DATA_API_KEY", None)
    monkeypatch.setattr(operations.settings, "ODDS_API_KEY", None)
    monkeypatch.setattr(operations, "_LAST_PROBE_AT", 0.0)
    monkeypatch.setattr(operations, "_LAST_PROBE_SUMMARY", None)


def test_operations_probe_checks_api_football_key_without_fixture_quota(monkeypatch):
    _disable_other_providers(monkeypatch)
    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", "valid-test-key")
    calls = []

    def validate(self):
        calls.append("status")

    monkeypatch.setattr(operations.ApiFootballProvider, "validate_credentials", validate)

    result = operations.probe_live_data(db=object())

    assert calls == ["status"]
    assert result["api_football"]["status"] == "reachable"
    assert result["api_football"]["quota_consumed"] == 0


def test_operations_probe_reports_rejected_api_football_key(monkeypatch):
    _disable_other_providers(monkeypatch)
    monkeypatch.setattr(operations.settings, "API_FOOTBALL_KEY", "invalid-test-key")

    def reject(self):
        raise ApiFootballInvalidKey(
            "API-Football rifiuta la chiave configurata. Verifica API_FOOTBALL_KEY."
        )

    monkeypatch.setattr(operations.ApiFootballProvider, "validate_credentials", reject)

    result = operations.probe_live_data(db=object())

    assert result["api_football"]["status"] == "invalid_credentials"
    assert "API_FOOTBALL_KEY" in result["api_football"]["message"]
    assert result["api_football"]["quota_consumed"] == 0
