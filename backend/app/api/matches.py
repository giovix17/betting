from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.db import SessionLocal
from app.database.models import Match
from app.collectors.mock_provider import MockDataProvider
from app.collectors.sisal_provider import SisalOddsProvider
from app.config import settings

router = APIRouter()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.get("/today")
def get_today_matches(db: Session = Depends(get_db)):
    provider = MockDataProvider() if settings.DATA_MODE == "MOCK" else None
    matches = provider.get_matches() if provider else []
    # Save to DB
    for m in matches:
        db_match = Match(**m)
        db.merge(db_match)
    db.commit()
    return matches

@router.get("/{match_id}/analysis")
def get_match_analysis(match_id: int, db: Session = Depends(get_db)):
    # Fetch match, odds, and run models
    # This would call the full pipeline
    return {"match_id": match_id, "analysis": "dummy"}  # placeholder