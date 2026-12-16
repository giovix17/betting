from app.collectors.dossier_fallback import build_partial_dossier, competition_code

def test_competition_code_maps_top_five_competitions():
    assert competition_code("Serie A") == "SA"
    assert competition_code("Premier League") == "PL"
    assert competition_code("Bundesliga") == "BL1"
    assert competition_code("La Liga") == "PD"
    assert competition_code("Ligue 1") == "FL1"
    assert competition_code("Champions League") is None

def test_partial_dossier_uses_only_returned_table_and_form():
    match = {"id": 99, "competition": "Serie A", "kickoff": "2026-12-20T19:45:00+00:00",
             "home_team": "Internazionale Milano", "away_team": "Juventus FC", "status": "scheduled"}
    payload = {"competition": "Serie A", "season": "2026-08-01", "table": [
        {"position": 1, "team": "Inter", "played": 15, "won": 12, "drawn": 2, "lost": 1,
         "goals_for": 30, "goals_against": 10, "goal_difference": 20, "points": 38, "form": "W,W,D,W,W"},
        {"position": 2, "team": "Juventus", "played": 15, "won": 10, "drawn": 4, "lost": 1,
         "goals_for": 25, "goals_against": 9, "goal_difference": 16, "points": 34, "form": "D,W,W,D,W"},
    ]}
    result = build_partial_dossier(match, payload, fallback_reason="football-data.org non disponibile")
    assert result["source"] == "football-data.org (fallback parziale)"
    assert result["coverage"]["standings"] is True
    assert result["coverage"]["recent_form"] is True
    assert result["coverage"]["lineups"] is False
    assert result["coverage"]["injuries"] is False
    assert result["coverage"]["xg"] is False
    assert result["recent_form"]["home"]["last_5"]["form"] == "WWDWW"
    assert result["recent_form"]["home"]["last_5"]["wins"] == 4
    assert result["recent_form"]["home"]["last_5"]["draws"] == 1
    assert result["recent_form"]["home"]["last_5"]["losses"] == 0
    assert result["recent_form"]["home"]["last_5"]["points"] == 13
    assert result["recent_form"]["home"]["last_5"]["avg_goals_for"] is None
    assert result["recent_form"]["away"]["last_5"]["form"] == "DWWDW"
    assert result["recent_form"]["home"]["last_10"]["played"] == 0
    assert result["recent_form"]["home"]["last_10"]["avg_goals_for"] is None
    assert result["team_statistics"] == {}
    assert result["head_to_head"] == []
    assert result["fallback"]["active"] is True

def test_partial_dossier_does_not_claim_missing_team_form_is_available():
    result = build_partial_dossier(
        {"competition": "Serie A", "home_team": "Unknown FC", "away_team": "Another FC"},
        {"competition": "Serie A", "table": []}, fallback_reason="provider unavailable")
    assert result["coverage"]["standings"] is False
    assert result["coverage"]["recent_form"] is False
    assert result["recent_form"]["home"]["available"] is False
    assert result["recent_form"]["away"]["available"] is False


def test_partial_dossier_derives_full_form_and_goal_metrics_from_recent_results():
    match = {"competition": "Serie A", "home_team": "Inter", "away_team": "Juventus"}
    table = {"competition": "Serie A", "table": [
        {"team": "Inter", "team_id": 100, "position": 1, "points": 30},
        {"team": "Juventus", "team_id": 101, "position": 2, "points": 28},
    ]}
    recent = {
        "home": [
            {"date": "2026-12-10", "result": "W", "goals_for": 2, "goals_against": 1},
            {"date": "2026-12-05", "result": "D", "goals_for": 1, "goals_against": 1},
            {"date": "2026-11-30", "result": "L", "goals_for": 0, "goals_against": 2},
        ],
        "away": [
            {"date": "2026-12-09", "result": "W", "goals_for": 1, "goals_against": 0},
            {"date": "2026-12-01", "result": "W", "goals_for": 3, "goals_against": 1},
        ],
    }
    result = build_partial_dossier(
        match, table, fallback_reason="API key non valida", recent_results=recent
    )

    home = result["recent_form"]["home"]
    assert result["coverage"]["recent_form"] is True
    assert home["last_5"]["played"] == 3
    assert home["last_5"]["form"] == "LDW"
    assert home["last_5"]["points"] == 4
    assert home["last_5"]["avg_goals_for"] == 1.0
    assert home["last_5"]["avg_goals_against"] == 1.33
    assert home["last_5"]["btts_pct"] == 66.7
    assert len(home["matches"]) == 3



def test_fallback_team_keys_reconcile_calendar_and_standings_name_variants():
    from app.collectors.dossier_fallback import _team_key

    pairs = [
        ("Bologna", "Bologna FC 1909"),
        ("Como", "Como 1907"),
        ("Atalanta", "Atalanta BC"),
        ("Pisa", "Pisa Sporting Club"),
        ("Fiorentina", "ACF Fiorentina"),
        ("Lecce", "US Lecce"),
        ("Torino", "Torino FC"),
        ("Udinese", "Udinese Calcio"),
    ]
    for calendar_name, provider_name in pairs:
        assert _team_key(calendar_name) == _team_key(provider_name), (calendar_name, provider_name)


