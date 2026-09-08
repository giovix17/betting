import datetime
from abc import ABC, abstractmethod
from typing import List, Dict, Any

class BaseDataProvider(ABC):
    @abstractmethod
    def get_matches(self) -> List[Dict[str, Any]]:
        pass

class BaseOddsProvider(ABC):
    @abstractmethod
    def get_odds(self, match_id: str) -> List[Dict[str, Any]]:
        pass

class MockDataProvider(BaseDataProvider):
    def __init__(self):
        self._matches: List[Dict[str, Any]] = []

    def get_matches(self) -> List[Dict[str, Any]]:
        return self._matches

    def set_matches(self, matches: List[Dict[str, Any]]):
        self._matches = matches

    def add_match(self, match_data: Dict[str, Any]):
        # Evita duplicati
        if not any(m["id"] == match_data["id"] for m in self._matches):
            self._matches.append(match_data)

class MockOddsProvider(BaseOddsProvider):
    def __init__(self):
        self._odds: Dict[str, List[Dict[str, Any]]] = {}

    def get_odds(self, match_id: str) -> List[Dict[str, Any]]:
        return self._odds.get(match_id, [])

    def set_match_odds(self, match_id: str, odds_list: List[Dict[str, Any]]):
        self._odds[match_id] = odds_list

    def add_odd(self, match_id: str, odd_data: Dict[str, Any]):
        if match_id not in self._odds:
            self._odds[match_id] = []
        self._odds[match_id].append(odd_data)
