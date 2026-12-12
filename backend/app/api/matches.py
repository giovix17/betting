from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import get_db
from app.database.models import Match
from app.collectors.mock_provider import MockDataProvider
from app.collectors.football_data_provider import FootballDataProvider

router = APIRouter()


@router.get("/today")
def get_today_matches(db: Session = Depends(get_db)):
    if settings.DATA_MODE == "DISABLED":
        return {
            "items": [],
            "data_mode": "DISABLED",
            "message": "No live football data provider is configured. Mock data is disabled by default.",
        }

    if settings.DATA_MODE == "LIVE":
        if not settings.FOOTBALL_DATA_API_KEY:
            raise HTTPException(
                status_code=503,
                detail="LIVE mode requires FOOTBALL_DATA_API_KEY. Register for a football-data.org API token and configure it as an environment variable.",
            )
        # The calendar is intended for Italian users: use the local civil date,
        # not UTC's date, which can differ around midnight in Europe/Rome.
        target_date = datetime.now(ZoneInfo("Europe/Rome")).date()
        provider = FootballDataProvider(
            api_key=settings.FOOTBALL_DATA_API_KEY,
            competitions=settings.FOOTBALL_DATA_COMPETITIONS,
        )
        try:
            result = provider.get_matches(target_date)
        except httpx.HTTPStatusError as exc:
            upstream_status = exc.response.status_code
            safe_status = 503 if upstream_status in {401, 403, 429} else 502
            raise HTTPException(
                status_code=safe_status,
                detail=f"football-data.org request failed (HTTP {upstream_status}). Check API access, plan and rate limits.",
            ) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail="football-data.org is temporarily unreachable.") from exc

        for match_data in result["items"]:
            db_values = {key: value for key, value in match_data.items() if key in {
                "id", "competition", "season", "date", "kickoff", "home_team", "away_team", "status"
            }}
            # The SQL model stores naive UTC datetimes; the API payload keeps its explicit UTC offset.
            if db_values.get("kickoff") and db_values["kickoff"].tzinfo:
                db_values["kickoff"] = db_values["kickoff"].replace(tzinfo=None)
            db.merge(Match(**db_values))
        db.commit()
        return result

    # MOCK mode is an explicit development/demo choice; these records are never live facts.
    matches = MockDataProvider().get_matches()
    for match in matches:
        db.merge(Match(**match))
    db.commit()
    return {
        "items": matches,
        "data_mode": "MOCK",
        "warning": "Synthetic demo data only. Do not use for betting decisions.",
    }


@router.get("/{match_id}/analysis")
def get_match_analysis(match_id: int, db: Session = Depends(get_db)):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")
    raise HTTPException(
        status_code=501,
        detail="Match analysis is unavailable until verified historical data and a fitted model are connected.",
    )
