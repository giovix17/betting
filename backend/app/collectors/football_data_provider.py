"""football-data.org v4 fixture provider.

Requires a user-owned API token. This provider supplies fixtures and results,
not bookmaker odds, xG, injuries or confirmed lineups.
"""
from datetime import date, datetime, timezone

import httpx


class FootballDataProvider:
    BASE_URL = "https://api.football-data.org/v4"

    def __init__(self, api_key: str, competitions: str = "SA,PL,BL1,PD,FL1,CL", timeout: float = 15.0):
        if not api_key or not api_key.strip():
            raise ValueError("football-data.org API key is required")
        self.api_key = api_key.strip()
        self.competitions = competitions.strip()
        self.timeout = timeout

    def get_matches(self, match_date: date | None = None):
        target_date = match_date or datetime.now(timezone.utc).date()
        params = {
            "dateFrom": target_date.isoformat(),
            "dateTo": target_date.isoformat(),
        }
        if self.competitions:
            params["competitions"] = self.competitions

        response = httpx.get(
            f"{self.BASE_URL}/matches",
            params=params,
            headers={"X-Auth-Token": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        fetched_at = datetime.now(timezone.utc).isoformat()
        source_matches = payload.get("matches") or []
        normalized = []

        for item in source_matches:
            home = item.get("homeTeam") or {}
            away = item.get("awayTeam") or {}
            competition = item.get("competition") or {}
            season = item.get("season") or {}
            kickoff_raw = item.get("utcDate")
            if not item.get("id") or not home.get("name") or not away.get("name") or not kickoff_raw:
                continue
            try:
                kickoff = datetime.fromisoformat(kickoff_raw.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if kickoff.tzinfo is None:
                kickoff = kickoff.replace(tzinfo=timezone.utc)

            normalized.append({
                "id": int(item["id"]),
                "competition": competition.get("name", "Unknown"),
                "season": (season.get("startDate") or "")[:4] or None,
                "date": kickoff.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None),
                # Keep the UTC offset in the API response so browsers do not interpret UTC as local time.
                "kickoff": kickoff.astimezone(timezone.utc),
                "home_team": home["name"],
                "away_team": away["name"],
                "status": str(item.get("status", "UNKNOWN")).lower(),
                "source": "football-data.org",
                "source_updated_at": fetched_at,
            })

        upstream_count = payload.get("resultSet", {}).get("count", len(source_matches))
        return {
            "items": normalized,
            "source": "football-data.org",
            "fetched_at": fetched_at,
            "data_mode": "LIVE",
            "coverage_note": "Fixtures and results only; no bookmaker odds, xG, injury or lineup feed.",
            "request_count": upstream_count,
            "diagnostics": {
                "requested_date": target_date.isoformat(),
                "competitions_requested": self.competitions.split(",") if self.competitions else [],
                "upstream_match_count": len(source_matches),
                "normalized_match_count": len(normalized),
                "records_skipped": len(source_matches) - len(normalized),
            },
        }
