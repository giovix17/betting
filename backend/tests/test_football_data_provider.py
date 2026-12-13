from datetime import date

from app.collectors.football_data_provider import FootballDataProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_provider_reports_empty_date_range_and_requested_competitions(monkeypatch):
    captured = {}

    def fake_get(url, *, params, headers, timeout):
        captured.update(url=url, params=params, headers=headers, timeout=timeout)
        return FakeResponse({"matches": [], "resultSet": {"count": 0}})

    monkeypatch.setattr("app.collectors.football_data_provider.httpx.get", fake_get)
    provider = FootballDataProvider("token", "SA,PL")
    result = provider.get_matches(date(2026, 12, 12), date(2026, 12, 18))

    assert result["items"] == []
    assert result["diagnostics"] == {
        "requested_date": "2026-12-12",
        "requested_date_to": "2026-12-18",
        "competitions_requested": ["PL", "SA"],
        "competition_filter": "client-side allowlist: top five European domestic leagues only",
        "upstream_match_count": 0,
        "eligible_competition_match_count": 0,
        "normalized_match_count": 0,
        "records_skipped": 0,
    }
    assert captured["params"] == {
        "dateFrom": "2026-12-12",
        "dateTo": "2026-12-18",
    }
    assert captured["headers"]["X-Auth-Token"] == "token"


def test_provider_sorts_matches_and_keeps_utc_offset(monkeypatch):
    payload = {
        "matches": [
            {
                "id": 43, "utcDate": "2026-12-13T21:00:00Z", "status": "SCHEDULED",
                "homeTeam": {"name": "Lazio"}, "awayTeam": {"name": "Milan"},
                "competition": {"name": "Serie A", "code": "SA"},
                "season": {"startDate": "2026-08-01"},
            },
            {
                "id": 42, "utcDate": "2026-12-12T19:45:00Z", "status": "SCHEDULED",
                "homeTeam": {"name": "Roma"}, "awayTeam": {"name": "Inter"},
                "competition": {"name": "Serie A", "code": "SA"},
                "season": {"startDate": "2026-08-01"},
                "score": {"fullTime": {"home": None, "away": None}},
            },
            {"id": 44, "utcDate": "not-a-date", "homeTeam": {"name": "A"}, "awayTeam": {"name": "B"}},
            {"id": 45, "homeTeam": {"name": "C"}, "awayTeam": {"name": "D"}},
        ],
        "resultSet": {"count": 4},
    }
    monkeypatch.setattr(
        "app.collectors.football_data_provider.httpx.get",
        lambda *args, **kwargs: FakeResponse(payload),
    )
    result = FootballDataProvider("token", "SA").get_matches(date(2026, 12, 12), date(2026, 12, 18))

    assert len(result["items"]) == 2
    assert [item["id"] for item in result["items"]] == [42, 43]
    assert result["items"][0]["kickoff"].isoformat() == "2026-12-12T19:45:00+00:00"
    assert result["items"][0]["competition_code"] == "SA"
    assert result["diagnostics"]["records_skipped"] == 2


def test_provider_rejects_ranges_over_fifteen_days():
    import pytest
    with pytest.raises(ValueError):
        FootballDataProvider("token").get_matches(date(2026, 12, 1), date(2026, 12, 17))



def test_provider_normalizes_standings_and_form(monkeypatch):
    payload = {
        "competition": {"name": "Serie A", "code": "SA"},
        "season": {"startDate": "2026-08-01", "currentMatchday": 15},
        "standings": [{
            "type": "TOTAL",
            "table": [{
                "position": 1,
                "team": {"id": 100, "name": "Inter"},
                "playedGames": 15,
                "won": 12,
                "draw": 2,
                "lost": 1,
                "points": 38,
                "goalsFor": 34,
                "goalsAgainst": 10,
                "goalDifference": 24,
                "form": "W,W,D,W,W",
            }],
        }],
    }
    monkeypatch.setattr(
        "app.collectors.football_data_provider.httpx.get",
        lambda *args, **kwargs: FakeResponse(payload),
    )
    result = FootballDataProvider("token").get_standings("SA")
    assert result["competition"] == "Serie A"
    assert result["table"][0]["team"] == "Inter"
    assert result["table"][0]["team_id"] == 100
    assert result["table"][0]["form"] == "W,W,D,W,W"
    assert result["table"][0]["points"] == 38


