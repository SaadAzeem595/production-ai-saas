"""Parse database settings without putting the input in diagnostics."""

import os
from pathlib import Path

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

LOOPBACK = {"localhost", "127.0.0.1", "::1"}


class DatabaseConfigurationError(ValueError):
    """Safe configuration error for startup and the migration runner."""


def parse_database_url(value: str) -> URL:
    try:
        url = make_url(value.strip())
    except (ArgumentError, ValueError):
        raise DatabaseConfigurationError("Invalid PostgreSQL connection URL.") from None
    if (
        url.drivername not in {"postgresql", "postgres", "postgresql+psycopg"}
        or not all((url.host, url.username, url.password, url.database))
        or (url.port is not None and not 1 <= url.port <= 65535)
        or url.query.keys() - {"sslmode", "sslrootcert"}
        or any(not isinstance(option, str) for option in url.query.values())
    ):
        raise DatabaseConfigurationError("Invalid PostgreSQL connection settings.")
    sslmode = url.query.get("sslmode", "disable")
    if sslmode == "disable" and url.host in LOOPBACK and not url.query.get("sslrootcert"):
        return url.set(drivername="postgresql+psycopg").update_query_dict({"sslmode": "disable"})
    if sslmode != "verify-full":
        raise DatabaseConfigurationError("PostgreSQL requires verified TLS outside loopback.")
    certificate = url.query.get("sslrootcert")
    if not certificate or (
        certificate != "system" and not (
            Path(certificate).is_absolute() and Path(certificate).is_file()
        )
    ):
        raise DatabaseConfigurationError("Configure a trusted PostgreSQL root certificate.")
    return url.set(drivername="postgresql+psycopg")


def runtime_database_url() -> URL | None:
    value = os.getenv("DATABASE_URL", "").strip()
    return parse_database_url(value) if value else None
