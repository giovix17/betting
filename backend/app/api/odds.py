from fastapi import APIRouter, HTTPException
from app.collectors.mock_provider import MockOddsProvider
from app.config import settings

router = APIRouter()


@router.get("/{match_id}")
def get_odds(match_id: int):
    if settings.DATA_MODE == "DISABLED":
        return {"items": [], "data_mode": "DISABLED", "message": "No odds provider is configured."}
    if settings.DATA_MODE == "LIVE":
        raise HTTPException(status_code=503, detail="No production odds provider is implemented.")
    return {
        "items": MockOddsProvider().get_odds(match_id),
        "data_mode": "MOCK",
        "warning": "Synthetic demo odds only. Never use for betting decisions.",
    }
