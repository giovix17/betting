from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.db import SessionLocal, get_db
from app.database.models import Match, Odds, Prediction
from app.models.ensemble import ensemble_predict
from app.betting.fair_odds import implied_probability, ev, edge
from app.betting.value_score import value_score
from app.collectors.mock_provider import MockDataProvider

router = APIRouter()

@router.get("/value-scanner")
def value_scanner(db: Session = Depends(get_db)):
    # Get all matches with odds
    matches = db.query(Match).filter(Match.status == "scheduled").all()
    results = []
    for match in matches:
        odds = db.query(Odds).filter(Odds.match_id == match.id).all()
        # For each market, run model
        for odd in odds:
            # Simplified: use mock stats
            home_stats = MockDataProvider().get_team_stats(match.home_team)
            away_stats = MockDataProvider().get_team_stats(match.away_team)
            probs = ensemble_predict(home_stats, away_stats)
            
            # Map market to probability
            market_prob = probs.get(odd.market, 0.5)
            implied = implied_probability(odd.odds)
            ev_val = ev(market_prob, odd.odds)
            edge_val = edge(market_prob, implied)
            risk = 5  # placeholder
            confidence = 80
            score = value_score(ev_val, confidence, risk)
            
            pred = Prediction(
                match_id=match.id,
                market=odd.market,
                selection=odd.selection,
                probability=market_prob,
                fair_odds=1/market_prob,
                ev=ev_val,
                edge=edge_val,
                value_score=score,
                confidence=confidence,
                risk=risk
            )
            db.add(pred)
            results.append({
                "match": f"{match.home_team} vs {match.away_team}",
                "market": odd.market,
                "selection": odd.selection,
                "odds": odd.odds,
                "model_prob": market_prob,
                "ev": ev_val,
                "value_score": score
            })
    db.commit()
    return results
