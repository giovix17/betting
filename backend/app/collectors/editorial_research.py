"""Free editorial research links and headlines for a fixture.

This module uses Google News' public RSS search endpoint (no API key) only to
surface links/headlines. It does not scrape publisher pages or claim that an
article is an official/probable lineup. Source search links remain available
when RSS is unreachable.
"""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import httpx

NEWS_RSS_URL = "https://news.google.com/rss/search"
EDITORIAL_SOURCES = [
    {"name": "SOS Fanta", "domain": "sosfanta.com", "topic": "formazioni probabili, indisponibili e ballottaggi"},
    {"name": "Fantacalcio.it", "domain": "fantacalcio.it", "topic": "probabili formazioni, titolarità e indisponibili"},
    {"name": "Sky Sport", "domain": "sport.sky.it", "topic": "notizie, conferenze e aggiornamenti squadra"},
    {"name": "Gazzetta dello Sport", "domain": "gazzetta.it", "topic": "notizie e probabili formazioni"},
]
STATISTICS_SOURCES = [
    {"name": "FotMob", "url": "https://www.fotmob.com/"},
    {"name": "Understat", "url": "https://understat.com/"},
    {"name": "FootyStats", "url": "https://footystats.org/"},
    {"name": "StatsBomb Open Data", "url": "https://github.com/statsbomb/open-data"},
]


def _published_at(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def build_editorial_research(match: dict, *, client_factory=httpx.Client) -> dict:
    """Return free source-search links plus a small, best-effort RSS headline list."""
    home = str(match.get("home_team") or "").strip()
    away = str(match.get("away_team") or "").strip()
    if not home or not away:
        return {"status": "unavailable", "items": [], "sources": [], "statistics_sources": STATISTICS_SOURCES,
                "note": "Nomi delle squadre non disponibili per la ricerca editoriale."}

    query = f'"{home}" "{away}" (formazioni OR indisponibili OR infortuni OR probabili)'
    sources = [
        {
            "name": item["name"],
            "topic": item["topic"],
            "url": "https://www.google.com/search?q=" + quote_plus(f'site:{item["domain"]} "{home}" "{away}"'),
        }
        for item in EDITORIAL_SOURCES
    ]
    rss_query = query + " (" + " OR ".join(f"site:{item['domain']}" for item in EDITORIAL_SOURCES) + ")"
    items = []
    warning = None
    try:
        with client_factory(timeout=httpx.Timeout(4.0, connect=2.0), follow_redirects=True,
                            headers={"User-Agent": "BettingDossier/1.0 (free editorial RSS reader)"}) as client:
            response = client.get(NEWS_RSS_URL, params={
                "q": rss_query, "hl": "it", "gl": "IT", "ceid": "IT:it",
            })
            response.raise_for_status()
        root = ET.fromstring(response.content)
        for node in root.findall("./channel/item")[:8]:
            title = (node.findtext("title") or "").strip()
            link = (node.findtext("link") or "").strip()
            source_node = node.find("source")
            publisher = (source_node.text or "").strip() if source_node is not None else "Google News"
            published = _published_at(node.findtext("pubDate"))
            if title and link.startswith("https://"):
                items.append({
                    "title": title[:240], "publisher": publisher[:100],
                    "url": link, "published_at": published,
                })
    except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
        warning = f"Feed editoriale non raggiungibile ({type(exc).__name__}); sono disponibili i link di ricerca diretta."

    return {
        "status": "available" if items else "links_only",
        "items": items,
        "sources": sources,
        "statistics_sources": STATISTICS_SOURCES,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "warning": warning,
        "note": "Le notizie sono risultati editoriali, non conferme di formazione. Aprire l'articolo originale e verificarne data e contenuto.",
    }
