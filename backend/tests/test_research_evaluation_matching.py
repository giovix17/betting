from app.api.analysis import _canonical_team, _event_matches, _team_key


def test_team_key_removes_club_prefixes_and_accents():
    assert _team_key("A.C. Milan") == "milan"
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
