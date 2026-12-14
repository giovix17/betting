from app.collectors.pitchapi_provider import PitchAPIProvider


class FakeResponse:
    def __init__(self, data):
        self._data = {"data": data}
        self.status_code = 200
    def raise_for_status(self):
        return None
    def json(self):
        return self._data


class FakeClient:
    def __init__(self, **kwargs):
        self.calls = []
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def get(self, url, params=None):
        self.calls.append((url, params or {}))
        if "/date/" in url:
            day = url.rsplit("/", 1)[-1]
            matches = []
            if day == "2026-12-20":
                matches = [{
                    "id": "m_fixture1",
                    "time_utc": "2026-12-20T19:45:00Z",
                    "home_team": {"id": "t_inter", "name": "Inter"},
                    "away_team": {"id": "t_juve", "name": "Juventus"},
                    "league": {"id": "l_seriea", "name": "Serie A"},
                }]
            return FakeResponse({"matches": matches})
        if url.endswith("/matches/m_fixture1/lineups"):
            return FakeResponse({
                "match_id": "m_fixture1",
                "home_team": {"id": "t_inter", "name": "Inter"},
                "away_team": {"id": "t_juve", "name": "Juventus"},
                "home": {"formation": "3-5-2", "confirmed": False, "lineup_type": "lastStarting11",
                         "coach": {"name": "Coach H"}, "starters": [{"name": "Player H", "shirt_number": "9", "position_id": 4}],
                         "subs": []},
                "away": {"formation": "4-3-3", "confirmed": True, "coach": {"name": "Coach A"},
                         "starters": [{"name": "Player A", "shirt_number": "10", "position_id": 4}], "subs": []},
            })
        if url.endswith("/leagues/l_seriea/matches"):
            return FakeResponse({"matches": [
                {"id": "m_recent_home", "time_utc": "2026-12-14T19:45:00Z",
                 "home_team": {"id": "t_inter", "name": "Inter"}, "away_team": {"id": "t_torino", "name": "Torino"},
                 "score_home": 2, "score_away": 0},
                {"id": "m_recent_away", "time_utc": "2026-12-15T19:45:00Z",
                 "home_team": {"id": "t_milan", "name": "Milan"}, "away_team": {"id": "t_juve", "name": "Juventus"},
                 "score_home": 1, "score_away": 1},
            ]})
        if url.endswith("/matches/m_recent_home/shots"):
            return FakeResponse({"match_id": "m_recent_home", "periods": [{"period": "1H", "shots": [
                {"team_id": "t_inter", "expected_goals": 0.3},
                {"team_id": "t_torino", "expected_goals": 0.2},
            ]}]})
        if url.endswith("/matches/m_recent_away/shots"):
            return FakeResponse({"match_id": "m_recent_away", "periods": [{"period": "1H", "shots": [
                {"team_id": "t_milan", "expected_goals": 0.1},
                {"team_id": "t_juve", "expected_goals": 0.4},
            ]}]})
        raise AssertionError(f"Unexpected URL: {url}")


def test_pitchapi_maps_predicted_and_confirmed_lineups_and_recent_xg():
    provider = PitchAPIProvider("free-test-key", client_factory=FakeClient)
    result = provider.get_dossier({
        "kickoff": "2026-12-20T19:45:00Z",
        "home_team": "Inter", "away_team": "Juventus", "competition": "SA",
    })

    assert result["provider"] == "PitchAPI"
    assert result["match_id"] == "m_fixture1"
    assert result["lineups"]["status"] == "mixed"
    assert result["lineups"]["teams"]["home"]["confirmed"] is False
    assert result["lineups"]["teams"]["away"]["confirmed"] is True
    assert result["lineups"]["teams"]["home"]["startXI"][0]["name"] == "Player H"

    home = result["xg_data"]["teams"]["home"]
    away = result["xg_data"]["teams"]["away"]
    assert result["xg_data"]["status"] == "available"
    assert home["matches_available"] == 1
    assert home["avg_xg_for"] == 0.3
    assert home["avg_xg_against"] == 0.2
    assert away["avg_xg_for"] == 0.4
    assert away["avg_xg_against"] == 0.1


def test_pitchapi_rejects_ambiguous_or_unmatched_fixtures():
    class EmptyClient(FakeClient):
        def get(self, url, params=None):
            if "/date/" in url:
                return FakeResponse({"matches": []})
            raise AssertionError(url)

    provider = PitchAPIProvider("free-test-key", client_factory=EmptyClient)
    import pytest
    from app.collectors.pitchapi_provider import PitchAPIError

    with pytest.raises(PitchAPIError, match="non ha trovato"):
        provider.get_dossier({
            "kickoff": "2026-12-20T19:45:00Z",
            "home_team": "Inter", "away_team": "Juventus", "competition": "SA",
        })


