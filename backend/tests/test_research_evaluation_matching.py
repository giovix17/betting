from app.api.analysis import _canonical_team, _event_matches, _resolve_model_team, _team_key


def test_team_key_removes_club_prefixes_and_accents():
    assert _team_key("AC Milan") == "milan"
    assert _team_key("Hellas Verona") == "hellasverona"
    assert _team_key("Internazionale") == "internazionale"


def test_known_serie_a_aliases_resolve_to_same_club():
    assert _canonical_team("Inter") == _canonical_team("FC Internazionale Milano")
    assert _canonical_team("AC Milan") == _canonical_team("Milan")
    assert _canonical_team("Hellas Verona") == _canonical_team("Verona")


def test_event_matching_requires_exact_home_away_order():
    assert _event_matches("Inter", "Milan", "FC Internazionale Milano vs AC Milan")
    assert _event_matches("Roma", "Lazio", "Roma - Lazio")
    assert not _event_matches("Inter", "Milan", "AC Milan vs FC Internazionale Milano")
    assert not _event_matches("Inter", "Milan", "Inter vs Juventus")
    assert not _event_matches("Inter", "Milan", "Serie A: Inter vs Milan")


def test_event_matching_fails_closed_for_unknown_format():
    assert not _event_matches("Roma", "Milan", "Roma Milan")


def test_model_team_resolution_accepts_unique_known_aliases_only():
    teams = {"Internazionale": {}, "Milan": {}, "Roma": {}}
    assert _resolve_model_team("Inter", teams) == "Internazionale"
    assert _resolve_model_team("AC Milan", teams) == "Milan"
    assert _resolve_model_team("Juventus", teams) is None


def test_model_team_resolution_prefers_exact_dataset_name():
    teams = {"Inter": {}, "Internazionale": {}}
    assert _resolve_model_team("Inter", teams) == "Inter"
