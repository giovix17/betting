"""Sisal IT odds adapter via odss-api.com.

This is an independent third-party feed, not an official Sisal API.
Free-plan use is for the account holder's internal analysis only; do not
redistribute odds or value signals to other users without the required licence.
"""
from datetime import datetime, timedelta, timezone
import math
import re
import unicodedata

import httpx


def _canonical_market(value: str | None) -> str:
    raw = str(value or "").strip().lower()
    key = "".join(ch for ch in raw if ch.isalnum())
    if key in {"1x2", "h2h", "matchwinner", "winner", "matchresult", "fulltimeresult"}:
        return "1x2"
    if key in {"ou", "totals", "total", "overunder", "totalgoals", "goals", "goalsou"}:
        return "totals"
    if key in {"btts", "bothteamstoscore", "bothteamscore", "goalnogoal"}:
        return "btts"
    return raw


def _canonical_outcome(value: str | None, market: str, fallback_line=None) -> tuple[str | None, float | None]:
    raw = str(value or "").strip().upper().replace("_", " ").replace("-", " ")
    compact = " ".join(raw.split())
    aliases = {
        "1": "HOME", "HOME": "HOME", "HOME TEAM": "HOME", "TEAM 1": "HOME",
        "X": "DRAW", "DRAW": "DRAW", "TIE": "DRAW",
        "2": "AWAY", "AWAY": "AWAY", "AWAY TEAM": "AWAY", "TEAM 2": "AWAY",
        "YES": "YES", "GG": "YES", "BTTS YES": "YES",
        "NO": "NO", "NG": "NO", "BTTS NO": "NO",
    }
    if compact in aliases:
        return aliases[compact], _safe_line(fallback_line)
    if market == "totals":
        import re
        match = re.match(r"^(?:OVER|O|UNDER|U)\s*([0-9]+(?:[.,][0-9]+)?)?$", compact)
        if match:
            side = "OVER" if compact.startswith(("OVER", "O")) else "UNDER"
            line = match.group(1)
            parsed = _safe_line(line.replace(",", ".") if line else fallback_line)
            return side, parsed
    return compact or None, _safe_line(fallback_line)


def _provider_timestamp(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _safe_line(value):
    if value is None or value == "":
        return None
    try:
        parsed = float(str(value).replace(",", "."))
        return parsed if math.isfinite(parsed) else None
    except (TypeError, ValueError):
        return None


_TOP_FIVE_LEAGUE_KEYS = {
    "seriea", "italyseriea", "italianseriea", "serieaitaly", "itseriea", "ita1", "sa",
    "premierleague", "englandpremierleague", "englishpremierleague", "premierleagueengland", "engpremierleague", "eng1", "epl", "pl",
    "bundesliga", "germanybundesliga", "bundesligagermany", "gerbundesliga", "ger1", "bl1",
    "laliga", "spainlaliga", "laligaspain", "esplaliga", "esp1", "primeradivision", "primeradivisionspain", "pd",
    "ligue1", "franceligue1", "ligue1france", "fraligue1", "fra1", "fl1",
}


def _is_top_five_league(value: str | None) -> bool:
    normalized = unicodedata.normalize("NFKD", str(value or ""))
    normalized = "".join(ch for ch in normalized if not unicodedata.combining(ch)).lower()
    key = re.sub(r"[^a-z0-9]", "", normalized)
    return key in _TOP_FIVE_LEAGUE_KEYS


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value == 1
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "on"}


