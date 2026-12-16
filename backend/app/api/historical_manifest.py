"""Read-only comparison against an explicitly supplied fixture manifest.

The manifest is supplied by an operator from a source they have independently
verified. This endpoint never downloads, invents, or persists fixture data.
"""
from collections import Counter, defaultdict
from datetime import date, datetime
import re
import unicodedata

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.db import get_db
from app.database.models import HistoricalMatch, TeamIdentity, TeamAlias

router = APIRouter()


def _normalize_team(value: str) -> str:
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _resolve_team_key(db: Session, competition: str, value: str) -> str:
    """Resolve only exact canonical names or explicitly verified aliases."""
    normalized = _normalize_team(value)
    canonical = db.query(TeamIdentity).filter(
        TeamIdentity.competition == competition,
        TeamIdentity.canonical_key == normalized,
    ).first()
    if canonical:
        return canonical.canonical_key
    alias = db.query(TeamAlias).filter(
        TeamAlias.competition == competition,
        TeamAlias.alias_key == normalized,
    ).first()
    if alias:
        team = db.query(TeamIdentity).filter(TeamIdentity.id == alias.team_identity_id).first()
        if team:
            return team.canonical_key
    return normalized


def _fixture_key(item: dict, db: Session, competition: str):
    return (
        date.fromisoformat(item["date"]),
        _resolve_team_key(db, competition, item["home_team"]),
        _resolve_team_key(db, competition, item["away_team"]),
    )


