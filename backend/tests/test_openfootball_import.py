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



def test_top_five_archive_imports_completed_results_and_is_idempotent(monkeypatch):
    import asyncio
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api import historical
    from app.database.models import Base, HistoricalMatch

    payload = b'{"matches":[{"date":"2026-08-15","team1":"Home FC","team2":"Away FC","score":{"ft":[2,1]}},{"date":"2026-08-22","team1":"Next Home","team2":"Next Away"}]}'
    requested = []

    class FakeResponse:
        status_code = 200
        content = payload
        text = payload.decode("utf-8")

    class FakeClient:
        async def __aenter__(self):
            return self
        async def __aexit__(self, *args):
            return False
        async def get(self, url):
            requested.append(url)
            return FakeResponse()

    monkeypatch.setattr(historical.httpx, "AsyncClient", lambda **kwargs: FakeClient())
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as db:
        first = asyncio.run(historical.sync_openfootball_top_five_archive(
            start_year=2026, end_year=2026, db=db
        ))
        assert first["datasets_requested"] == 5
        assert first["datasets_imported"] == 5
        assert first["total_valid_rows"] == 5
        assert first["total_inserted"] == 5
        assert first["total_unplayed_fixtures_skipped"] == 5
        assert {row.competition for row in db.query(HistoricalMatch).all()} == {"SA", "PL", "BL1", "PD", "FL1"}
        assert any("/2026-27/it.1.json" in url for url in requested)
        assert any("/2026-27/en.1.json" in url for url in requested)
        assert any("/2026-27/de.1.json" in url for url in requested)
        assert any("/2026-27/es.1.json" in url for url in requested)
        assert any("/2026-27/fr.1.json" in url for url in requested)

        second = asyncio.run(historical.sync_openfootball_top_five_archive(
            start_year=2026, end_year=2026, db=db
        ))
        assert second["total_inserted"] == 0
        assert second["total_duplicates"] == 5
        assert db.query(HistoricalMatch).count() == 5

    engine.dispose()


def test_top_five_archive_rejects_end_year_before_start_year():
    import asyncio
    import pytest
    from fastapi import HTTPException
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.api.historical import sync_openfootball_top_five_archive
    from app.database.models import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(sync_openfootball_top_five_archive(
                start_year=2026, end_year=2025, db=db
            ))
        assert exc.value.status_code == 422
    engine.dispose()
