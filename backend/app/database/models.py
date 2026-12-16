from sqlalchemy import Boolean, Column, Integer, String, Float, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class Match(Base):
    __tablename__ = "matches"
    id = Column(Integer, primary_key=True)
    competition = Column(String)
    season = Column(String)
    date = Column(DateTime)
    kickoff = Column(DateTime)
    home_team = Column(String)
    away_team = Column(String)
    status = Column(String, default="scheduled")
    source = Column(String(120), nullable=True)
    source_updated_at = Column(DateTime, nullable=True, index=True)

class Team(Base):
    __tablename__ = "teams"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True)
    competition = Column(String)
    season = Column(String)

class TeamIdentity(Base):
    """Manually curated canonical team identity scoped to a competition."""
    __tablename__ = "team_identities"
    __table_args__ = (
        UniqueConstraint("competition", "canonical_key", name="uq_team_identity_competition_key"),
    )
    id = Column(Integer, primary_key=True)
    competition = Column(String(8), nullable=False, index=True)
    canonical_name = Column(String(120), nullable=False)
    canonical_key = Column(String(160), nullable=False)
    country = Column(String(80), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class TeamAlias(Base):
    """Explicitly reviewed provider/source spelling linked to one canonical team."""
    __tablename__ = "team_aliases"
    __table_args__ = (
        UniqueConstraint("competition", "alias_key", name="uq_team_alias_competition_key"),
    )
    id = Column(Integer, primary_key=True)
    team_identity_id = Column(Integer, ForeignKey("team_identities.id"), nullable=False, index=True)
    competition = Column(String(8), nullable=False, index=True)
    alias_name = Column(String(120), nullable=False)
    alias_key = Column(String(160), nullable=False)
    source_name = Column(String(120), nullable=False)
    verification_note = Column(String(500), nullable=False)
    verified_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    team = Column(String)
    position = Column(String)
    status = Column(String, default="active")

class Statistic(Base):
    __tablename__ = "statistics"
    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"))
    player_id = Column(Integer, ForeignKey("players.id"), nullable=True)
    team = Column(String)
    goals = Column(Integer, default=0)
    assists = Column(Integer, default=0)
    xG = Column(Float, default=0.0)
    xA = Column(Float, default=0.0)
    shots = Column(Integer, default=0)
    shots_on_target = Column(Integer, default=0)
    passes = Column(Integer, default=0)
    tackles = Column(Integer, default=0)
    fouls = Column(Integer, default=0)
    fouls_suffered = Column(Integer, default=0)
    corners = Column(Integer, default=0)
    cards = Column(Integer, default=0)
    minutes = Column(Integer, default=0)

class Odds(Base):
    __tablename__ = "odds"
    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"))
    bookmaker = Column(String)
    market = Column(String)
    selection = Column(String)
    line = Column(Float, nullable=True)
    odds = Column(Float)
    timestamp = Column(DateTime, default=datetime.utcnow)
    source = Column(String)


class Prediction(Base):
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, ForeignKey("matches.id"))
    market = Column(String)
    selection = Column(String)
    probability = Column(Float)
    fair_odds = Column(Float)
    ev = Column(Float)
    edge = Column(Float)
    value_score = Column(Integer)
    confidence = Column(Integer)
    risk = Column(Integer)

class Ticket(Base):
    __tablename__ = "tickets"
    id = Column(Integer, primary_key=True)
    name = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)
    total_odds = Column(Float)
    estimated_probability = Column(Float)
    estimated_ev = Column(Float)
    risk = Column(Integer)

class OddsSnapshot(Base):
    """Append-only odds observations for line movement and future backtesting."""
    __tablename__ = "odds_snapshots"
    id = Column(Integer, primary_key=True)
    event_id = Column(String, index=True, nullable=False)
    event = Column(String, nullable=False)
    league = Column(String, index=True)
    commence_time = Column(DateTime, nullable=True)
    market = Column(String, index=True, nullable=False)
    line = Column(Float, nullable=True)
    scope = Column(String, default="match")
    period = Column(String, default="full_time")
    selection = Column(String, nullable=False)
    bookmaker = Column(String, index=True, nullable=False)
    bookmaker_family = Column(String)
    bookmaker_country = Column(String(16))
    is_exchange = Column(Boolean, default=False, nullable=False)
    derived_from = Column(String(120), nullable=True)
    suspension_known = Column(Boolean, default=False, nullable=False)
    playable_it = Column(Boolean, default=False, nullable=False)
    odds = Column(Float, nullable=False)
    last_update = Column(String, nullable=True)
    age_seconds = Column(Float, nullable=True)
    is_stale = Column(Boolean, default=False)
    source = Column(String, nullable=False)
    fetched_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class HistoricalMatch(Base):
    """Verified historical scoreline imported from a named source dataset."""
    __tablename__ = "historical_matches"
    __table_args__ = (UniqueConstraint("fingerprint", name="uq_historical_match_fingerprint"),)
    id = Column(Integer, primary_key=True)
    fingerprint = Column(String(64), nullable=False, index=True)
    competition = Column(String(80), nullable=False, index=True)
    season = Column(String(20), nullable=False, index=True)
    match_date = Column(DateTime, nullable=False, index=True)
    home_team = Column(String(120), nullable=False, index=True)
    away_team = Column(String(120), nullable=False, index=True)
    home_goals = Column(Integer, nullable=False)
    away_goals = Column(Integer, nullable=False)
    source = Column(String(120), nullable=False)
    imported_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class HistoricalModelRun(Base):
    """Immutable fitted model snapshot; predictions remain research-only until validated."""
    __tablename__ = "historical_model_runs"
    id = Column(Integer, primary_key=True)
    competition = Column(String(80), nullable=False, index=True)
    season = Column(String(20), nullable=False, index=True)
    trained_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    matches_used = Column(Integer, nullable=False)
    first_match_date = Column(DateTime, nullable=False)
    last_match_date = Column(DateTime, nullable=False)
    model_json = Column(Text, nullable=False)
    model_status = Column(String(40), nullable=False, default="research_only")


