from typing import Literal, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Live integrations are opt-in and never silently mocked."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    DATABASE_URL: str = "sqlite:///./data/betting.sqlite"
    CORS_ORIGINS: str = "http://localhost:5173"
    FRONTEND_ORIGIN: Optional[str] = None
    APP_ENV: Literal["development", "production"] = "development"
    APP_LOGIN_PASSWORD: Optional[str] = None
    SESSION_SECRET: Optional[str] = None
    DATA_MODE: Literal["DISABLED", "MOCK", "LIVE"] = "DISABLED"
    FOOTBALL_DATA_API_KEY: Optional[str] = None
    FOOTBALL_DATA_COMPETITIONS: str = "SA,PL,BL1,PD,FL1"
    PITCHAPI_API_KEY: Optional[str] = None
    # Keep disabled until the provider confirms betting integration rights in writing.
    PITCHAPI_BETTING_USE_AUTHORIZED: bool = False
    ODDS_API_KEY: Optional[str] = None
    ODDS_API_BOOKMAKERS: str = "sisal"
    ODDS_API_BASE_URL: str = "https://odss-api.com"
    SISAL_API_KEY: Optional[str] = None
    SISAL_ENDPOINT: Optional[str] = None

    # Optional AI providers. No provider is called unless its own key is configured.
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-2.5-flash-lite"
    OPENROUTER_API_KEY: Optional[str] = None
    OPENROUTER_MODEL: str = "openrouter/free"
    AI_PROVIDER: Literal["auto", "gemini", "openrouter"] = "auto"
    AI_DAILY_REQUEST_LIMIT: int = Field(default=10, ge=1, le=100)
    AI_MAX_CONTEXT_CHARS: int = Field(default=6000, ge=500, le=12000)

    MONTE_CARLO_SIMULATIONS: int = Field(default=50_000, ge=1_000, le=2_000_000)
    MONTE_CARLO_SEED: Optional[int] = None
    KELLY_FRACTION: float = Field(default=0.25, gt=0, le=1)

    MIN_EV: float = Field(default=0.03, ge=0, le=1)
    MIN_VALUE_SCORE: int = Field(default=70, ge=0, le=100)
    MIN_CONFIDENCE: int = Field(default=70, ge=0, le=100)
    MAX_RISK: int = Field(default=7, ge=1, le=10)
    ODDS_TTL: int = Field(default=120, ge=15, le=86_400)


settings = Settings()
