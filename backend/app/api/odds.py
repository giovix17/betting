from fastapi import APIRouter, Depends
from app.collectors.mock_provider import MockOddsProvider
from app.config import settings

router = APIRouter()

@router.get("/{match_id}")
def get_odds(match_id: int):
    provider = MockOddsProvider() if settings.DATA_MODE == "MOCK" else None
    odds = provider.get_odds(match_id) if provider else []
    return odds