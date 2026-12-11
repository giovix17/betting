from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.config import settings
from app.database.db import get_db
from app.database.models import Match
from app.collectors.mock_provider import MockDataProvider

router = APIRouter()


@router.get("/today")
def get_today_matches(db: Session = Depends(get_db)):
    if settings.DATA_MODE == "DISABLED":
        return {"items": [], "data_mode": "DISABLED", "message": "No live football data provider is configured. Mock data is disabled by default."}
    if settings.DATA_MODE == "LIVE":
        raise HTTPException(status_code=503, detail="LIVE mode is selected, but no production match-data provider is implemented.")

    # MOCK mode is an explicit development/demo choice; these records are never live facts.
    matches = MockDataProvider().get_matches()
    for match in matches:
        db.merge(Match(**match))
    db.commit()
    return {"items": matches, "data_mode": "MOCK", "warning": "Synthetic demo data only. Do not use for betting decisions."}


@router.get("/{match_id}/analysis")
def get_match_analysis(match_id: int, db: Session = Depends(get_db)):
    match = db.query(Match).filter(Match.id == match_id).first()
    if match is None:
        raise HTTPException(status_code=404, detail="Match not found")
    raise HTTPException(status_code=501, detail="Match analysis is unavailable until verified historical data and a fitted model are connected.")
