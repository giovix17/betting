"""Sisal IT odds adapter via odss-api.com.

This is an independent third-party feed, not an official Sisal API.
Free-plan use is for the account holder's internal analysis only; do not
redistribute odds or value signals to other users without the required licence.
"""
from datetime import datetime, timezone
import math

import httpx


class SisalOddsFeed:
    BASE_URL = "https://odss-api.com"

    def __init__(self, api_key: str, bookmakers: str = "sisal", timeout: float = 20.0, base_url: str | None = None):
        if not api_key or not api_key.strip():
            raise ValueError("ODDS_API_KEY is required")
        self.api_key = api_key.strip()
        self.bookmakers = bookmakers.strip() or "sisal"
        self.timeout = timeout
        self.base_url = (base_url or self.BASE_URL).rstrip("/")

    def get_odds(
        self,
        sport: str = "calcio",
        league: str | None = None,
        markets: str = "1x2",
        limit: int = 5000,
    ):
        if not 1 <= limit <= 5000:
            raise ValueError("limit must be between 1 and 5000")
        params = {
            "sport": sport,
            "market": markets,
            "bookmakers": self.bookmakers,
            "country": "IT",
            "playable_it": "true",
            "state": "prematch",
            "content": "match",
            "limit": limit,
        }
        if league:
            params["league"] = league

        response = httpx.get(
            f"{self.base_url}/api/v1/odds",
            params=params,
            headers={"x-api-key": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("mock") is True or response.headers.get("X-Odss-Mock") == "1":
            raise ValueError("Synthetic odds response rejected by the live adapter")

        fetched_at = datetime.now(timezone.utc).isoformat()
        normalized = []
        requested_books = {value.strip().lower() for value in self.bookmakers.split(",") if value.strip()}

        for row in payload.get("odds", []):
            for book in row.get("bookmakers", []):
                book_key = str(book.get("key", "")).lower()
                if book_key not in requested_books:
                    continue
                suspended = {str(value).upper() for value in book.get("suspended", [])}
                last_update = book.get("last_update")
                age_seconds = None
                if last_update:
                    try:
                        updated = datetime.fromisoformat(last_update.replace("Z", "+00:00"))
                        age_seconds = max(0.0, (datetime.now(timezone.utc) - updated.astimezone(timezone.utc)).total_seconds())
                    except (TypeError, ValueError):
                        age_seconds = None
                is_stale = age_seconds is None or age_seconds > 900
                for outcome, raw_price in (book.get("outcomes") or {}).items():
                    try:
                        price = float(raw_price)
                    except (TypeError, ValueError):
                        continue
                    if outcome.upper() in suspended or not math.isfinite(price) or price <= 1:
                        continue
                    normalized.append({
                        "event_id": row.get("event_id"),
                        "event": row.get("event"),
                        "home_team": row.get("home_team"),
                        "away_team": row.get("away_team"),
                        "commence_time": row.get("commence_time"),
                        "league": row.get("league"),
                        "sport": row.get("sport"),
                        "market": row.get("market"),
                        "line": row.get("line"),
                        "scope": row.get("scope", "match"),
                        "period": row.get("period", "full_time"),
                        "selection": outcome.upper(),
                        "odds": price,
                        "bookmaker": book_key,
                        "bookmaker_family": book.get("family"),
                        "bookmaker_country": book.get("country"),
                        "is_exchange": bool(book.get("is_exchange", False)),
                        "derived_from": book.get("derived_from"),
                        "last_update": last_update,
                        "age_seconds": age_seconds,
                        "is_stale": is_stale,
                        "playable_it": bool(book.get("playable_it", False)),
                        "source": "odss-api.com",
                    })

        return {
            "items": normalized,
            "source": "odss-api.com",
            "bookmaker_filter": self.bookmakers,
            "fetched_at": fetched_at,
            "count": payload.get("count", len(normalized)),
            "returned": len(normalized),
            "offset": payload.get("offset", 0),
            "state": payload.get("state", "prematch"),
            "mock": False,
            "license_notice": "Internal personal analysis only under the Free plan. No third-party redistribution.",
            "rate_limit_remaining": response.headers.get("X-RateLimit-Remaining"),
            "rate_limit_reset": response.headers.get("X-RateLimit-Reset"),
        }
