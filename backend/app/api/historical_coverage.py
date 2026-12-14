"""Read-only coverage matrix for the five major European football leagues."""
from sqlalchemy import func
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends

from app.database.db import get_db
from app.database.models import HistoricalMatch

router = APIRouter()

COMPETITIONS = {
    "SA": "Serie A",
    "PL": "Premier League",
    "BL1": "Bundesliga",
    "PD": "La Liga",
    "FL1": "Ligue 1",
}


@router.get("/coverage")
def top_five_historical_coverage(db: Session = Depends(get_db)):
    """Return observed historical rows only; never infer missing fixtures or completeness."""
    rows = (
        db.query(
            HistoricalMatch.competition,
            HistoricalMatch.season,
            func.count(HistoricalMatch.id),
            func.min(HistoricalMatch.match_date),
            func.max(HistoricalMatch.match_date),
            func.count(func.distinct(HistoricalMatch.source)),
        )
        .filter(HistoricalMatch.competition.in_(list(COMPETITIONS)))
        .group_by(HistoricalMatch.competition, HistoricalMatch.season)
        .order_by(HistoricalMatch.competition, HistoricalMatch.season)
        .all()
    )

    by_competition = {code: [] for code in COMPETITIONS}
    total_matches = 0
    for code, season, count, first_date, last_date, source_count in rows:
        count = int(count)
        total_matches += count
        by_competition[code].append({
            "season": season,
            "matches": count,
            "from": first_date.date().isoformat(),
            "to": last_date.date().isoformat(),
            "distinct_sources": int(source_count),
            "status": "available",
        })

    leagues = []
    for code, name in COMPETITIONS.items():
        seasons = by_competition[code]
        leagues.append({
            "competition": code,
            "name": name,
            "matches": sum(item["matches"] for item in seasons),
            "seasons_available": len(seasons),
            "first_match": min((item["from"] for item in seasons), default=None),
            "last_match": max((item["to"] for item in seasons), default=None),
            "seasons": seasons,
            "status": "available" if seasons else "no_data",
        })

    return {
        "leagues": leagues,
        "total_matches": total_matches,
        "seasons_available": sum(item["seasons_available"] for item in leagues),
        "source_policy": "Observed completed results only; no missing matches are estimated or synthesized.",
        "generated_at": func.now().compile().string if False else None,
    }
