from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Dict, Any, Optional

class DataProvider(ABC):
    @abstractmethod
    def get_matches(self, date: Optional[datetime] = None) -> List[Dict[str, Any]]:
        pass
    
    @abstractmethod
    def get_team_stats(self, team: str) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def get_player_stats(self, player: str) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def get_lineups(self, match_id: int) -> Dict[str, Any]:
        pass
    
    @abstractmethod
    def get_injuries(self) -> List[Dict[str, Any]]:
        pass

class OddsProvider(ABC):
    @abstractmethod
    def get_odds(self, match_id: int) -> List[Dict[str, Any]]:
        pass