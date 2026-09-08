import datetime
from sqlalchemy import Column, String, Float, Integer, DateTime, ForeignKey
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class Match(Base):
    __tablename__ = "matches"
    id = Column(String, primary_key=True)
    competition = Column(String, index=True)
    season = Column(String)
    date = Column(String)
    kickoff = Column(DateTime)
    home_team = Column(String, index=True)
    away_team = Column(String, index=True)
    status = Column(String, default="SCHEDULED")
    data_confidence = Column(Float, default=100.0)
    lineups_status = Column(String, default="PROBABLE")

    odds = relationship("Odds", back_populates="match", cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="match", cascade="all, delete-orphan")

class Odds(Base):
    __tablename__ = "odds"
    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String, ForeignKey("matches.id"), index=True)
    bookmaker = Column(String, index=True)
    market = Column(String, index=True)
    selection = Column(String)
    line = Column(Float, nullable=True)
    odds = Column(Float, nullable=False)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    freshness = Column(String, default="VERY_FRESH")
    confidence = Column(Float, default=95.0)

    match = relationship("Match", back_populates="odds")

class Prediction(Base):
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True, autoincrement=True)
    match_id = Column(String, ForeignKey("matches.id"), index=True)
    market = Column(String, index=True)
    selection = Column(String)
    line = Column(Float, nullable=True)
    model_probability = Column(Float, nullable=False)
    fair_odds = Column(Float, nullable=False)
    bookmaker_odds = Column(Float, nullable=False)
    implied_probability = Column(Float, nullable=False)
    edge = Column(Float, nullable=False)
    ev = Column(Float, nullable=False)
    value_score = Column(Float, nullable=False)
    confidence = Column(Float, nullable=False)
    risk = Column(Float, nullable=False)
    robustness = Column(String, default="MODERATE")
    recommendation = Column(String, default="NO BET")

    match = relationship("Match", back_populates="predictions")
