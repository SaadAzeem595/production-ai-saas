import json
from unittest.mock import MagicMock

import pytest
from psycopg.errors import ConnectionTimeout
from sqlalchemy.exc import OperationalError, TimeoutError

from database.migrate import migration_target, run_migration
from database.session import Database, DatabaseUnavailable, database_health, failure_category
from database.settings import DatabaseConfigurationError, parse_database_url


@pytest.mark.parametrize("dsn", [
    "sqlite:///tmp.db",
    "postgresql://user:private-marker@remote.test/db",
    "postgresql://user:private-marker@remote.test/db?sslmode=require",
    "postgresql://user:private-marker@remote.test/db?sslmode=verify-full",
    "postgresql://user:private-marker@remote.test/db?sslmode=verify-full&sslrootcert=system&host=other",
    "postgresql://user@localhost/db",
    "postgresql://user:private-marker@localhost:invalid/db",
    "postgresql://user:private-marker@localhost:65536/db",
    "postgresql://user:private-marker@localhost/db?sslmode=disable&sslmode=require",
])
def test_invalid_configuration_is_sanitized(dsn):
    with pytest.raises(DatabaseConfigurationError) as failure:
        parse_database_url(dsn)
    assert "private-marker" not in str(failure.value)


def test_remote_connection_preserves_certificate_verification_and_literal_password():
    url = parse_database_url(
        "postgresql://user:synthetic%40marker@remote.test:5432/db"
        "?sslmode=verify-full&sslrootcert=system"
    )
    assert url.drivername == "postgresql+psycopg"
    assert url.password == "synthetic@marker"
    assert url.query["sslmode"] == "verify-full"


def test_inventory_is_checked_before_opening_a_connection(tmp_path, monkeypatch):
    inventory = tmp_path / "targets.json"
    inventory.write_text(json.dumps({"test": {
        "environment": "test", "host": "127.0.0.1", "port": 5432, "database": "fixture",
        "login": "nutrition_migrator", "marker": "task03-SyntheticMarker",
    }}))
    dsn = "postgresql://nutrition_migrator:synthetic@127.0.0.1/fixture"
    assert migration_target(parse_database_url(dsn), inventory, "test") == "task03-SyntheticMarker"
    engine = MagicMock()
    monkeypatch.setattr("database.migrate.create_engine", engine)
    with pytest.raises(DatabaseConfigurationError):
        run_migration("upgrade", dsn.replace("/fixture", "/unapproved"), inventory, "test")
    engine.assert_not_called()
    with pytest.raises(DatabaseConfigurationError):
        run_migration("downgrade", dsn, inventory, "test")
    engine.assert_not_called()


def test_success_failure_and_close_are_sanitized(caplog):
    engine, sessions = MagicMock(), MagicMock()
    database = Database(engine, sessions)
    assert database_health(None) == "disabled"
    assert database_health(database) == "ready"
    session = sessions.return_value.__enter__.return_value
    session.execute.side_effect = OperationalError("SELECT private-marker", {"secret": "private-marker"}, OSError())
    with pytest.raises(DatabaseUnavailable) as failure:
        with database.transaction():
            pytest.fail("An unavailable database must not run the operation")
    assert failure.value.category == "connection_failure"
    assert database_health(database) == "unavailable"
    assert "private-marker" not in caplog.text + str(failure.value)
    assert "connection_failure" in caplog.text
    assert session.begin.return_value.__exit__.called
    database.close()
    engine.dispose.assert_called_once()


@pytest.mark.parametrize(("state", "category"), [
    ("57014", "statement_timeout"), ("55P03", "lock_timeout"),
    ("40001", "transaction_conflict"), ("23505", "transaction_failure"),
])
def test_database_failure_categories(state, category):
    error = OSError()
    error.sqlstate = state
    assert failure_category(OperationalError(None, None, error)) == category
    assert failure_category(TimeoutError()) == "pool_timeout"


def test_driver_connection_timeout_has_a_separate_category():
    error = OperationalError(None, None, ConnectionTimeout("synthetic private marker"))
    assert failure_category(error) == "connection_timeout"
