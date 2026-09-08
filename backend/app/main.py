from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Dict, Any, Optional

from app.database.database import init_db
from app.collectors.provider import MockDataProvider, MockOddsProvider
from app.collectors.live_matches import LiveMatchCollector
from app.models.monte_carlo import MonteCarloEngine
from app.betting.engine import BettingEngine
from app.betting.ticket_builder import TicketOptimizer

app = FastAPI(title="Sports Betting Value Intelligence API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

data_provider = MockDataProvider()
odds_provider = MockOddsProvider()
live_collector = LiveMatchCollector()
mc_engine = MonteCarloEngine(simulations=50000)

class NewMatchPayload(BaseModel):
    id: str
    competition: str
    home_team: str
    away_team: str
    home_xg: float
    away_xg: float
    home_corner: float = 5.0
    away_corner: float = 4.0
    data_confidence: float = 90.0

class ManualOddPayload(BaseModel):
    match_id: str
    market: str
    selection: str
    odds: float
    line: Optional[float] = None

@app.on_event("startup")
def startup_event():
    init_db()

@app.get("/api/matches/today")
def get_today_matches():
    return data_provider.get_matches()

@app.post("/api/matches/sync-live")
async def sync_live_matches():
    live_data = await live_collector.fetch_scheduled_matches()
    for m in live_data:
        data_provider.add_match(m)
    return {
        "status": "SUCCESS",
        "count": len(live_data),
        "matches": live_data
    }

@app.post("/api/matches/add")
def add_custom_match(payload: NewMatchPayload):
    import datetime
    now = datetime.datetime.now()
    match_data = {
        "id": payload.id,
        "competition": payload.competition,
        "season": "2026/2027",
        "date": now.strftime("%Y-%m-%d"),
        "kickoff": (now + datetime.timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
        "home_team": payload.home_team,
        "away_team": payload.away_team,
        "status": "SCHEDULED",
        "data_confidence": payload.data_confidence,
        "lineups_status": "PROBABLE",
        "home_stats": {"xG": payload.home_xg, "xGA": 1.0, "corner_lambda": payload.home_corner},
        "away_stats": {"xG": payload.away_xg, "xGA": 1.0, "corner_lambda": payload.away_corner}
    }
    data_provider.add_match(match_data)
    return {"status": "SUCCESS", "match": match_data}

@app.post("/api/odds/manual")
def add_manual_odd(payload: ManualOddPayload):
    import datetime
    new_odd = {
        "bookmaker": "SISAL",
        "market": payload.market,
        "selection": payload.selection,
        "line": payload.line,
        "odds": payload.odds,
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "confidence": 95.0
    }
    odds_provider.add_odd(payload.match_id, new_odd)
    return {"status": "ODD_ADDED", "odd": new_odd}

@app.get("/api/matches/{match_id}")
def get_match_detail(match_id: str):
    matches = data_provider.get_matches()
    match = next((m for m in matches if m["id"] == match_id), None)
    if not match:
        raise HTTPException(status_code=404, detail="Partita non trovata")

    odds_list = odds_provider.get_odds(match_id)
    h_stats = match["home_stats"]
    a_stats = match["away_stats"]

    sim_res = mc_engine.simulate_match(
        h_stats["xG"], a_stats["xG"], h_stats["corner_lambda"], a_stats["corner_lambda"]
    )

    analyzed_markets = []
    for o in odds_list:
        model_prob = 0.0
        if o["market"] == "1X2":
            model_prob = sim_res["1X2"].get(o["selection"], 0.0)
        elif o["market"] == "TOTAL_GOALS":
            key = f"{o['selection']}_{o['line']}"
            model_prob = sim_res["TOTAL_GOALS"].get(key, 0.0)
        elif o["market"] == "BTTS":
            model_prob = sim_res["BTTS"].get(o["selection"], 0.0)

        if model_prob <= 0:
            continue

        implied = BettingEngine.calculate_implied_probability(o["odds"])
        fair = BettingEngine.calculate_fair_odds(model_prob)
        ev = BettingEngine.calculate_ev(model_prob, o["odds"])
        edge = BettingEngine.calculate_edge(model_prob, implied)
        robustness = BettingEngine.test_robustness(model_prob, o["odds"])
        evaluation = BettingEngine.compute_value_score(
            ev=ev, edge=edge, data_confidence=match["data_confidence"], robustness=robustness
        )

        analyzed_markets.append({
            "market": o["market"],
            "selection": o["selection"],
            "line": o["line"],
            "bookmaker_odds": o["odds"],
            "model_probability": round(model_prob, 4),
            "fair_odds": fair,
            "edge": edge,
            "ev": ev,
            "robustness": robustness,
            "value_score": evaluation["value_score"],
            "risk": evaluation["risk_score"],
            "verdict": evaluation["verdict"]
        })

    return {
        "match": match,
        "simulations": sim_res["simulations"],
        "markets": analyzed_markets
    }
