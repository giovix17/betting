from datetime import date, datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.matches import _cached_calendar_fallback
from app.database.models import Base, Match


def test_calendar_fallback_returns_only_persisted_fixtures_and_marks_them_stale():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            Match(id=101, competition="Serie A", season="2026", kickoff=datetime(2026, 12, 14, 19, 45),
                  home_team="Roma", away_team="Milan", status="scheduled"),
            Match(id=102, competition="Serie A", season="2026", kickoff=datetime(2026, 12, 20, 19, 45),
                  home_team="Inter", away_team="Juventus", status="scheduled"),
            Match(id=103, competition="Serie A", season="2026", kickoff=datetime(2026, 12, 22, 19, 45),
                  home_team="Napoli", away_team="Lazio", status="scheduled"),
        ])
        db.commit()

        result = _cached_calendar_fallback(db, date(2026, 12, 14), date(2026, 12, 20), "HTTP 400")

        assert result["data_mode"] == "STALE_CACHE"
        assert result["is_stale"] is True
        assert result["upstream_error"] == "HTTP 400"
        assert [item["id"] for item in result["items"]] == [101, 102]
        assert all(item["is_stale"] for item in result["items"])
        assert "obsoleta" in result["warning"]
    engine.dispose()


def test_calendar_fallback_returns_none_when_no_local_fixtures_exist():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        result = _cached_calendar_fallback(db, date(2026, 12, 14), date(2026, 12, 20), "HTTP 400")
        assert result is None
    engine.dispose()


def test_deduplicate_fixtures_removes_duplicate_provider_ids_and_same_fixture_aliases():
    from app.api.matches import _deduplicate_fixtures

    kickoff = datetime(2026, 12, 14, 19, 45)
    rows = [
        {"id": 101, "competition": "Serie A", "kickoff": kickoff, "home_team": "Roma", "away_team": "Milan"},
        {"id": 101, "competition": "Serie A", "kickoff": kickoff, "home_team": "Roma", "away_team": "Milan"},
        {"id": 202, "competition": "Serie A", "kickoff": kickoff, "home_team": "roma", "away_team": "Milan"},
        {"id": 303, "competition": "Serie A", "kickoff": kickoff, "home_team": "Inter", "away_team": "Juventus"},
        {"id": None, "competition": "Serie A", "kickoff": kickoff, "home_team": "Napoli", "away_team": "Lazio"},
    ]

    unique, quality = _deduplicate_fixtures(rows)

    assert [row["id"] for row in unique] == [101, 303]
    assert quality == {
        "received": 5,
        "unique": 2,
        "duplicate_provider_ids_removed": 1,
        "duplicate_fixture_keys_removed": 1,
        "invalid_identity_removed": 1,
    }


def test_fixture_identity_requires_complete_event_identity():
    from app.api.matches import _fixture_identity

    assert _fixture_identity({"id": 1, "competition": "Serie A", "kickoff": None, "home_team": "Roma", "away_team": "Milan"}) is None


def test_persist_matches_reuses_existing_database_identity_when_provider_id_changes():
    from app.api.matches import _persist_matches

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    kickoff = datetime(2026, 12, 14, 19, 45)
    with Session(engine) as db:
        db.add(Match(
            id=101, competition="Serie A", season="2026", kickoff=kickoff,
            home_team="Roma", away_team="Milan", status="scheduled",
        ))
        db.commit()

        result = _persist_matches(db, [{
            "id": 202, "competition": "Serie A", "season": "2026",
            "kickoff": kickoff, "home_team": "roma", "away_team": "Milan",
            "status": "scheduled",
        }])

        assert result[0]["id"] == 101
        assert db.query(Match).count() == 1
    engine.dispose()


def test_fixture_identity_normalizes_timezone_to_same_utc_instant():
    from datetime import datetime, timezone, timedelta
    from app.api.matches import _fixture_identity

    utc = _fixture_identity({
        "id": 1, "competition": "Serie A",
        "kickoff": datetime(2026, 12, 16, 19, 45, tzinfo=timezone.utc),
        "home_team": "Roma", "away_team": "Milan",
    })
    local_offset = _fixture_identity({
        "id": 2, "competition": "Serie A",
        "kickoff": datetime(2026, 12, 16, 20, 45, tzinfo=timezone(timedelta(hours=1))),
        "home_team": "Roma", "away_team": "Milan",
    })
    assert utc == local_offset


def test_fixture_identity_does_not_collapse_different_absolute_kickoffs():
    from datetime import datetime, timezone, timedelta
    from app.api.matches import _fixture_identity

    utc = _fixture_identity({
        "id": 1, "competition": "Serie A",
        "kickoff": datetime(2026, 12, 16, 19, 45, tzinfo=timezone.utc),
        "home_team": "Roma", "away_team": "Milan",
    })
    shifted = _fixture_identity({
        "id": 2, "competition": "Serie A",
        "kickoff": datetime(2026, 12, 16, 19, 45, tzinfo=timezone(timedelta(hours=1))),
        "home_team": "Roma", "away_team": "Milan",
    })
    assert utc != shifted


def test_persist_matches_keeps_provider_and_source_timestamp():
    from datetime import datetime, timezone, timedelta
    from app.api.matches import _persist_matches

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        _persist_matches(db, [{
            "id": 700, "competition": "Serie A", "season": "2026",
            "kickoff": datetime(2026, 12, 16, 20, 45, tzinfo=timezone(timedelta(hours=1))),
            "home_team": "Roma", "away_team": "Milan", "status": "scheduled",
            "source": "football-data.org",
            "source_updated_at": "2026-12-16T18:00:00+00:00",
        }])
        row = db.get(Match, 700)
        assert row.source == "football-data.org"
        assert row.source_updated_at == datetime(2026, 12, 16, 18, 0)
        assert row.kickoff == datetime(2026, 12, 16, 19, 45)
    engine.dispose()


def test_calendar_fallback_preserves_fixture_source_and_last_update():
    from datetime import date, datetime
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(Match(
            id=801, competition="Serie A", season="2026",
            kickoff=datetime(2026, 12, 16, 19, 45), home_team="Roma", away_team="Milan",
            status="scheduled", source="football-data.org",
            source_updated_at=datetime(2026, 12, 16, 10, 0),
        ))
        db.commit()
        result = _cached_calendar_fallback(db, date(2026, 12, 16), date(2026, 12, 16), "upstream unavailable")
        assert result["items"][0]["source"] == "football-data.org"
        assert result["items"][0]["source_updated_at"] == "2026-12-16T10:00:00Z"
        assert result["latest_source_updated_at"] == "2026-12-16T10:00:00Z"
    engine.dispose()
