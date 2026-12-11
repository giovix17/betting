from typing import Optional, List, Dict, Any
from datetime import datetime
import random
from app.collectors.base import DataProvider, OddsProvider

class MockDataProvider(DataProvider):
    def get_matches(self, date: Optional[datetime] = None) -> List[Dict[str, Any]]:
        # Generate 10 matches for today
        matches = []
        teams = ["Juventus", "Milan", "Inter", "Roma", "Napoli", "Atalanta", "Lazio", "Fiorentina"]
        for i in range(10):
            home, away = random.sample(teams, 2)
            kickoff = datetime.now().replace(hour=20+random.randint(0,2), minute=random.choice([0,15,30,45]))
            matches.append({
                "id": i+1,
                "competition": "Serie A",
                "season": "2025/26",
                "date": datetime.now().replace(hour=0, minute=0, second=0, microsecond=0),
                "kickoff": kickoff,
                "home_team": home,
                "away_team": away,
                "status": "scheduled"
            })
        return matches
    
    def get_team_stats(self, team: str) -> Dict[str, Any]:
        return {
            "matches_played": 20,
            "goals": random.randint(20,40),
            "xG": random.uniform(1.0, 2.0),
            "shots": random.randint(10,20),
            "corners": random.randint(4,8),
            "cards": random.randint(2,5)
        }
    
    def get_player_stats(self, player: str) -> Dict[str, Any]:
        return {
            "goals": random.randint(0,5),
            "assists": random.randint(0,3),
            "shots": random.randint(1,4),
            "shots_on_target": random.randint(0,2),
            "minutes": random.randint(60,90)
        }
    
    def get_lineups(self, match_id: int) -> Dict[str, Any]:
        return {
            "home": {"formation": "4-3-3", "players": ["Player A", "Player B", "Player C"]},
            "away": {"formation": "4-4-2", "players": ["Player X", "Player Y", "Player Z"]},
            "status": "PROBABLE",
            "source": "Mock",
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def get_injuries(self) -> List[Dict[str, Any]]:
        return [
            {"player": "Player C", "team": "Juventus", "status": "OUT", "description": "Muscle injury", "source": "Mock", "timestamp": datetime.utcnow().isoformat()}
        ]

class MockOddsProvider(OddsProvider):
    def get_odds(self, match_id: int) -> List[Dict[str, Any]]:
        markets = ["1X2", "BTTS", "Over/Under 2.5", "Player Shots", "Corners"]
        selections = ["Home", "Draw", "Away", "Yes", "No", "Over", "Under", "Player X", "Player Y"]
        odds_list = []
        for _ in range(random.randint(5,10)):
            market = random.choice(markets)
            sel = random.choice(selections)
            odds_list.append({
                "bookmaker": "Sisal",
                "market": market,
                "selection": sel,
                "line": random.choice([None, 1.5, 2.5, 0.5, 1.0]),
                "odds": round(random.uniform(1.3, 3.5), 2),
                "timestamp": datetime.utcnow().isoformat(),
                "source": "Mock"
            })
        return odds_list
