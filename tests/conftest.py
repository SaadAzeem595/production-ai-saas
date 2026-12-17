"""Opt-in disposable localhost PostgreSQL. No external test DSN is accepted."""

import json
import os
import secrets
import socket
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import psycopg
import pytest
from psycopg import sql
from sqlalchemy.engine import URL

from database.migrate import MIGRATOR, RUNTIME


def pytest_addoption(parser):
    parser.addoption("--postgres-bin", type=Path, help="Directory containing initdb, pg_ctl and postgres.")


@pytest.fixture(scope="session")
def postgres_cluster(pytestconfig, tmp_path_factory):
    binary = pytestconfig.getoption("--postgres-bin")
    if binary is None:
        pytest.skip("Pass --postgres-bin to start a disposable localhost PostgreSQL cluster.")
    binary = binary.resolve()
    directory = tmp_path_factory.mktemp("nutrition-postgres")
    data = directory / "data"
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PG")}
    password = secrets.token_hex(24)
    password_file = directory / "init-password"
    password_file.write_text(password + "\n", encoding="utf-8")
    suffix = ".exe" if os.name == "nt" else ""

    def run(program, *arguments):
        result = subprocess.run(
            [str((binary / (program + suffix)).resolve()), *map(str, arguments)],
            cwd=directory, env=env, capture_output=True, timeout=150, shell=False,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if result.returncode:
            pytest.fail(
                f"Disposable PostgreSQL {program} failed ({result.returncode}): "
                f"{result.stderr.decode(errors='replace').strip()}"
            )

    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    try:
        run("initdb", "-D", data, "-U", "fixture_admin", "--auth=scram-sha-256",
            "--pwfile", password_file, "--encoding=UTF8", "--no-locale")
    finally:
        password_file.unlink(missing_ok=True)

    admin_settings = {
        "host": "127.0.0.1", "port": port, "user": "fixture_admin", "password": password,
        "sslmode": "disable", "connect_timeout": 3,
    }
    runtime_password = secrets.token_hex(24)
    migrator_password = secrets.token_hex(24)

    role_password = secrets.token_hex(24)

    def admin(database="postgres"):
        return psycopg.connect(**admin_settings, dbname=database, autocommit=True)

    def new_target(name):
        marker = "task03-" + secrets.token_hex(16)
        with admin() as connection:
            connection.execute(sql.SQL("CREATE DATABASE {} OWNER {}").format(
                sql.Identifier(name), sql.Identifier(MIGRATOR),
            ))
            connection.execute(sql.SQL("ALTER DATABASE {} SET nutrition.migration_target TO {}").format(
                sql.Identifier(name), sql.Literal(marker),
            ))
        inventory = directory / f"{name}.json"
        inventory.write_text(json.dumps({name: {
            "environment": "test", "host": "127.0.0.1", "port": port,
            "database": name, "login": MIGRATOR, "marker": marker,
        }}), encoding="utf-8")
        return SimpleNamespace(
            name=name, inventory=inventory,
            role=lambda login: URL.create("postgresql+psycopg", login, role_password,
                "127.0.0.1", port, name, query={"sslmode":"disable"}),
            migrator=URL.create("postgresql", MIGRATOR, migrator_password, "127.0.0.1", port, name),
            runtime=URL.create(
                "postgresql+psycopg", RUNTIME, runtime_password, "127.0.0.1", port, name,
                query={"sslmode": "disable"},
            ),
        )

    options = [] if os.name == "nt" else ["-c", "unix_socket_directories="]
    with (directory / "postgres.log").open("wb") as server_log:
        server = subprocess.Popen(
            [str((binary / ("postgres" + suffix)).resolve()), "-D", str(data),
             "-h", "127.0.0.1", "-p", str(port), *options],
            cwd=directory, env=env, stdout=server_log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                with admin():
                    break
            except psycopg.OperationalError:
                if server.poll() is not None or time.monotonic() >= deadline:
                    pytest.fail("Disposable PostgreSQL did not start. Check the fixture's postgres.log.")
                time.sleep(0.1)
        with admin() as connection:
            for name, secret in ((MIGRATOR, migrator_password), (RUNTIME, runtime_password),
                                 ("nutrition_operator",role_password),("nutrition_fulfillment",role_password)):
                connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(name), sql.Literal(secret),
                ))
            for name in ("anon", "authenticated", "service_role"):
                connection.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(name)))
            print("Disposable PostgreSQL", connection.execute("SHOW server_version").fetchone()[0])
        yield SimpleNamespace(admin=admin, new_target=new_target)
    finally:
        if server.poll() is None:
            try:
                run("pg_ctl", "-D", data, "-w", "-t", 120, "-m", "fast", "stop")
            finally:
                if server.poll() is None:
                    server.terminate()
                server.wait(timeout=10)


@pytest.fixture
def billing_target(postgres_cluster):
    from database.migrate import run_migration

    target = postgres_cluster.new_target("billing_" + secrets.token_hex(6))
    run_migration("upgrade", target.migrator.render_as_string(hide_password=False),
                  target.inventory, target.name)
    return target