def test_partial_dossier_matches_calendar_names_to_standings_rows_before_fetching_form():
    match = {"competition": "Serie A", "home_team": "Bologna", "away_team": "Como"}
    table = {"competition": "Serie A", "table": [
        {"team": "Bologna FC 1909", "position": 8, "points": 20},
        {"team": "Como 1907", "position": 10, "points": 18},
    ]}
    recent = {
        "home": [{"date": "2026-12-10", "result": "W", "goals_for": 2, "goals_against": 0}],
        "away": [{"date": "2026-12-09", "result": "D", "goals_for": 1, "goals_against": 1}],
    }
    result = build_partial_dossier(match, table, fallback_reason="fixture mismatch", recent_results=recent)

    assert result["recent_form"]["home"]["matches"][0]["opponent"] is None if "opponent" in result["recent_form"]["home"]["matches"][0] else True
    assert result["recent_form"]["home"]["last_5"]["form"] == "W"
    assert result["recent_form"]["away"]["last_5"]["form"] == "D"
    assert result["coverage"]["recent_form"] is True


def test_partial_dossier_without_primary_credentials_is_explicitly_empty(monkeypatch):
    from datetime import datetime
    from app.api import dossier
    from app.database.models import Match

    monkeypatch.setattr(dossier.settings, "DATA_MODE", "LIVE")
    monkeypatch.setattr(dossier.settings, "FOOTBALL_DATA_API_KEY", None)
    match = Match(
        id=991, competition="Serie A", season="2026",
        kickoff=datetime(2026, 12, 20, 19, 45),
        home_team="Roma", away_team="Lazio", status="scheduled",
    )

    result = dossier._fallback_dossier(match, "football-data.org key missing")

    assert result["source"] == "Fonti esterne non disponibili (dossier parziale)"
    assert result["coverage"]["standings"] is False
    assert result["coverage"]["recent_form"] is False
    assert result["coverage"]["lineups"] is False
    assert result["coverage"]["injuries"] is False
    assert result["coverage"]["xg"] is False
    assert any("FOOTBALL_DATA_API_KEY non configurata" in warning for warning in result["coverage"]["warnings"])


def test_non_live_mode_never_calls_external_dossier_providers(monkeypatch):
    from datetime import datetime
    from app.api import dossier
    from app.database.models import Match

    monkeypatch.setattr(dossier.settings, "DATA_MODE", "DISABLED")
    monkeypatch.setattr(dossier.settings, "FOOTBALL_DATA_API_KEY", "configured-test-key")
    monkeypatch.setattr(dossier.settings, "PITCHAPI_API_KEY", "configured-pitch-key")
    monkeypatch.setattr(
        dossier, "FootballDataProvider",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("football-data.org call in DISABLED mode")),
    )
    monkeypatch.setattr(
        dossier, "PitchAPIProvider",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("PitchAPI call in DISABLED mode")),
    )
    match = Match(
        id=992, competition="Serie A", season="2026",
        kickoff=datetime(2026, 12, 20, 19, 45),
        home_team="Roma", away_team="Lazio", status="scheduled",
    )

    result = dossier._fallback_dossier(match, "disabled mode")
    dossier._attach_pitchapi_data(result, match, None)

    assert result["pitchapi"]["status"] == "disabled_by_mode"
    assert result["coverage"]["standings"] is False


def test_frosinone_and_lazio_provider_names_are_reconciled():
    from app.collectors.dossier_fallback import _team_key

    assert _team_key("Frosinone Calcio") == _team_key("Frosinone")
    assert _team_key("SS Lazio") == _team_key("Lazio")
    assert _team_key("Lazio Calcio") == _team_key("Lazio")


def test_pitchapi_is_blocked_for_betting_without_explicit_license_authorization(monkeypatch):
    from datetime import datetime
    from app.api import dossier
    from app.database.models import Match

    monkeypatch.setattr(dossier.settings, "DATA_MODE", "LIVE")
    monkeypatch.setattr(dossier.settings, "PITCHAPI_API_KEY", "configured-pitch-key")
    monkeypatch.setattr(dossier.settings, "PITCHAPI_BETTING_USE_AUTHORIZED", False)
    monkeypatch.setattr(
        dossier, "PitchAPIProvider",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("PitchAPI must remain blocked")),
    )
    match = Match(
        id=993, competition="Serie A", season="2026",
        kickoff=datetime(2026, 12, 20, 19, 45),
        home_team="Roma", away_team="Lazio", status="scheduled",
    )
    result = {"coverage": {"warnings": []}}

    dossier._attach_pitchapi_data(result, match, None)

    assert result["pitchapi"]["status"] == "blocked_licensing"
    assert any("feed con licenza" in warning for warning in result["coverage"]["warnings"])
