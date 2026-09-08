from fastapi import APIRouter, HTTPException
from app.config import settings
from pydantic import BaseModel

router = APIRouter()

class SettingsUpdate(BaseModel):
    min_ev: float
    min_value_score: int
    min_confidence: int
    max_risk: int

@router.get("/")
def get_settings():
    return {
        "min_ev": settings.MIN_EV,
        "min_value_score": settings.MIN_VALUE_SCORE,
        "min_confidence": settings.MIN_CONFIDENCE,
        "max_risk": settings.MAX_RISK,
        "data_mode": settings.DATA_MODE
    }

@router.post("/")
def update_settings(update: SettingsUpdate):
    # Aggiorna le impostazioni in memoria (non persistente)
    settings.MIN_EV = update.min_ev
    settings.MIN_VALUE_SCORE = update.min_value_score
    settings.MIN_CONFIDENCE = update.min_confidence
    settings.MAX_RISK = update.max_risk
    return {"status": "updated", "message": "Impostazioni aggiornate (solo in memoria)"}
