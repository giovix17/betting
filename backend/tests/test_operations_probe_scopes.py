import pytest
from fastapi import HTTPException

from app.api import operations


def setup_function():
    operations._LAST_PROBE_AT = 0.0
    operations._LAST_PROBE_AT_BY_PROVIDER.clear()


def test_fixture_and_odds_probes_have_independent_cooldowns():
    assert operations._claim_probe_slot(now=1000, provider="fixtures_and_results") == 0
    assert operations._claim_probe_slot(now=1000, provider="sisal_odds") == 0

    assert operations._claim_probe_slot(now=1001, provider="fixtures_and_results") > 0
    assert operations._claim_probe_slot(now=1001, provider="sisal_odds") > 0


def test_fixture_probe_cooldown_does_not_block_odds_probe():
    assert operations._claim_probe_slot(now=2000, provider="fixtures_and_results") == 0
    assert operations._claim_probe_slot(now=2001, provider="sisal_odds") == 0


def test_probe_rejects_unknown_scope_before_database_access():
    with pytest.raises(HTTPException) as exc:
        operations.probe_live_data(scope="unknown", db=None)

    assert exc.value.status_code == 422
