from datetime import date

from app.collectors.football_data_provider import FootballDataProvider


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_provider_reports_empty_day_and_requested_competitions(monkeypatch):
    captured = {}

    def fake_get(url, *, params, headers, timeout):
        captured.update(url=url, params=params, headers=headers, timeout=timeout)
        return FakeResponse({"matches": [], "resultSet": {"count": 0}})

    monkeypatch.setattr("app.collectors.football_data_provider.httpx.get", fake_get)
    provider = FootballDataProvider("token", "SA,PL")
    result = provider.get_matches(date(2026, 12, 12))

    assert result["items"] == []
    assert result["diagnostics"] == {
        "requested_date": "2026-12-12",
        "competitions_requested": ["SA", "PL"],
        "upstream_match_count": 0,
        "normalized_match_count": 0,
        "records_skipped": 0,
    }
    assert captured["params"] == {
        "dateFrom": "2026-12-12",
        "dateTo": "2026-12-12",
        "competitions": "SA,PL",
    }
    assert captured["headers"]["X-Auth-Token"] == "token"


def test_provider_skips_malformed_records_and_keeps_utc_offset(monkeypatch):
    payload = {
        "matches": [
            {
                "id": 42,
                "utcDate": "2026-12-12T19:45:00Z",
                "status": "SCHEDULED",
                "homeTeam": {"name": "Roma"},
                "awayTeam": {"name": "Lazio"},
                "competition": {"name": "Serie A"},
                "season": {"startDate": "2026-08-01"},
            },
            {"id": 43, "utcDate": "not-a-date", "homeTeam": {"name": "A"}, "awayTeam": {"name": "B"}},
            {"id": 44, "homeTeam": {"name": "C"}, "awayTeam": {"name": "D"}},
        ],
        "resultSet": {"count": 3},
    }
    monkeypatch.setattr(
        "app.collectors.football_data_provider.httpx.get",
        lambda *args, **kwargs: FakeResponse(payload),
    )
    result = FootballDataProvider("token", "SA").get_matches(date(2026, 12, 12))

    assert len(result["items"]) == 1
    assert result["items"][0]["kickoff"].isoformat() == "2026-12-12T19:45:00+00:00"
    assert result["diagnostics"]["upstream_match_count"] == 3
    assert result["diagnostics"]["normalized_match_count"] == 1
    assert result["diagnostics"]["records_skipped"] == 2
