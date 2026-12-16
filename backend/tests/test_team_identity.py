from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
import pytest

from app.database.models import Base
from app.api.team_identity import (
    TeamIdentityCreate, TeamAliasCreate, create_team_identity,
    create_team_alias, resolve_team_name, list_team_identities,
)


def test_team_identity_normalizes_case_and_punctuation_for_verified_alias():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        created = create_team_identity(TeamIdentityCreate(
            competition="SA", canonical_name="Internazionale", country="Italy"
        ), db)
        team_id = created["team"]["id"]
        alias = create_team_alias(TeamAliasCreate(
            team_identity_id=team_id,
            alias_name="Internazionale Milano",
            source_name="Official competition feed",
            verification_note="Cross-checked against the official club identity.",
        ), db)
        resolved = resolve_team_name("sa", "INTERNAZIONALE-MILANO", db)
        assert resolved["resolved"] is True
        assert resolved["match_type"] == "verified_alias"
        assert resolved["team"]["id"] == team_id
        assert alias["alias"]["id"] > 0
        assert resolve_team_name("SA", "Inter", db)["resolved"] is False
        assert list_team_identities("SA", db)["count"] == 1
    engine.dispose()


def test_team_identity_rejects_duplicate_canonical_and_alias_collisions():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        create_team_identity(TeamIdentityCreate(competition="SA", canonical_name="AC Milan"), db)
        with pytest.raises(HTTPException) as duplicate:
            create_team_identity(TeamIdentityCreate(competition="SA", canonical_name="A.C. Milan"), db)
        assert duplicate.value.status_code == 409
        inter = create_team_identity(TeamIdentityCreate(competition="SA", canonical_name="Inter"), db)
        juventus = create_team_identity(TeamIdentityCreate(competition="SA", canonical_name="Juventus"), db)
        with pytest.raises(HTTPException) as collision:
            create_team_alias(TeamAliasCreate(
                team_identity_id=juventus["team"]["id"], alias_name="Inter",
                source_name="Manual review", verification_note="This is a verified but conflicting alias.",
            ), db)
        assert collision.value.status_code == 409
        with pytest.raises(HTTPException) as redundant:
            create_team_alias(TeamAliasCreate(
                team_identity_id=inter["team"]["id"], alias_name="I.N.T.E.R",
                source_name="Manual review", verification_note="Redundant normalized canonical name.",
            ), db)
        assert redundant.value.status_code == 409
    engine.dispose()


def test_team_identity_requires_supported_competition_and_existing_target():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        with pytest.raises(HTTPException) as competition:
            create_team_identity(TeamIdentityCreate(competition="MLS", canonical_name="Team Example"), db)
        assert competition.value.status_code == 422
        with pytest.raises(HTTPException) as missing:
            create_team_alias(TeamAliasCreate(
                team_identity_id=999, alias_name="Unknown FC", source_name="Source",
                verification_note="Manually reviewed alias for a missing team.",
            ), db)
        assert missing.value.status_code == 404
    engine.dispose()


def test_team_identity_normalizes_unicode_accents_without_fuzzy_matching():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        created = create_team_identity(TeamIdentityCreate(
            competition="PD", canonical_name="Atlético Madrid", country="Spain"
        ), db)
        create_team_alias(TeamAliasCreate(
            team_identity_id=created["team"]["id"],
            alias_name="Atletico de Madrid",
            source_name="Official competition feed",
            verification_note="Verified against the official competition participant list.",
        ), db)

        resolved = resolve_team_name("PD", "ATLÉTICO-DE-MADRID", db)
        assert resolved["resolved"] is True
        assert resolved["match_type"] == "verified_alias"
        assert resolved["team"]["canonical_name"] == "Atlético Madrid"
        assert resolve_team_name("PD", "Atletico Madrid CF", db)["resolved"] is False
    engine.dispose()
