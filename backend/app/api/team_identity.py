"""Manual, auditable canonical team identity and alias registry.

No fuzzy matching or automatic alias creation is performed. Every alias is
explicitly reviewed and carries its source and verification note.
"""
import re
import unicodedata
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import TeamIdentity, TeamAlias

router = APIRouter()
COMPETITIONS = {"SA", "PL", "BL1", "PD", "FL1"}


def normalize_team_name(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.strip())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _competition(value: str) -> str:
    normalized = value.strip().upper()
    if normalized not in COMPETITIONS:
        raise HTTPException(status_code=422, detail="competition must be one of SA, PL, BL1, PD, FL1")
    return normalized


class TeamIdentityCreate(BaseModel):
    competition: str = Field(min_length=2, max_length=8)
    canonical_name: str = Field(min_length=2, max_length=120)
    country: str | None = Field(default=None, max_length=80)


class TeamAliasCreate(BaseModel):
    team_identity_id: int = Field(gt=0)
    alias_name: str = Field(min_length=2, max_length=120)
    source_name: str = Field(min_length=2, max_length=120)
    verification_note: str = Field(min_length=10, max_length=500)


def _serialize_team(team: TeamIdentity, aliases: list[TeamAlias] | None = None):
    return {
        "id": team.id,
        "competition": team.competition,
        "canonical_name": team.canonical_name,
        "country": team.country,
        "created_at": team.created_at.isoformat() if team.created_at else None,
        "updated_at": team.updated_at.isoformat() if team.updated_at else None,
        "aliases": [
            {
                "id": alias.id,
                "alias_name": alias.alias_name,
                "source_name": alias.source_name,
                "verification_note": alias.verification_note,
                "verified_at": alias.verified_at.isoformat() if alias.verified_at else None,
            }
            for alias in aliases or []
        ],
    }


@router.get("/teams")
def list_team_identities(competition: str | None = None, db: Session = Depends(get_db)):
    query = db.query(TeamIdentity)
    if competition:
        query = query.filter(TeamIdentity.competition == _competition(competition))
    teams = query.order_by(TeamIdentity.competition, TeamIdentity.canonical_name).all()
    ids = [team.id for team in teams]
    aliases = db.query(TeamAlias).filter(TeamAlias.team_identity_id.in_(ids)).order_by(TeamAlias.alias_name).all() if ids else []
    by_team = {}
    for alias in aliases:
        by_team.setdefault(alias.team_identity_id, []).append(alias)
    return {
        "items": [_serialize_team(team, by_team.get(team.id, [])) for team in teams],
        "count": len(teams),
        "policy": "Canonical identities and aliases are manually verified; no fuzzy matching or automatic merging.",
    }


@router.post("/teams", status_code=201)
def create_team_identity(payload: TeamIdentityCreate, db: Session = Depends(get_db)):
    competition = _competition(payload.competition)
    name = payload.canonical_name.strip()
    key = normalize_team_name(name)
    if not key:
        raise HTTPException(status_code=422, detail="canonical_name must contain letters or numbers")
    team = TeamIdentity(
        competition=competition,
        canonical_name=name,
        canonical_key=key,
        country=payload.country.strip() if payload.country else None,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    db.add(team)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="A canonical team with this normalized name already exists in this competition.") from exc
    db.refresh(team)
    return {"team": _serialize_team(team), "message": "Canonical identity created; no historical rows were modified."}


@router.post("/aliases", status_code=201)
def create_team_alias(payload: TeamAliasCreate, db: Session = Depends(get_db)):
    team = db.query(TeamIdentity).filter(TeamIdentity.id == payload.team_identity_id).first()
    if team is None:
        raise HTTPException(status_code=404, detail="Canonical team identity not found.")
    name = payload.alias_name.strip()
    key = normalize_team_name(name)
    if not key:
        raise HTTPException(status_code=422, detail="alias_name must contain letters or numbers")
    if key == team.canonical_key:
        raise HTTPException(status_code=409, detail="Alias normalizes to the canonical team name; no alias is needed.")
    canonical_collision = db.query(TeamIdentity).filter(
        TeamIdentity.competition == team.competition,
        TeamIdentity.canonical_key == key,
    ).first()
    if canonical_collision:
        raise HTTPException(status_code=409, detail="Alias matches another canonical team identity.")
    alias = TeamAlias(
        team_identity_id=team.id,
        competition=team.competition,
        alias_name=name,
        alias_key=key,
        source_name=payload.source_name.strip(),
        verification_note=payload.verification_note.strip(),
        verified_at=datetime.utcnow(),
    )
    db.add(alias)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="This alias is already registered in the competition.") from exc
    db.refresh(alias)
    return {
        "alias": {
            "id": alias.id,
            "team_identity_id": alias.team_identity_id,
            "competition": alias.competition,
            "alias_name": alias.alias_name,
            "source_name": alias.source_name,
            "verification_note": alias.verification_note,
            "verified_at": alias.verified_at.isoformat(),
        },
        "message": "Alias manually registered. Existing match and historical records remain unchanged.",
    }


@router.get("/resolve")
def resolve_team_name(competition: str, name: str, db: Session = Depends(get_db)):
    competition = _competition(competition)
    key = normalize_team_name(name)
    if not key:
        raise HTTPException(status_code=422, detail="name must contain letters or numbers")
    team = db.query(TeamIdentity).filter(
        TeamIdentity.competition == competition,
        TeamIdentity.canonical_key == key,
    ).first()
    match_type = "canonical"
    alias = None
    if team is None:
        alias = db.query(TeamAlias).filter(
            TeamAlias.competition == competition,
            TeamAlias.alias_key == key,
        ).first()
        if alias:
            team = db.query(TeamIdentity).filter(TeamIdentity.id == alias.team_identity_id).first()
            match_type = "verified_alias"
    if team is None:
        return {
            "resolved": False,
            "competition": competition,
            "input_name": name,
            "normalized_key": key,
            "match_type": "unresolved",
            "policy": "No fuzzy fallback. Register an alias only after manual verification.",
        }
    return {
        "resolved": True,
        "competition": competition,
        "input_name": name,
        "normalized_key": key,
        "match_type": match_type,
        "team": {"id": team.id, "canonical_name": team.canonical_name, "country": team.country},
        "alias_id": alias.id if alias else None,
    }
