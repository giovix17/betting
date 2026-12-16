from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database.models import Base, HistoricalMatch
from app.api.historical_manifest import audit_against_fixture_manifest


def _payload(fixtures):
    return {
        "competition": "SA",
        "season": "2024-2025",
        "provenance": {
            "source_name": "Official competition calendar",
            "source_url": "https://example.test/fixtures",
            "license": "Internal review",
            "retrieved_at": "2026-12-16T10:00:00Z",
            "version": "2026-12-16",
        },
        "fixtures": fixtures,
    }


def test_manifest_audit_identifies_missing_unexpected_duplicates_and_score_conflicts():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([
            HistoricalMatch(
                fingerprint="a" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="Inter", away_team="Juventus",
                home_goals=2, away_goals=1, source="dataset-a",
            ),
            HistoricalMatch(
                fingerprint="b" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 17), home_team="Inter", away_team="Juventus",
                home_goals=2, away_goals=1, source="dataset-b",
            ),
            HistoricalMatch(
                fingerprint="c" * 64, competition="SA", season="2024-2025",
                match_date=datetime(2024, 8, 24), home_team="Milan", away_team="Roma",
                home_goals=0, away_goals=0, source="dataset-a",
            ),
        ])
        db.commit()
        result = audit_against_fixture_manifest(_payload([
            {"date": "2024-08-17", "home_team": "Inter", "away_team": "Juventus", "home_goals": 1, "away_goals": 0},
            {"date": "2024-08-31", "home_team": "Napoli", "away_team": "Lazio"},
        ]), db)
        assert result["manifest_fixtures"] == 2
        assert result["matched_fixture_identities"] == 1
        assert result["missing_fixtures"]["count"] == 1
        assert result["unexpected_observed_fixtures"]["count"] == 1
        assert result["duplicate_observed_fixtures"]["count"] == 1
        assert result["score_conflicts"]["count"] == 2
        assert result["identity_coverage_percent"] == 50.0
        assert "Read-only" in result["policy"]
    engine.dispose()


def test_manifest_audit_rejects_missing_provenance_and_duplicate_manifest_fixtures():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        payload = _payload([
            {"date": "2024-08-17", "home_team": "Inter", "away_team": "Juventus"},
            {"date": "2024-08-17", "home_team": "INTER", "away_team": "Juventus"},
        ])
        with pytest.raises(HTTPException) as duplicate:
            audit_against_fixture_manifest(payload, db)
        assert duplicate.value.status_code == 422

        payload = _payload([])
        payload["provenance"] = {}
        with pytest.raises(HTTPException) as provenance:
            audit_against_fixture_manifest(payload, db)
        assert provenance.value.status_code == 422
    engine.dispose()


def test_manifest_audit_rejects_invalid_dates_scores_and_identical_teams():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for fixture in [
            {"date": "17/08/2024", "home_team": "Inter", "away_team": "Juventus"},
            {"date": "2024-08-17", "home_team": "Inter", "away_team": "Inter"},
            {"date": "2024-08-17", "home_team": "Inter", "away_team": "Juventus", "home_goals": -1, "away_goals": 0},
        ]:
            with pytest.raises(HTTPException) as error:
                audit_against_fixture_manifest(_payload([fixture]), db)
            assert error.value.status_code == 422
    engine.dispose()


def test_manifest_audit_uses_only_manually_verified_team_aliases():
    from app.api.team_identity import TeamIdentityCreate, TeamAliasCreate, create_team_identity, create_team_alias

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        team = create_team_identity(TeamIdentityCreate(
            competition="SA", canonical_name="Internazionale Milano"
        ), db)["team"]
        create_team_alias(TeamAliasCreate(
            team_identity_id=team["id"],
            alias_name="Inter",
            source_name="Verified club registry",
            verification_note="Manually cross-checked against the club's official identity.",
        ), db)
        db.add(HistoricalMatch(
            fingerprint="d" * 64, competition="SA", season="2024-2025",
            match_date=datetime(2024, 8, 17), home_team="Inter", away_team="Juventus",
            home_goals=2, away_goals=1, source="dataset-a",
        ))
        db.commit()
        result = audit_against_fixture_manifest(_payload([
            {"date": "2024-08-17", "home_team": "Internazionale Milano", "away_team": "Juventus", "home_goals": 2, "away_goals": 1},
        ]), db)
        assert result["matched_fixture_identities"] == 1
        assert result["missing_fixtures"]["count"] == 0
        assert result["unexpected_observed_fixtures"]["count"] == 0
    engine.dispose()