def test_pitchapi_requires_a_server_side_key():
    import pytest
    with pytest.raises(ValueError, match="key is required"):
        PitchAPIProvider("")



def test_pitchapi_does_not_count_missing_shot_xg_as_zero():
    class IncompleteXgClient(FakeClient):
        def get(self, url, params=None):
            if url.endswith("/matches/m_recent_home/shots"):
                return FakeResponse({"match_id": "m_recent_home", "periods": [{"period": "1H", "shots": [
                    {"team_id": "t_inter", "expected_goals": 0.3},
                    {"team_id": "t_torino"},
                ]}]})
            return super().get(url, params)

    result = PitchAPIProvider("free-test-key", client_factory=IncompleteXgClient).get_dossier({
        "kickoff": "2026-12-20T19:45:00Z",
        "home_team": "Inter", "away_team": "Juventus", "competition": "SA",
    })

    home = result["xg_data"]["teams"]["home"]
    assert home["matches_available"] == 0
    assert home["avg_xg_for"] is None
    assert result["xg_data"]["teams"]["away"]["matches_available"] == 1


def test_dossier_cache_signature_changes_when_pitchapi_is_configured(monkeypatch):
    from datetime import datetime, timezone
    from app.api import dossier as dossier_api
    from app.database.models import Match

    match = Match(
        competition="SA",
        kickoff=datetime(2026, 12, 20, 19, 45, tzinfo=timezone.utc),
        home_team="Inter",
        away_team="Juventus",
        status="scheduled",
    )
    monkeypatch.setattr(dossier_api.settings, "PITCHAPI_API_KEY", None)
    without_pitchapi = dossier_api._match_signature(match)
    monkeypatch.setattr(dossier_api.settings, "PITCHAPI_API_KEY", "test-key")
    with_pitchapi = dossier_api._match_signature(match)

    assert without_pitchapi != with_pitchapi



def test_dossier_cache_ttl_shortens_near_kickoff():
    from datetime import datetime, timedelta, timezone
    from app.api import dossier as dossier_api
    from app.database.models import Match

    now = datetime(2026, 12, 20, 16, 0, tzinfo=timezone.utc)
    match = Match(
        competition="SA", kickoff=now + timedelta(hours=1),
        home_team="Inter", away_team="Juventus", status="scheduled",
    )
    assert dossier_api._cache_ttl_for_match(match, now) == 600

    match.kickoff = now + timedelta(hours=12)
    assert dossier_api._cache_ttl_for_match(match, now) == 1800

    match.kickoff = now + timedelta(days=2)
    assert dossier_api._cache_ttl_for_match(match, now) == 21600



def test_pitchapi_season_summary_builds_recent_form_splits_table_and_h2h():
    from datetime import datetime, timezone

    kickoff = datetime(2026, 12, 20, 19, 45, tzinfo=timezone.utc)
    matches = [
        {"id": "m1", "time_utc": "2026-12-10T18:00:00Z", "home_team": {"id": "h", "name": "Home FC"}, "away_team": {"id": "a", "name": "Away FC"}, "score_home": 2, "score_away": 1},
        {"id": "m2", "time_utc": "2026-12-12T18:00:00Z", "home_team": {"id": "h", "name": "Home FC"}, "away_team": {"id": "x", "name": "Other FC"}, "score_home": 0, "score_away": 0},
        {"id": "m3", "time_utc": "2026-12-14T18:00:00Z", "home_team": {"id": "a", "name": "Away FC"}, "away_team": {"id": "x", "name": "Other FC"}, "score_home": 3, "score_away": 0},
        {"id": "future", "time_utc": "2026-12-21T18:00:00Z", "home_team": {"id": "h", "name": "Home FC"}, "away_team": {"id": "a", "name": "Away FC"}, "score_home": None, "score_away": None},
    ]
    result = PitchAPIProvider._season_summary(
        matches, {"id": "h", "name": "Home FC"}, {"id": "a", "name": "Away FC"}, kickoff
    )

    home = result["recent_form"]["home"]
    away = result["recent_form"]["away"]
    assert home["last_10"]["played"] == 2
    assert home["last_10"]["form"] == "DW"
    assert home["last_10"]["points"] == 4
    assert home["last_10"]["avg_goals_for"] == 1.0
    assert result["team_statistics"]["home"]["fixtures"]["played"] == {"total": 2, "home": 2, "away": 0}
    assert result["team_statistics"]["home"]["goals"]["for"]["average"]["home"] == 1.0
    assert len(result["head_to_head"]) == 1
    assert result["head_to_head"][0]["home_goals"] == 2
    assert result["standings"][0]["team"] == "Home FC"
    assert result["standings"][0]["goal_difference"] == 1
    assert "ricostruita" in result["standings_methodology"].lower()
