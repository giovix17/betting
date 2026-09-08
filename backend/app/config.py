import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    DATA_MODE: str = os.getenv("DATA_MODE", "MOCK")
    APP_ENV: str = os.getenv("APP_ENV", "development")
    PRIMARY_BOOKMAKER: str = os.getenv("PRIMARY_BOOKMAKER", "SISAL")
    MONTE_CARLO_SIMULATIONS: int = int(os.getenv("MONTE_CARLO_SIMULATIONS", "50000"))
    DEFAULT_BANKROLL: float = float(os.getenv("DEFAULT_BANKROLL", "500.0"))
    KELLY_FRACTION: float = float(os.getenv("KELLY_FRACTION", "0.25"))
    MIN_VALUE_SCORE: float = float(os.getenv("MIN_VALUE_SCORE", "60.0"))
    MIN_EV_THRESHOLD: float = float(os.getenv("MIN_EV_THRESHOLD", "0.03"))

    class Config:
        env_file = ".env"

settings = Settings()
