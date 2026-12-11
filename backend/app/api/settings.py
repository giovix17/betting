from fastapi import APIRouter, HTTPException
from app.config import settings
from pydantic import BaseModel, Field

router = APIRouter()


class SettingsUpdate(BaseModel):
    min_ev: float = Field(ge=0, le=1)
    min_value_score: int = Field(ge=0, le=100)
    min_confidence: int = Field(ge=0, le=100)
    max_risk: int = Field(ge=1, le=10)


@router.get("/")
def get_settings():
    return {
        "min_ev": settings.MIN_EV,
        "min_value_score": settings.MIN_VALUE_SCORE,
        "min_confidence": settings.MIN_CONFIDENCE,
        "max_risk": settings.MAX_RISK,
        "data_mode": settings.DATA_MODE,
    }


@router.post("/")
def update_settings(update: SettingsUpdate):
    raise HTTPException(
        status_code=501,
        detail="Persistent user settings are not implemented yet; runtime-only updates are intentionally disabled.",
    )