def test_provider_filters_out_competitions_outside_top_five_allowlist(monkeypatch):
    payload = {"matches": [
        {
            "id": 101, "utcDate": "2026-12-13T19:00:00Z", "status": "SCHEDULED",
            "homeTeam": {"name": "Inter"}, "awayTeam": {"name": "Milan"},
            "competition": {"name": "Serie A", "code": "SA"},
            "season": {"startDate": "2026-08-01"},
        },
        {
            "id": 102, "utcDate": "2026-12-13T20:00:00Z", "status": "SCHEDULED",
            "homeTeam": {"name": "Celtic"}, "awayTeam": {"name": "Rangers"},
            "competition": {"name": "Scottish Premiership", "code": "SC"},
            "season": {"startDate": "2026-08-01"},
        },
        {
            "id": 103, "utcDate": "2026-12-13T21:00:00Z", "status": "SCHEDULED",
            "homeTeam": {"name": "Real Madrid"}, "awayTeam": {"name": "Barcelona"},
            "competition": {"name": "Champions League", "code": "CL"},
            "season": {"startDate": "2026-08-01"},
        },
    ]}
    monkeypatch.setattr(
        "app.collectors.football_data_provider.httpx.get",
        lambda *args, **kwargs: FakeResponse(payload),
    )

    result = FootballDataProvider("token", "SA,PL,BL1,PD,FL1").get_matches(date(2026, 12, 13))

    assert [item["id"] for item in result["items"]] == [101]
    assert result["diagnostics"]["upstream_match_count"] == 3
    assert result["diagnostics"]["eligible_competition_match_count"] == 1
    assert result["diagnostics"]["records_skipped"] == 2


def test_provider_rejects_standings_for_a_different_competition(monkeypatch):
    import pytest

    payload = {
        "competition": {"name": "Premier League", "code": "PL"},
        "standings": [],
    }
    monkeypatch.setattr(
        "app.collectors.football_data_provider.httpx.get",
        lambda *args, **kwargs: FakeResponse(payload),
    )
    with pytest.raises(ValueError, match="invece di SA"):
        FootballDataProvider("token").get_standings("SA")


def test_provider_fetches_recent_finished_team_matches_and_filters_competition(monkeypatch):
    from datetime import datetime, timezone

    captured = {}
    payload = {"matches": [
        {
            "utcDate": "2026-12-10T19:45:00Z", "status": "FINISHED",
            "competition": {"code": "SA"},
            "homeTeam": {"id": 100, "name": "Inter"}, "awayTeam": {"id": 101, "name": "Milan"},
            "score": {"fullTime": {"home": 2, "away": 1}},
        },
        {
            "utcDate": "2026-12-08T19:45:00Z", "status": "FINISHED",
            "competition": {"code": "CL"},
            "homeTeam": {"id": 102, "name": "Bayern"}, "awayTeam": {"id": 100, "name": "Inter"},
            "score": {"fullTime": {"home": 0, "away": 1}},
        },
        {
            "utcDate": "2026-12-13T20:00:00Z", "status": "FINISHED",
            "competition": {"code": "SA"},
            "homeTeam": {"id": 100, "name": "Inter"}, "awayTeam": {"id": 103, "name": "Lazio"},
            "score": {"fullTime": {"home": 3, "away": 0}},
        },
    ]}

    def fake_get(url, *, params, headers, timeout):
        captured.update(url=url, params=params, headers=headers)
        return FakeResponse(payload)

    monkeypatch.setattr("app.collectors.football_data_provider.httpx.get", fake_get)
    before = datetime(2026, 12, 13, 19, 0, tzinfo=timezone.utc)
    rows = FootballDataProvider("token").get_team_recent_matches(
        100, before=before, competition_code="SA"
    )

    assert captured["url"].endswith("/teams/100/matches")
    assert captured["params"]["status"] == "FINISHED"
    assert captured["headers"]["X-Auth-Token"] == "token"
    assert len(rows) == 1
    assert rows[0]["result"] == "W"
    assert rows[0]["goals_for"] == 2
    assert rows[0]["goals_against"] == 1
