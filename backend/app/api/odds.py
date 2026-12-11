from fastapi import APIRouter, HTTPException, Query
import httpx

from app.collectors.mock_provider import MockOddsProvider
from app.collectors.sisal_odds_feed import SisalOddsFeed
from app.config import settings

router = APIRouter()


@router.get("/board")
def get_sisal_odds_board(
    league: str | None = Query(default=None, max_length=100),
    markets: str = Query(
        default="1x2,ou,btts,dc,ah,eh,corners_1x2,corners_ou,cards_ou,shots_ou,shots_on_target_ou,fouls_ou,offsides_ou",
        max_length=500,
    ),
    limit: int = Query(default=5000, ge=1, le=5000),
):
    if not settings.ODDS_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Sisal odds feed requires ODDS_API_KEY. Create a key with odss-api.com and store it only in the backend environment.",
        )
    provider = SisalOddsFeed(
        api_key=settings.ODDS_API_KEY,
        bookmakers=settings.ODDS_API_BOOKMAKERS,
        base_url=settings.ODDS_API_BASE_URL,
    )
    try:
        return provider.get_odds(league=league, markets=markets, limit=limit)
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        safe_status = 503 if status in {401, 403, 429} else 502
        raise HTTPException(
            status_code=safe_status,
            detail=f"Sisal odds aggregator request failed (HTTP {status}). Check key, plan, bookmaker coverage and quota.",
        ) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Sisal odds feed is temporarily unreachable.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/{match_id}")
def get_odds(match_id: int):
    if settings.DATA_MODE == "DISABLED":
        return {"items": [], "data_mode": "DISABLED", "message": "No odds provider is configured."}
    if settings.DATA_MODE == "LIVE":
        raise HTTPException(status_code=501, detail="Use /api/odds/board for the configured Sisal IT odds feed.")
    return {
        "items": MockOddsProvider().get_odds(match_id),
        "data_mode": "MOCK",
        "warning": "Synthetic demo odds only. Never use for betting decisions.",
    }