class HistoricalBacktestRun(Base):
    """Persisted chronological holdout evaluation metrics."""
    __tablename__ = "historical_backtest_runs"
    id = Column(Integer, primary_key=True)
    competition = Column(String(80), nullable=False, index=True)
    season = Column(String(20), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    training_matches = Column(Integer, nullable=False)
    test_matches_available = Column(Integer, nullable=False)
    test_matches_evaluated = Column(Integer, nullable=False)
    cutoff_date = Column(DateTime, nullable=False)
    metrics_json = Column(Text, nullable=False)
    status = Column(String(60), nullable=False, default="chronological_holdout_research")


class BetPlacement(Base):
    """User-entered record of a wager actually placed; never inferred from a suggestion."""
    __tablename__ = "bet_placements"
    id = Column(Integer, primary_key=True)
    event_id = Column(String(160), nullable=False, index=True)
    event = Column(String(240), nullable=False)
    league = Column(String(80), nullable=True, index=True)
    market = Column(String(40), nullable=False)
    selection = Column(String(80), nullable=False)
    line = Column(Float, nullable=True)
    bookmaker = Column(String(40), nullable=False, default="sisal")
    odds = Column(Float, nullable=False)
    stake = Column(Float, nullable=False)
    placed_at = Column(DateTime, nullable=False, index=True)
    kickoff = Column(DateTime, nullable=True, index=True)
    status = Column(String(20), nullable=False, default="open", index=True)
    result = Column(String(20), nullable=True)
    profit = Column(Float, nullable=True)
    settled_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)


class ProviderDailyUsage(Base):
    """Persistent daily provider-call reservations, shared across service restarts."""
    __tablename__ = "provider_daily_usage"
    __table_args__ = (UniqueConstraint("provider", "usage_date", name="uq_provider_daily_usage"),)
    id = Column(Integer, primary_key=True)
    provider = Column(String(80), nullable=False, index=True)
    usage_date = Column(String(10), nullable=False, index=True)
    calls = Column(Integer, nullable=False, default=0)


class DossierCache(Base):
    """Persistent shared cache for pre-match dossiers across workers and restarts."""
    __tablename__ = "dossier_cache"
    __table_args__ = (UniqueConstraint("match_id", name="uq_dossier_cache_match_id"),)
    id = Column(Integer, primary_key=True)
    match_id = Column(Integer, nullable=False, index=True)
    match_signature = Column(String(64), nullable=False, index=True)
    payload_json = Column(Text, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, nullable=False)


class ProviderMonthlyUsage(Base):
    """Persistent monthly reservations for providers with a fixed monthly allowance."""
    __tablename__ = "provider_monthly_usage"
    __table_args__ = (UniqueConstraint("provider", "usage_month", name="uq_provider_monthly_usage"),)
    id = Column(Integer, primary_key=True)
    provider = Column(String(80), nullable=False, index=True)
    usage_month = Column(String(7), nullable=False, index=True)
    calls = Column(Integer, nullable=False, default=0)


class ProviderProbeStatus(Base):
    """Latest durable health check for each external provider."""
    __tablename__ = "provider_probe_status"
    provider = Column(String(80), primary_key=True)
    status = Column(String(32), nullable=False)
    checked_at = Column(DateTime, nullable=False, index=True)
    payload_json = Column(Text, nullable=False)


class PredictionArchive(Base):
    """Append-only snapshot of a model prediction and the exact evidence used."""
    __tablename__ = "prediction_archive"
    __table_args__ = (UniqueConstraint("fingerprint", name="uq_prediction_archive_fingerprint"),)
    id = Column(Integer, primary_key=True)
    fingerprint = Column(String(64), nullable=False, index=True)
    event_id = Column(String(160), nullable=False, index=True)
    competition = Column(String(8), nullable=False, index=True)
    home_team = Column(String(120), nullable=False)
    away_team = Column(String(120), nullable=False)
    kickoff = Column(DateTime, nullable=True, index=True)
    market = Column(String(40), nullable=False)
    probabilities_json = Column(Text, nullable=False)
    model_name = Column(String(80), nullable=False)
    model_version = Column(String(80), nullable=False)
    model_run_id = Column(Integer, ForeignKey("historical_model_runs.id"), nullable=True, index=True)
    data_provenance_json = Column(Text, nullable=False)
    input_hash = Column(String(64), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)


class PredictionOutcome(Base):
    """Append-only observed outcome linked to an archived prediction."""
    __tablename__ = "prediction_outcomes"
    __table_args__ = (UniqueConstraint("prediction_id", name="uq_prediction_outcome_prediction"),)
    id = Column(Integer, primary_key=True)
    prediction_id = Column(Integer, ForeignKey("prediction_archive.id"), nullable=False, index=True)
    actual_outcome = Column(String(16), nullable=False)
    source = Column(String(160), nullable=False)
    source_reference = Column(String(500), nullable=False)
    observed_at = Column(DateTime, default=datetime.utcnow, nullable=False)
