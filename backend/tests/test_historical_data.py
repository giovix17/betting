import pytest

from app.collectors.historical_data import match_fingerprint, parse_results_csv


def test_parse_standard_football_data_csv():
    csv_text = (
        "Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\n"
        "I1,01/08/25,Inter,Juventus,2,1\n"
        "I1,08/08/25,Milan,Roma,0,0\n"
    )
    rows, errors = parse_results_csv(csv_text)
    assert errors == []
    assert len(rows) == 2
    assert rows[0]["home_team"] == "Inter"
    assert rows[0]["home_goals"] == 2
    assert rows[0]["date"].date().isoformat() == "2025-08-01"


def test_parser_reports_invalid_rows_without_inventing_values():
    csv_text = (
        "Date,HomeTeam,AwayTeam,FTHG,FTAG\n"
        "01/08/25,Inter,Juventus,2,1\n"
        "bad-date,Milan,Roma,0,0\n"
        "02/08/25,Napoli,Lazio,,1\n"
    )
    rows, errors = parse_results_csv(csv_text)
    assert len(rows) == 1
    assert [item["line"] for item in errors] == [3, 4]


def test_parser_rejects_missing_required_columns():
    with pytest.raises(ValueError, match="missing required columns"):
        parse_results_csv("Date,HomeTeam,AwayTeam\n01/08/25,Inter,Juventus\n")


def test_match_fingerprint_is_stable_and_competition_scoped():
    rows, _ = parse_results_csv(
        "Date,HomeTeam,AwayTeam,FTHG,FTAG\n01/08/25,Inter,Juventus,2,1\n"
    )
    first = match_fingerprint("SA", "2025-2026", rows[0])
    assert first == match_fingerprint("sa", "2025-2026", rows[0])
    assert first != match_fingerprint("PL", "2025-2026", rows[0])


def test_historical_import_deduplicates_inside_batch_and_against_database():
    from datetime import datetime
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.historical import _persist_historical_rows
    from app.database.models import Base, HistoricalMatch

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    row = {
        "date": datetime(2025, 8, 1),
        "home_team": "Inter",
        "away_team": "Juventus",
        "home_goals": 2,
        "away_goals": 1,
    }
    with Session(engine) as db:
        inserted, duplicates = _persist_historical_rows(
            db, "SA", "2025-2026", [row, dict(row), {**row, "home_team": "INTER"}], "test-import"
        )
        assert (inserted, duplicates) == (1, 2)
        db.commit()
        inserted_again, duplicates_again = _persist_historical_rows(
            db, "SA", "2025-2026", [row], "second-import"
        )
        assert (inserted_again, duplicates_again) == (0, 1)
        db.commit()
        assert db.query(HistoricalMatch).count() == 1
    engine.dispose()


def test_large_historical_import_deduplicates_across_query_chunks():
    from datetime import datetime, timedelta
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.historical import _persist_historical_rows
    from app.database.models import Base, HistoricalMatch

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    rows = [{
        "date": datetime(2025, 1, 1) + timedelta(days=index),
        "home_team": f"Home {index}",
        "away_team": f"Away {index}",
        "home_goals": index % 4,
        "away_goals": (index + 1) % 4,
    } for index in range(501)]
    with Session(engine) as db:
        inserted, duplicates = _persist_historical_rows(db, "SA", "2024-2025", rows[:500], "seed")
        assert (inserted, duplicates) == (500, 0)
        db.commit()
        inserted, duplicates = _persist_historical_rows(db, "SA", "2024-2025", rows, "large-import")
        assert (inserted, duplicates) == (1, 500)
        db.commit()
        assert db.query(HistoricalMatch).count() == 501
    engine.dispose()

def test_parser_rejects_duplicate_or_ambiguous_headers():
    csv_text = (
        "Date,HomeTeam, homeTeam ,AwayTeam,FTHG,FTAG\\n"
        "01/08/25,Inter,Inter,Juventus,2,1\\n"
    )
    with pytest.raises(ValueError, match="duplicate or ambiguous columns"):
        parse_results_csv(csv_text)


def test_parser_reports_rows_with_extra_columns():
    csv_text = (
        "Date,HomeTeam,AwayTeam,FTHG,FTAG\\n"
        "01/08/25,Inter,Juventus,2,1,unexpected\\n"
        "02/08/25,Milan,Roma,0,0\\n"
    )
    rows, errors = parse_results_csv(csv_text)
    assert len(rows) == 1
    assert rows[0]["home_team"] == "Milan"
    assert errors == [{"line": 2, "error": "row contains more values than the header"}]
