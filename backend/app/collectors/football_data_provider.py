"""football-data.org v4 fixture provider.

The free feed supplies fixtures/results and standings only. It does not provide
xG, injuries or confirmed lineups. All timestamps remain timezone-aware UTC.
"""
from datetime import date, datetime, timedelta, timezone

import httpx


class FootballDataProvider:
    BASE_URL = "https://api.football-data.org/v4"

    def __init__(self, api_key: str, competitions: str = "SA,PL,BL1,PD,FL1", timeout: float = 15.0):
        if not api_key or not api_key.strip():
            raise ValueError("football-data.org API key is required")
        self.api_key = api_key.strip()
        self.competitions = competitions.strip()
        self.timeout = timeout

    def get_standings(self, competition_code: str):
        code = competition_code.strip().upper()
        if not code or len(code) > 10 or not code.replace("_", "").isalnum():
            raise ValueError("Invalid competition code")
        response = httpx.get(
            f"{self.BASE_URL}/competitions/{code}/standings",
            headers={"X-Auth-Token": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        returned_code = str((payload.get("competition") or {}).get("code") or "").upper()
        if returned_code and returned_code != code:
            raise ValueError(
                f"football-data.org ha restituito la competizione {returned_code} invece di {code}."
            )
        standings = payload.get("standings") or []
        total = next((item for item in standings if item.get("type") == "TOTAL"), None)
        table = (total or (standings[0] if standings else {})).get("table") or []
        rows = []
        for item in table:
            team = item.get("team") or {}
            rows.append({
                "position": item.get("position"),
                "team": team.get("name"),
                "team_id": team.get("id"),
                "played": item.get("playedGames"),
                "won": item.get("won"),
                "drawn": item.get("draw"),
                "lost": item.get("lost"),
                "goals_for": item.get("goalsFor"),
                "goals_against": item.get("goalsAgainst"),
                "goal_difference": item.get("goalDifference"),
                "points": item.get("points"),
                "form": item.get("form"),
            })
        return {
            "competition": (payload.get("competition") or {}).get("name", code),
            "competition_code": code,
            "season": (payload.get("season") or {}).get("startDate"),
            "matchday": (payload.get("season") or {}).get("currentMatchday"),
            "table": rows,
            "source": "football-data.org",
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    def get_team_recent_matches(
        self,
        team_id: int,
        *,
        before: datetime,
        competition_code: str,
        days_back: int = 365,
    ) -> list[dict]:
        """Fetch completed matches for a team and retain only the requested league."""
        if not isinstance(team_id, int) or team_id <= 0:
            raise ValueError("Invalid football-data.org team id")
        if before.tzinfo is None:
            before = before.replace(tzinfo=timezone.utc)
        end_date = before.astimezone(timezone.utc).date()
        start_date = end_date - timedelta(days=max(30, min(days_back, 730)))
        response = httpx.get(
            f"{self.BASE_URL}/teams/{team_id}/matches",
            params={
                "dateFrom": start_date.isoformat(),
                "dateTo": end_date.isoformat(),
                "status": "FINISHED",
                "limit": 100,
            },
            headers={"X-Auth-Token": self.api_key},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        rows = []
        requested_code = competition_code.strip().upper()
        for item in payload.get("matches") or []:
            competition = item.get("competition") or {}
            if str(competition.get("code") or "").upper() != requested_code:
                continue
            raw_date = item.get("utcDate")
            if not raw_date:
                continue
            try:
                kickoff = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            except (TypeError, ValueError):
                continue
            if kickoff.tzinfo is None:
                kickoff = kickoff.replace(tzinfo=timezone.utc)
            if kickoff >= before:
                continue
            score = (item.get("score") or {}).get("fullTime") or {}
            home_goals = score.get("home")
            away_goals = score.get("away")
            if home_goals is None or away_goals is None:
                continue
            home = item.get("homeTeam") or {}
            away = item.get("awayTeam") or {}
            is_home = str(home.get("id")) == str(team_id)
            is_away = str(away.get("id")) == str(team_id)
            if not (is_home or is_away):
                continue
            scored, conceded = (home_goals, away_goals) if is_home else (away_goals, home_goals)
            result = "W" if scored > conceded else "D" if scored == conceded else "L"
            rows.append({
                "date": kickoff.isoformat(),
                "opponent": (away if is_home else home).get("name"),
                "venue": "Casa" if is_home else "Trasferta",
                "result": result,
                "goals_for": int(scored),
                "goals_against": int(conceded),
            })
        rows.sort(key=lambda row: row["date"], reverse=True)
        return rows[:10]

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
        requested_codes = {value.strip().upper() for value in self.competitions.split(",") if value.strip()}
        eligible_matches = [
            item for item in source_matches
            if str((item.get("competition") or {}).get("code") or "").upper() in requested_codes
        ]
        normalized = []

        for item in eligible_matches:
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
                "competitions_requested": sorted(requested_codes),
                "competition_filter": "client-side allowlist: top five European domestic leagues only",
                "upstream_match_count": len(source_matches),
                "eligible_competition_match_count": len(eligible_matches),
                "normalized_match_count": len(normalized),
                "records_skipped": len(source_matches) - len(normalized),
            },
        }
