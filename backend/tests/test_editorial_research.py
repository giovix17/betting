from app.collectors.editorial_research import build_editorial_research


class FakeResponse:
    content = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss><channel><item>
      <title>Inter Juventus: le ultime sulla formazione</title>
      <link>https://news.google.com/rss/articles/example</link>
      <pubDate>Mon, 14 Dec 2026 10:00:00 GMT</pubDate>
      <source>Sky Sport</source>
    </item></channel></rss>"""
    def raise_for_status(self):
        return None


class FakeClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def get(self, *args, **kwargs):
        return FakeResponse()


def test_editorial_research_returns_headlines_and_source_search_links():
    result = build_editorial_research(
        {"home_team": "Inter", "away_team": "Juventus"},
        client_factory=FakeClient,
    )
    assert result["status"] == "available"
    assert result["items"][0]["publisher"] == "Sky Sport"
    assert result["items"][0]["title"].startswith("Inter Juventus")
    assert result["items"][0]["published_at"].startswith("2026-12-14T10:00:00")
    assert {source["name"] for source in result["sources"]} == {
        "SOS Fanta", "Fantacalcio.it", "Sky Sport", "Gazzetta dello Sport"
    }
    assert {source["name"] for source in result["statistics_sources"]} >= {
        "FotMob", "Understat", "FootyStats", "StatsBomb Open Data"
    }


def test_editorial_research_falls_back_to_search_links_when_rss_is_unavailable():
    class FailingClient(FakeClient):
        def get(self, *args, **kwargs):
            import httpx
            raise httpx.ConnectError("offline")

    result = build_editorial_research(
        {"home_team": "Roma", "away_team": "Lazio"},
        client_factory=FailingClient,
    )
    assert result["status"] == "links_only"
    assert result["items"] == []
    assert len(result["sources"]) == 4
    assert "non raggiungibile" in result["warning"]


def test_editorial_research_does_not_create_search_for_missing_teams():
    result = build_editorial_research({"home_team": "Roma", "away_team": ""})
    assert result["status"] == "unavailable"
    assert result["sources"] == []
