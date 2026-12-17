"""Explicit, nonproduction-only Alembic runner."""

import argparse
import json
import os
import re
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.util import CommandError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from database.settings import DatabaseConfigurationError, parse_database_url

MIGRATOR = "nutrition_migrator"
RUNTIME = "nutrition_identity"
MIGRATION_SCHEMA = "nutrition_migrations"
MIGRATION_LOCK = 98043026638301
MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def migration_target(url, inventory: Path, target_name: str) -> str:
    try:
        target = json.loads(inventory.read_text(encoding="utf-8"))[target_name]
        marker = target["marker"]
        valid = (
            target["environment"] in {"development", "test", "staging"}
            and target["host"] == url.host
            and target["port"] == (url.port or 5432)
            and target["database"] == url.database
            and target["login"] == url.username
            and (url.username == MIGRATOR or url.username.startswith(MIGRATOR + "."))
            and re.fullmatch(r"task03-[A-Za-z0-9_-]{12,96}", marker)
        )
    except (OSError, ValueError, KeyError, TypeError):
        valid = False
    if not valid:
        raise DatabaseConfigurationError("The migration destination is not in the nonproduction inventory.")
    return marker


def run_migration(action: str, dsn: str, inventory: Path, target_name: str) -> None:
    if action not in {"upgrade", "current"}:
        raise DatabaseConfigurationError("Unsupported migration action.")
    url = parse_database_url(dsn)
    marker = migration_target(url, inventory, target_name)
    engine = create_engine(
        url, poolclass=NullPool,
        connect_args={"connect_timeout": 3, "options": "", "gssencmode": "disable"},
        hide_parameters=True, echo=False,
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("SET LOCAL search_path TO pg_catalog")
            connection.exec_driver_sql("SET LOCAL lock_timeout TO '5s'")
            connection.exec_driver_sql("SET LOCAL statement_timeout TO '30s'")
            target = connection.execute(text("""
                SELECT pg_catalog.current_database(), CURRENT_USER,
                       pg_catalog.current_setting('nutrition.migration_target', true),
                       r.rolsuper, r.rolbypassrls, r.rolcreaterole, r.rolcreatedb,
                       EXISTS (
                           SELECT 1 FROM pg_catalog.pg_roles AS runtime
                           WHERE runtime.rolname = :runtime
                             AND runtime.rolcanlogin AND NOT (
                                 runtime.rolsuper OR runtime.rolbypassrls
                                 OR runtime.rolcreaterole OR runtime.rolcreatedb
                             )
                             AND NOT EXISTS (
                                 SELECT 1 FROM pg_catalog.pg_auth_members WHERE member = runtime.oid
                             )
                             AND NOT pg_catalog.has_database_privilege(
                                 runtime.oid, pg_catalog.current_database(), 'CREATE'
                             )
                             AND NOT EXISTS (
                                 SELECT 1 FROM pg_catalog.pg_namespace AS ns
                                 WHERE ns.nspname = 'public'
                                   AND pg_catalog.has_schema_privilege(runtime.oid, ns.oid, 'CREATE')
                             )
                       )
                FROM pg_catalog.pg_roles AS r
                WHERE r.rolname = CURRENT_USER
            """), {"runtime": RUNTIME}).one()
            if tuple(target) != (url.database, MIGRATOR, marker, False, False, False, False, True):
                raise DatabaseConfigurationError("The database migration roles or target marker did not match.")
            if action == "upgrade":
                acquired = connection.scalar(text(
                    "SELECT pg_catalog.pg_try_advisory_xact_lock(:key)"
                ), {"key": MIGRATION_LOCK})
                if not acquired:
                    raise DatabaseConfigurationError("A database migration is already running.")
                connection.exec_driver_sql(f"CREATE SCHEMA IF NOT EXISTS {MIGRATION_SCHEMA}")
                connection.exec_driver_sql(f"REVOKE ALL ON SCHEMA {MIGRATION_SCHEMA} FROM PUBLIC")
            config = Config()
            config.set_main_option("script_location", str(MIGRATIONS_DIR))
            config.attributes["connection"] = connection
            if action == "upgrade":
                command.upgrade(config, "head")
            else:
                command.current(config)
    finally:
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["upgrade", "current"])
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--target", required=True)
    args = parser.parse_args()
    try:
        run_migration(args.action, os.getenv("DATABASE_DIRECT_URL", ""), args.inventory, args.target)
    except DatabaseConfigurationError as error:
        parser.exit(1, f"{error}\n")
    except (SQLAlchemyError, CommandError):
        parser.exit(1, "The database migration failed. Review the isolated target and revision.\n")


if __name__ == "__main__":
    main()
