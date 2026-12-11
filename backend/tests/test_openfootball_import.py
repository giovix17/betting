from app.collectors.historical_data import parse_openfootball_json


def test_openfootball_json_imports_completed_results_and_skips_fixtures():
    payload = """{
      "name": "Italian Serie A 2025/26",
      "matches": [
        {"date": "2025-08-23", "team1": "Inter", "team2": "Milan", "score": {"ft": [2, 1]}},
        {"date": "2025-08-24", "team1": "Roma", "team2": "Lazio", "score": [0, 0]},
        {"date": "2026-02-01", "team1": "Napoli", "team2": "Juventus"}
      ]
    }"""
    rows, errors, skipped = parse_openfootball_json(payload)
    assert errors == []
    assert len(rows) == 2
    assert skipped == 1
    assert rows[0]["home_goals"] == 2
    assert rows[1]["home_goals"] == 0
    assert rows[1]["away_goals"] == 0


def test_openfootball_json_reports_invalid_completed_rows():
    payload = """{
      "matches": [
        {"date": "bad-date", "team1": "Inter", "team2": "Milan", "score": {"ft": [2, 1]}},
        {"date": "2025-08-24", "team1": "Roma", "team2": "Roma", "score": {"ft": [0, 0]}}
      ]
    }"""
    rows, errors, skipped = parse_openfootball_json(payload)
    assert rows == []
    assert skipped == 0
    assert len(errors) == 2


def test_openfootball_json_rejects_unexpected_root():
    try:
        parse_openfootball_json('{"fixtures": []}')
    except ValueError as exc:
        assert "matches array" in str(exc)
    else:
        raise AssertionError("invalid root should be rejected")



def test_openfootball_season_folder_normalizes_long_and_short_labels():
    from app.api.historical import _openfootball_season_folder

    assert _openfootball_season_folder("2025-2026") == "2025-26"
    assert _openfootball_season_folder("2025-26") == "2025-26"


def test_openfootball_season_folder_rejects_invalid_ranges():
    import pytest
    from fastapi import HTTPException
    from app.api.historical import _openfootball_season_folder

    with pytest.raises(HTTPException) as exc:
        _openfootball_season_folder("2025-2027")
    assert exc.value.status_code == 422
