from sqlalchemy import create_engine, inspect, text

from app.database import db as database_module


def test_match_provenance_migration_adds_columns_to_existing_database(monkeypatch):
    legacy_engine = create_engine("sqlite:///:memory:")
    with legacy_engine.begin() as connection:
        connection.execute(text("CREATE TABLE matches (id INTEGER PRIMARY KEY)"))

    monkeypatch.setattr(database_module, "engine", legacy_engine)
    database_module._migrate_match_provenance()

    columns = {column["name"] for column in inspect(legacy_engine).get_columns("matches")}
    assert {"id", "source", "source_updated_at"} <= columns
    legacy_engine.dispose()


def test_match_provenance_migration_is_idempotent(monkeypatch):
    legacy_engine = create_engine("sqlite:///:memory:")
    with legacy_engine.begin() as connection:
        connection.execute(text("CREATE TABLE matches (id INTEGER PRIMARY KEY, source VARCHAR(120))"))

    monkeypatch.setattr(database_module, "engine", legacy_engine)
    database_module._migrate_match_provenance()
    database_module._migrate_match_provenance()

    columns = [column["name"] for column in inspect(legacy_engine).get_columns("matches")]
    assert columns.count("source") == 1
    assert "source_updated_at" in columns
    legacy_engine.dispose()