@router.post("/coverage/manifest-audit")
def audit_against_fixture_manifest(
    payload: dict = Body(...),
    db: Session = Depends(get_db),
):
    """Compare observed results with an operator-provided authoritative fixture list."""
    competition = str(payload.get("competition") or "").strip().upper()
    season = str(payload.get("season") or "").strip()
    provenance = payload.get("provenance")
    fixtures = payload.get("fixtures")

    if competition not in {"SA", "PL", "BL1", "PD", "FL1"}:
        raise HTTPException(status_code=422, detail="competition must be one of SA, PL, BL1, PD, FL1")
    if not season or len(season) > 20:
        raise HTTPException(status_code=422, detail="season is required and must be at most 20 characters")
    required_provenance = ("source_name", "source_url", "license", "retrieved_at", "version")
    if not isinstance(provenance, dict) or any(
        not isinstance(provenance.get(key), str) or not provenance[key].strip()
        for key in required_provenance
    ):
        raise HTTPException(
            status_code=422,
            detail="provenance must include source_name, source_url, license, retrieved_at and version",
        )
    if not isinstance(fixtures, list) or not fixtures or len(fixtures) > 10000:
        raise HTTPException(status_code=422, detail="fixtures must be a non-empty list of at most 10000 entries")

    manifest_by_key = defaultdict(list)
    normalized_manifest = []
    for index, item in enumerate(fixtures):
        if not isinstance(item, dict):
            raise HTTPException(status_code=422, detail=f"fixtures[{index}] must be an object")
        for field in ("date", "home_team", "away_team"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise HTTPException(status_code=422, detail=f"fixtures[{index}].{field} is required")
        try:
            fixture_date = date.fromisoformat(item["date"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=f"fixtures[{index}].date must use YYYY-MM-DD") from exc
        home_key, away_key = _resolve_team_key(db, competition, item["home_team"]), _resolve_team_key(db, competition, item["away_team"])
        if not home_key or not away_key or home_key == away_key:
            raise HTTPException(status_code=422, detail=f"fixtures[{index}] has invalid or identical teams")
        key = (fixture_date, home_key, away_key)
        manifest_by_key[key].append(index)
        normalized_manifest.append({
            "date": fixture_date.isoformat(),
            "home_team": item["home_team"].strip(),
            "away_team": item["away_team"].strip(),
            "home_goals": item.get("home_goals"),
            "away_goals": item.get("away_goals"),
        })

    malformed_scores = []
    for index, item in enumerate(normalized_manifest):
        home_goals, away_goals = item["home_goals"], item["away_goals"]
        if (home_goals is None) != (away_goals is None):
            malformed_scores.append(index)
        elif home_goals is not None and (
            isinstance(home_goals, bool) or isinstance(away_goals, bool)
            or not isinstance(home_goals, int) or not isinstance(away_goals, int)
            or home_goals < 0 or away_goals < 0
        ):
            malformed_scores.append(index)
    if malformed_scores:
        raise HTTPException(
            status_code=422,
            detail={"message": "manifest scorelines must be two non-negative integers or both omitted",
                    "fixture_indices": malformed_scores[:25]},
        )

    duplicates_in_manifest = [
        {"date": key[0].isoformat(), "home_team": values[0], "away_team": values[1],
         "manifest_indices": indices}
        for key, indices in manifest_by_key.items() if len(indices) > 1
        for values in [(normalized_manifest[indices[0]]["home_team"], normalized_manifest[indices[0]]["away_team"])]
    ]
    if duplicates_in_manifest:
        raise HTTPException(
            status_code=422,
            detail={"message": "manifest contains duplicate fixture identities",
                    "duplicates": duplicates_in_manifest[:25]},
        )

    observed_rows = (
        db.query(HistoricalMatch)
        .filter(
            HistoricalMatch.competition == competition,
            HistoricalMatch.season == season,
        )
        .order_by(HistoricalMatch.match_date, HistoricalMatch.id)
        .all()
    )
    observed_by_key = defaultdict(list)
    for row in observed_rows:
        key = (row.match_date.date(), _resolve_team_key(db, competition, row.home_team), _resolve_team_key(db, competition, row.away_team))
        observed_by_key[key].append(row)

    expected_keys = set(manifest_by_key)
    observed_keys = set(observed_by_key)
    missing = [
        {"date": item["date"], "home_team": item["home_team"], "away_team": item["away_team"]}
        for item in normalized_manifest if _fixture_key(item, db, competition) not in observed_keys
    ]
    unexpected = [
        {"date": key[0].isoformat(), "home_team": values[0].home_team, "away_team": values[0].away_team}
        for key, values in observed_by_key.items() if key not in expected_keys
    ]
    duplicate_observed = [
        {"date": key[0].isoformat(), "home_team": values[0].home_team, "away_team": values[0].away_team,
         "record_ids": [row.id for row in values]}
        for key, values in observed_by_key.items() if len(values) > 1
    ]
    score_conflicts = []
    for item in normalized_manifest:
        if item["home_goals"] is None:
            continue
        key = _fixture_key(item, db, competition)
        for row in observed_by_key.get(key, []):
            if (row.home_goals, row.away_goals) != (item["home_goals"], item["away_goals"]):
                score_conflicts.append({
                    "date": item["date"], "home_team": item["home_team"], "away_team": item["away_team"],
                    "manifest_score": f'{item["home_goals"]}-{item["away_goals"]}',
                    "observed_score": f"{row.home_goals}-{row.away_goals}",
                    "record_id": row.id,
                })

    expected_count = len(normalized_manifest)
    matched_count = sum(1 for key in expected_keys if key in observed_keys)
    return {
        "competition": competition,
        "season": season,
        "provenance": {key: provenance[key].strip() for key in required_provenance},
        "manifest_fixtures": expected_count,
        "observed_records": len(observed_rows),
        "matched_fixture_identities": matched_count,
        "missing_fixtures": {"count": len(missing), "examples": missing[:50], "truncated": len(missing) > 50},
        "unexpected_observed_fixtures": {"count": len(unexpected), "examples": unexpected[:50], "truncated": len(unexpected) > 50},
        "duplicate_observed_fixtures": {"count": len(duplicate_observed), "examples": duplicate_observed[:50], "truncated": len(duplicate_observed) > 50},
        "score_conflicts": {"count": len(score_conflicts), "examples": score_conflicts[:50], "truncated": len(score_conflicts) > 50},
        "identity_coverage_percent": round(matched_count / expected_count * 100, 2) if expected_count else None,
        "status": "manifest_comparison_research_only",
        "policy": "Read-only comparison against the supplied manifest. Exact canonical names and manually verified aliases are applied when registered; no fuzzy matching or automatic alias creation occurs. Source authority and licensing must be independently verified; no fixture is created, corrected, deleted or marked complete automatically.",
    }
