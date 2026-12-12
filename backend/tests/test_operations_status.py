from app.api.operations import _provider_state


def test_provider_state_distinguishes_configuration_from_live_reachability():
    assert _provider_state(False, False) == "disabled"
    assert _provider_state(True, False) == "missing_credentials"
    assert _provider_state(True, True) == "configured_not_probed"
    assert _provider_state(True, True, mode_enabled=False) == "configured_but_mode_disabled"
