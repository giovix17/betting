from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database.models import Base


_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
if _is_sqlite:
    database_part = settings.DATABASE_URL.removeprefix("sqlite:///")
    if database_part and database_part != ":memory:":
        Path(database_part).parent.mkdir(parents=True, exist_ok=True)

engine_options = {"pool_pre_ping": True}
if _is_sqlite:
    engine_options["connect_args"] = {"check_same_thread": False}

engine = create_engine(settings.DATABASE_URL, **engine_options)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _migrate_odds_snapshot_provenance():
    """Add provenance columns to existing databases without destructive migration."""
    inspector = inspect(engine)
    if "odds_snapshots" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("odds_snapshots")}
    additions = {
        "bookmaker_country": "VARCHAR(16)",
        "is_exchange": "BOOLEAN NOT NULL DEFAULT FALSE",
        "derived_from": "VARCHAR(120)",
        "suspension_known": "BOOLEAN NOT NULL DEFAULT FALSE",
        "playable_it": "BOOLEAN NOT NULL DEFAULT FALSE",
    }
    with engine.begin() as connection:
        for name, sql_type in additions.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE odds_snapshots ADD COLUMN {name} {sql_type}"))



def _migrate_match_provenance():
    """Add fixture source and source timestamp to existing databases."""
    inspector = inspect(engine)
    if "matches" not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns("matches")}
    additions = {
        "source": "VARCHAR(120)",
        "source_updated_at": "TIMESTAMP",
    }
    with engine.begin() as connection:
        for name, sql_type in additions.items():
            if name not in existing:
                connection.execute(text(f"ALTER TABLE matches ADD COLUMN {name} {sql_type}"))


def init_db():
    Base.metadata.create_all(bind=engine)
    _migrate_odds_snapshot_provenance()
    _migrate_match_provenance()