class SisalOddsFeed:
    BASE_URL = "https://odss-api.com"

    def __init__(self, api_key: str, bookmakers: str = "sisal", timeout: float = 20.0, base_url: str | None = None):
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("ODDS_API_KEY is required")
        if not isinstance(bookmakers, str) or not bookmakers.strip():
            raise ValueError("At least one bookmaker identifier is required")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0 or timeout > 120:
            raise ValueError("timeout must be a finite number between 0 and 120 seconds")
        normalized_books = [value.strip().lower() for value in bookmakers.split(",") if value.strip()]
        if not normalized_books or any(not re.fullmatch(r"[a-z0-9_-]{1,40}", value) for value in normalized_books):
            raise ValueError("bookmaker identifiers contain invalid values")
        if base_url is not None and (not isinstance(base_url, str) or not base_url.startswith(("https://", "http://"))):
            raise ValueError("base_url must be an absolute HTTP(S) URL")
        self.api_key = api_key.strip()
        self.bookmakers = ",".join(dict.fromkeys(normalized_books))
        self.timeout = float(timeout)
        self.base_url = (base_url or self.BASE_URL).rstrip("/")

    def get_odds(
        self,
        sport: str = "calcio",
        league: str | None = None,
        markets: str = "1x2",
        limit: int = 5000,
    ):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 5000:
            raise ValueError("limit must be an integer between 1 and 5000")
        if not isinstance(sport, str) or not sport.strip():
            raise ValueError("sport must be a non-empty string")
        if not isinstance(markets, str) or not markets.strip():
            raise ValueError("markets must be a non-empty string")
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
        if not isinstance(payload, dict):
            raise ValueError("Malformed odds response: top-level JSON object required")
        odds_rows = payload.get("odds", [])
        if not isinstance(odds_rows, list):
            raise ValueError("Malformed odds response: odds must be a list")
        if payload.get("mock") is True or response.headers.get("X-Odss-Mock") == "1":
            raise ValueError("Synthetic odds response rejected by the live adapter")

        served_state = str(payload.get("state") or "").strip().lower()
        if served_state and served_state != "prematch":
            raise ValueError(f"Unexpected odds feed state: {served_state}; prematch required")
        raw_partial_sources = payload.get("partial_sources") or []
        if not isinstance(raw_partial_sources, list):
            raise ValueError("Malformed odds response: partial_sources must be a list")
        partial_sources = [
            str(value).strip().lower()
            for value in raw_partial_sources
            if str(value).strip()
        ]
        # An empty/missing partial-source manifest is not proof of full
        # Italian coverage. Preserve unknown as None instead of assuming True.
        feed_complete_for_italy = (
            not any(value != "foreign" for value in partial_sources)
            if raw_partial_sources else None
        )
        fetched_at_dt = datetime.now(timezone.utc)
        fetched_at = fetched_at_dt.isoformat()
        generated_at = _provider_timestamp(payload.get("generated_at"))
        # A served snapshot can outlive a kickoff. Exclude events that had
        # already started when the provider generated the snapshot OR when
        # this application received it.
        pre_match_reference_at = max(
            generated_at or fetched_at_dt,
            fetched_at_dt,
        )
        normalized = []
        deduplicated = {}
        requested_books = {value.strip().lower() for value in self.bookmakers.split(",") if value.strip()}

        for row in odds_rows:
            if not isinstance(row, dict):
                continue
            kickoff = _provider_timestamp(row.get("commence_time"))
            if (
                not row.get("event_id")
                or not _is_top_five_league(row.get("league"))
                or kickoff is None
                or kickoff <= pre_match_reference_at
                or str(row.get("state") or "prematch").strip().lower() != "prematch"
            ):
                continue
            bookmaker_rows = row.get("bookmakers", [])
            if not isinstance(bookmaker_rows, list):
                continue
            for book in bookmaker_rows:
                if not isinstance(book, dict):
                    continue
                book_key = str(book.get("key", "")).strip().lower()
                if book_key not in requested_books:
                    continue
                playable_it = _as_bool(book.get("playable_it"))
                country = str(book.get("country") or "").strip().upper()
                if not playable_it or country not in {"IT", "ITALY"}:
                    continue
                # A derived quote is copied from another bookmaker, not a direct
                # Sisal observation. Never label it as a Sisal price.
                if book.get("derived_from"):
                    continue
                suspended_value = book.get("suspended")
                suspension_known = isinstance(suspended_value, list) or (isinstance(suspended_value, str) and bool(suspended_value.strip()))
                suspended_raw = suspended_value or []
                if isinstance(suspended_raw, str):
                    suspended_raw = [suspended_raw]
                suspended_tokens = set()
                for suspended_value in suspended_raw:
                    suspended_selection, suspended_line = _canonical_outcome(
                        str(suspended_value), _canonical_market(row.get("market")), row.get("line")
                    )
                    if suspended_selection:
                        suspended_tokens.add((suspended_selection, suspended_line))
                suspended_labels = {str(value).strip().upper() for value in suspended_raw}
                last_update = book.get("last_update")
                age_seconds = None
                updated = _provider_timestamp(last_update)
                if updated is not None:
                    age = (datetime.now(timezone.utc) - updated).total_seconds()
                    # A future provider timestamp is not evidence of freshness.
                    if age >= 0:
                        age_seconds = age
                is_stale = age_seconds is None or age_seconds > 900
                canonical_market = _canonical_market(row.get("market"))
                outcomes = book.get("outcomes") or {}
                if not isinstance(outcomes, dict):
                    continue
                for outcome, raw_price in outcomes.items():
                    try:
                        price = float(raw_price)
                    except (TypeError, ValueError):
                        continue
                    canonical_outcome, canonical_line = _canonical_outcome(outcome, canonical_market, row.get("line"))
                    is_suspended = (
                        str(outcome).strip().upper() in suspended_labels
                        or (canonical_outcome, canonical_line) in suspended_tokens
                        or (canonical_outcome, None) in suspended_tokens
                    )
                    if is_suspended or not canonical_outcome or not math.isfinite(price) or price <= 1:
                        continue
                    item = {
                        "event_id": row.get("event_id"),
                        "event": row.get("event"),
                        "home_team": row.get("home_team"),
                        "away_team": row.get("away_team"),
                        "commence_time": row.get("commence_time"),
                        "league": row.get("league"),
                        "sport": row.get("sport"),
                        "market": canonical_market,
                        "line": canonical_line,
                        "scope": row.get("scope", "match"),
                        "period": row.get("period", "full_time"),
                        "selection": canonical_outcome,
                        "odds": price,
                        "bookmaker": book_key,
                        "bookmaker_family": book.get("family"),
                        "bookmaker_country": book.get("country"),
                        "is_exchange": _as_bool(book.get("is_exchange", False)),
                        "derived_from": book.get("derived_from"),
                        "suspension_known": suspension_known,
                        "last_update": last_update,
                        "age_seconds": age_seconds,
                        "is_stale": is_stale,
                        "playable_it": playable_it,
                        "source": "odss-api.com",
                    }
                    identity = (
                        item["event_id"], item["bookmaker"], item["market"], item["line"],
                        item["selection"], item.get("scope", "match"), item.get("period", "full_time"),
                    )
                    previous = deduplicated.get(identity)
                    current_time = _provider_timestamp(item.get("last_update"))
                    previous_time = _provider_timestamp(previous.get("last_update")) if previous else None
                    if previous is None or (
                        current_time is not None and (previous_time is None or current_time >= previous_time)
                    ):
                        deduplicated[identity] = item

        normalized = list(deduplicated.values())
        return {
            "items": normalized,
            "source": "odss-api.com",
            "bookmaker_filter": self.bookmakers,
            "fetched_at": fetched_at,
            "generated_at": generated_at.isoformat() if generated_at else None,
            "pre_match_reference_at": pre_match_reference_at.isoformat(),
            "state": served_state or "prematch",
            "partial_sources": partial_sources,
            "feed_complete_for_italy": feed_complete_for_italy,
            "count": payload.get("count", len(normalized)),
            "returned": len(normalized),
            "offset": payload.get("offset", 0),
            "state": payload.get("state", "prematch"),
            "mock": False,
            "license_notice": "Internal personal analysis only under the Free plan. No third-party redistribution.",
            "rate_limit_remaining": response.headers.get("X-RateLimit-Remaining"),
            "rate_limit_reset": response.headers.get("X-RateLimit-Reset"),
        }
