"""Legacy public-event collector, deliberately limited to sourced fixture fields.

This adapter is not used by the production matches API. It must not manufacture
kickoff times, seasons, xG, confidence scores or lineup states.
"""
import datetime
from typing import Any

import httpx


class LiveMatchCollector:
    BASE_URL = "https://www.thesportsdb.com/api/v1/json/3"

    async def fetch_scheduled_matches(self) -> list[dict[str, Any]]:
        today = datetime.datetime.now(datetime.timezone.utc).date()
        url = f"{self.BASE_URL}/eventsday.php"
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                response = await client.get(url, params={"d": today.isoformat(), "s": "Soccer"})
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError):
            return []

        events = payload.get("events") or []
        if not isinstance(events, list):
            return []
        matches = []
        for event in events:
            if not isinstance(event, dict):
                continue
            home = event.get("strHomeTeam")
            away = event.get("strAwayTeam")
            event_id = event.get("idEvent")
            raw_time = event.get("strTime")
            if not home or not away or not event_id or not raw_time:
                continue
            try:
                kickoff = datetime.datetime.fromisoformat(
                    f"{today.isoformat()}T{str(raw_time).strip()}"
                )
            except ValueError:
                continue
            matches.append({
                "id": f"legacy-sportsdb-{event_id}",
                "competition": event.get("strLeague"),
                "season": event.get("strSeason"),
                "date": today.isoformat(),
                "kickoff": kickoff.isoformat(),
                "home_team": home,
                "away_team": away,
                "status": "SCHEDULED",
                "source": "thesportsdb",
                "source_updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "lineups_status": "UNAVAILABLE",
            })
        return matches
