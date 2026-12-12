from datetime import datetime, timezone

from app.collectors.api_football_provider import ApiFootballProvider


def test_team_name_aliases_normalize_common_italian_club_names():
    assert ApiFootballProvider._norm("Internazionale Milano") == "inter"
    assert ApiFootballProvider._norm("Inter") == "inter"
    assert ApiFootballProvider._norm("Juventus FC") == "juventus"
    assert ApiFootballProvider._norm("AC Milan") == "milan"


def test_optional_normalizes_object_response_to_single_item(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: {"response": {"team": {"name": "Roma"}}})

    rows, error = provider._optional("teams/statistics", {"team": 1})

    assert rows == [{"team": {"name": "Roma"}}]
    assert error is None


def test_find_fixture_requires_exact_home_away_pair(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    kickoff = datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc)
    payload = {
        "response": [{
            "fixture": {"id": 123, "date": "2026-12-12T20:00:00+01:00"},
            "teams": {"home": {"name": "Inter"}, "away": {"name": "Juventus"}},
        }, {
            "fixture": {"id": 456, "date": "2026-12-12T21:00:00+01:00"},
            "teams": {"home": {"name": "Juventus"}, "away": {"name": "Inter"}},
        }]
    }
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: payload)

    found = provider._find_fixture({
        "kickoff": kickoff,
        "home_team": "Internazionale Milano",
        "away_team": "Juventus FC",
    })

    assert found["fixture"]["id"] == 123


def test_find_fixture_does_not_guess_reversed_teams(monkeypatch):
    provider = ApiFootballProvider("not-a-real-key")
    monkeypatch.setattr(provider, "_get", lambda endpoint, params: {
        "response": [{
            "fixture": {"id": 456, "date": "2026-12-12T20:00:00+01:00"},
            "teams": {"home": {"name": "Juventus"}, "away": {"name": "Inter"}},
        }]
    })

    try:
        provider._find_fixture({
            "kickoff": datetime(2026, 12, 12, 19, 0, tzinfo=timezone.utc),
            "home_team": "Inter",
            "away_team": "Juventus",
        })
    except LookupError as exc:
        assert "corrispondenza esatta" in str(exc)
    else:
        raise AssertionError("A reversed fixture must not be matched")
