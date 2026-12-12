"""football-data.org v4 fixture provider.

The free feed supplies fixtures/results and standings only. It does not provide
xG, injuries or confirmed lineups. All timestamps remain timezone-aware UTC.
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

    def get_matches(self, match_date: date | None = None, date_to: date | None = None):
        date_from = match_date or datetime.now(timezone.utc).date()
        end_date = date_to or date_from
        if end_date < date_from:
            raise ValueError("date_to must be on or after match_date")
        if (end_date - date_from).days > 14:
            raise ValueError("Fixture range cannot exceed 15 calendar days")

        params = {
            "dateFrom": date_from.isoformat(),
            "dateTo": end_date.isoformat(),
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
                "competition_code": competition.get("code"),
                "season": (season.get("startDate") or "")[:4] or None,
                "date": kickoff.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=None),
                "kickoff": kickoff.astimezone(timezone.utc),
                "home_team": home["name"],
                "away_team": away["name"],
                "status": str(item.get("status", "UNKNOWN")).lower(),
                "matchday": item.get("matchday"),
                "home_score": (item.get("score") or {}).get("fullTime", {}).get("home"),
                "away_score": (item.get("score") or {}).get("fullTime", {}).get("away"),
                "source": "football-data.org",
                "source_updated_at": fetched_at,
            })

        normalized.sort(key=lambda item: (item["kickoff"], item["competition"], item["home_team"]))
        return {
            "items": normalized,
            "source": "football-data.org",
            "fetched_at": fetched_at,
            "data_mode": "LIVE",
            "coverage_note": "Calendario e risultati (ritardati nel piano gratuito); non include quote, xG, infortuni o formazioni confermate.",
            "request_count": payload.get("resultSet", {}).get("count", len(source_matches)),
            "diagnostics": {
                "requested_date": date_from.isoformat(),
                "requested_date_to": end_date.isoformat(),
                "competitions_requested": self.competitions.split(",") if self.competitions else [],
                "upstream_match_count": len(source_matches),
                "normalized_match_count": len(normalized),
                "records_skipped": len(source_matches) - len(normalized),
            },
        }
