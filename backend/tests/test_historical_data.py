import pytest

from app.collectors.historical_data import match_fingerprint, parse_results_csv


def test_parse_standard_football_data_csv():
    csv_text = (
        "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\\n"
        "I1,01/08/25,Inter,Juventus,2,1\\n"
        "I1,08/08/25,Milan,Roma,0,0\\n"
    )
    rows, errors = parse_results_csv(csv_text)
    assert errors == []
    assert len(rows) == 2
    assert rows[0]["home_team"] == "Inter"
    assert rows[0]["home_goals"] == 2
    assert rows[0]["date"].date().isoformat() == "2025-08-01"


def test_parser_reports_invalid_rows_without_inventing_values():
    csv_text = (
        "Date,HomeTeam,AwayTeam,FTHG,FTAG\\n"
        "01/08/25,Inter,Juventus,2,1\\n"
        "bad-date,Milan,Roma,0,0\\n"
        "02/08/25,Napoli,Lazio,,1\\n"
    )
    rows, errors = parse_results_csv(csv_text)
    assert len(rows) == 1
    assert [item["line"] for item in errors] == [3, 4]


def test_parser_rejects_missing_required_columns():
    with pytest.raises(ValueError, match="missing required columns"):
        parse_results_csv("Date,HomeTeam,AwayTeam\\n01/08/25,Inter,Juventus\\n")


def test_match_fingerprint_is_stable_and_competition_scoped():
    rows, _ = parse_results_csv(
        "Date,HomeTeam,AwayTeam,FTHG,FTAG\\n01/08/25,Inter,Juventus,2,1\\n"
    )
    first = match_fingerprint("SA", "2025-2026", rows[0])
    assert first == match_fingerprint("sa", "2025-2026", rows[0])
    assert first != match_fingerprint("PL", "2025-2026", rows[0])
