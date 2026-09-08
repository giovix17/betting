import os
from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "sqlite:///C:/Users/giova/Desktop/Nuova cartella (5)/data/betting.sqlite"
    
    # Data providers
    DATA_MODE: str = "MOCK"          # MOCK | LIVE
    SISAL_API_KEY: Optional[str] = None
    SISAL_ENDPOINT: Optional[str] = None
    
    # Models
    MONTE_CARLO_SIMULATIONS: int = 10000
    KELLY_FRACTION: float = 0.25
    
    # Value filters
    MIN_EV: float = 0.05             # 5%
    MIN_VALUE_SCORE: int = 70
    MIN_CONFIDENCE: int = 70
    MAX_RISK: int = 7
    
    # Odds refresh intervals (seconds)
    ODDS_TTL: int = 300
    
    class Config:
        env_file = ".env"

settings = Settings()