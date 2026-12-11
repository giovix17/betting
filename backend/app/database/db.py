from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.database.models import Base


_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
if _is_sqlite:
    database_part = settings.DATABASE_URL.removeprefix("sqlite:///")
    if database_part and database_part != ":memory:" and not database_part.startswith("/"):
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


def init_db():
    Base.metadata.create_all(bind=engine)
