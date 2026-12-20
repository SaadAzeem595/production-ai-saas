"""Pool ownership, transaction cleanup and safe diagnostics."""

import logging
import os
from collections.abc import Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from time import monotonic
from uuid import uuid4

from psycopg.errors import ConnectionTimeout
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import DBAPIError, SQLAlchemyError, TimeoutError
from sqlalchemy.orm import Session, sessionmaker
from starlette.concurrency import run_in_threadpool

from database.settings import parse_database_url, runtime_database_url, DatabaseConfigurationError

logger = logging.getLogger(__name__)


class DatabaseUnavailable(RuntimeError):
    """Database failure without driver details or statement parameters."""

    def __init__(self, category: str):
        super().__init__("The identity store is temporarily unavailable.")
        self.category = category


def failure_category(error: SQLAlchemyError) -> str:
    if isinstance(error, TimeoutError):
        return "pool_timeout"
    if isinstance(error, DBAPIError):
        if isinstance(error.orig, ConnectionTimeout):
            return "connection_timeout"
        state = getattr(error.orig, "sqlstate", None)
        if state == "57014":
            return "statement_timeout"
        if state == "55P03":
            return "lock_timeout"
        if state == "40P01" or state == "40001":
            return "transaction_conflict"
        if state is None or state.startswith("08") or error.connection_invalidated:
            return "connection_failure"
    return "transaction_failure"


class Database:
    def __init__(self, engine: Engine, sessions: Callable[[], Session] | None = None):
        self.engine = engine
        self.sessions = sessions if sessions is not None else sessionmaker(bind=engine)

    @contextmanager
    def transaction(self) -> Iterator[Session]:
        started = monotonic()
        try:
            with self.sessions() as session, session.begin():
                session.execute(text("""
                    SELECT pg_catalog.set_config('search_path', 'pg_catalog', true),
                           pg_catalog.set_config('statement_timeout', '3s', true),
                           pg_catalog.set_config('lock_timeout', '1s', true),
                           pg_catalog.set_config('idle_in_transaction_session_timeout', '5s', true)
                """))
                yield session
        except SQLAlchemyError as error:
            category = failure_category(error)
            logger.warning(
                "Identity database failure category=%s request_id=%s duration_ms=%d",
                category, uuid4().hex, (monotonic() - started) * 1000,
            )
            raise DatabaseUnavailable(category) from None

    def health(self) -> str:
        try:
            with self.transaction() as session:
                session.execute(text("SELECT 1"))
        except DatabaseUnavailable:
            return "unavailable"
        return "ready"

    def close(self) -> None:
        self.engine.dispose()


def pool(url):
    return None if url is None else Database(create_engine(
        url, pool_size=2, max_overflow=0, pool_timeout=2, pool_pre_ping=True,
        connect_args={"connect_timeout": 3, "options": "", "gssencmode": "disable"},
        isolation_level="READ COMMITTED",
        hide_parameters=True, echo=False,
    ))


@asynccontextmanager
async def database_lifespan(app):
    url = runtime_database_url()
    if url and os.getenv("APP_ISOLATED_MODE")=="true" and url.username.split(".")[0]!="nutrition_identity":
        raise DatabaseConfigurationError("Restricted runtime database role required.")
    hook = os.getenv("FULFILLMENT_DATABASE_URL", "").strip()
    receiver = parse_database_url(hook) if hook else None
    if receiver and (not url or receiver.username.split(".")[0] != "nutrition_fulfillment"
                     or (receiver.host,receiver.port,receiver.database) != (url.host,url.port,url.database)):
        raise DatabaseConfigurationError("Invalid payment receiver database.")
    database = pool(url)
    fulfillment = pool(receiver)
    app.state.database = database
    app.state.fulfillment = fulfillment
    try:
        yield
    finally:
        app.state.fulfillment = None
        if fulfillment:
            await run_in_threadpool(fulfillment.close)
        app.state.database = None
        if database is not None:
            await run_in_threadpool(database.close)


def database_health(database: Database | None) -> str:
    return "disabled" if database is None else database.health()
