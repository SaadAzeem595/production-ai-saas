import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from psycopg import errors, sql
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from database import migrate
from database.identity import IdentityRepository, authenticated_identity_repository
from database.session import Database, DatabaseUnavailable
from database.settings import DatabaseConfigurationError
from server_auth import ClerkVerifier, Principal

ORIGIN = "https://app.example.test"
ISSUER = "https://clerk.example.test"


def principal(subject, issuer=ISSUER):
    return Principal(issuer, subject, "sess_synthetic", int(time.time()) + 120)


def upgrade(target, action="upgrade"):
    migrate.run_migration(action, target.migrator.render_as_string(hide_password=False),
                          target.inventory, target.name)


@pytest.fixture(scope="module")
def target(postgres_cluster):
    target = postgres_cluster.new_target("identity_test")
    upgrade(target)
    return target


@pytest.fixture(scope="module")
def database(target):
    store = Database(create_engine(target.runtime, pool_size=2, max_overflow=0,
                                   pool_timeout=2, pool_pre_ping=True, hide_parameters=True))
    yield store
    store.close()


def test_identity_repeat_and_distinct_issuer(database):
    user = IdentityRepository(database, principal("user_first"))
    assert user.lookup() is None
    created = user.provision()
    assert isinstance(created, UUID)
    assert user.provision() == user.lookup() == created
    other_issuer = IdentityRepository(database, principal("user_first", "https://other.example.test"))
    assert other_issuer.provision() != created


def test_concurrent_provisioning(database, monkeypatch):
    original = IdentityRepository._bind_identity
    barrier = Barrier(2, timeout=8)
    sessions = set()

    def arrive(repository, session):
        original(repository, session)
        sessions.add(session.scalar(text("SELECT pg_backend_pid()")))
        barrier.wait()

    monkeypatch.setattr(IdentityRepository, "_bind_identity", arrive)
    repository = IdentityRepository(database, principal("user_concurrent"))
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(repository.provision) for _ in range(2)]
        assert first.result() == second.result()
    assert len(sessions) == 2


def test_rollback_and_row_security_on_reused_connection(target):
    database = Database(create_engine(target.runtime, pool_size=1, max_overflow=0, hide_parameters=True))
    pids = set()
    first = IdentityRepository(database, principal("user_row_a"))
    second = IdentityRepository(database, principal("user_row_b"))
    try:
        first.provision()
        second.provision()
        with database.transaction() as session:
            pids.add(session.scalar(text("SELECT pg_backend_pid()")))
            assert session.scalar(text("SELECT count(*) FROM nutrition_identity.users")) == 0
        for repository in (first, second):
            with database.transaction() as session:
                repository._bind_identity(session)
                pids.add(session.scalar(text("SELECT pg_backend_pid()")))
                assert session.scalars(text(
                    "SELECT clerk_subject FROM nutrition_identity.users"
                )).all() == [repository.principal.subject]
        assert len(pids) == 1
        with pytest.raises(DatabaseUnavailable):
            with database.transaction() as session:
                first._bind_identity(session)
                session.execute(text("""
                    INSERT INTO nutrition_identity.users (clerk_issuer, clerk_subject)
                    VALUES (:issuer, 'user_forbidden')
                """), {"issuer": ISSUER})
        rolled_back = IdentityRepository(database, principal("user_rollback"))
        with pytest.raises(RuntimeError, match="synthetic rollback"):
            with database.transaction() as session:
                rolled_back._bind_identity(session)
                session.execute(text("""
                    INSERT INTO nutrition_identity.users (clerk_issuer, clerk_subject)
                    VALUES (:issuer, 'user_rollback')
                """), {"issuer": ISSUER})
                raise RuntimeError("synthetic rollback")
        assert rolled_back.lookup() is None
        for command in (
            "UPDATE nutrition_identity.users SET clerk_subject = 'user_changed'",
            "DELETE FROM nutrition_identity.users",
            "TRUNCATE nutrition_identity.users",
            "SELECT * FROM nutrition_migrations.alembic_version",
        ):
            with pytest.raises(DBAPIError) as failure:
                with database.engine.begin() as connection:
                    connection.exec_driver_sql(command)
            assert failure.value.orig.sqlstate == "42501"
    finally:
        database.close()


def test_verified_http_identity_and_denial_before_checkout(database, monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = ClerkVerifier(ISSUER, [ORIGIN])
    monkeypatch.setattr(verifier, "_download_keys", lambda: {"test": key.public_key()})
    app = FastAPI()
    app.state.clerk = verifier
    app.state.database = database

    @app.post("/provision")
    def provision(repository: IdentityRepository = Depends(authenticated_identity_repository)):
        return {"id": repository.provision()}

    def token(subject, expiry):
        now = int(time.time())
        return jwt.encode(
            {"iss": ISSUER, "sub": subject, "sid": "sess_fixture", "azp": ORIGIN,
             "exp": expiry, "nbf": now, "iat": now},
            key, algorithm="RS256", headers={"kid": "test"},
        )

    checkouts = []
    from sqlalchemy import event

    def record(*args):
        checkouts.append(None)

    event.listen(database.engine, "checkout", record)
    try:
        with TestClient(app, base_url=ORIGIN) as client:
            assert client.post("/provision").status_code == 401
            client.cookies.set("__session", token("user_http_a", int(time.time()) - 60))
            assert client.post("/provision", headers={"Origin": ORIGIN}).status_code == 401
            client.cookies.set("__session", token("user_http_a", int(time.time()) + 60))
            assert client.post("/provision", headers={"Origin": "https://wrong.example.test"}).status_code == 403
            assert checkouts == []
            first = client.post("/provision?user_id=user_http_b", headers={"Origin": ORIGIN},
                                json={"user_id": "user_http_b"}).json()["id"]
            assert str(IdentityRepository(database, principal("user_http_a")).lookup()) == first
            assert IdentityRepository(database, principal("user_http_b")).lookup() is None
            client.cookies.set("__session", token("user_http_b", int(time.time()) + 60))
            assert client.post("/provision", headers={"Origin": ORIGIN}).json()["id"] != first
    finally:
        event.remove(database.engine, "checkout", record)


def test_migration_repeat_uniqueness_and_browser_grants(postgres_cluster, target, database):
    IdentityRepository(database, principal("user_migrated")).provision()
    upgrade(target)
    upgrade(target, "current")
    with postgres_cluster.admin(target.name) as admin:
        assert admin.execute("SELECT version_num FROM nutrition_migrations.alembic_version").fetchone() == (
            "0001_identity",
        )
        assert admin.execute("""
            SELECT tablename FROM pg_tables WHERE schemaname = 'nutrition_identity'
        """).fetchall() == [("users",)]
        for role in ("anon", "authenticated", "service_role"):
            assert not admin.execute("SELECT has_schema_privilege(%s, %s, 'USAGE')",
                                     (role, "nutrition_identity")).fetchone()[0]
            assert not admin.execute("SELECT has_schema_privilege(%s, %s, 'USAGE')",
                                     (role, "nutrition_migrations")).fetchone()[0]
        with pytest.raises(errors.UniqueViolation):
            admin.execute("""
                INSERT INTO nutrition_identity.users (clerk_issuer, clerk_subject)
                VALUES (%s, 'user_migrated')
            """, (ISSUER,))


def test_migration_failure_rolls_back_ddl(postgres_cluster, tmp_path, monkeypatch):
    target = postgres_cluster.new_target("identity_failed")
    scripts = tmp_path / "migrations"
    shutil.copytree(migrate.MIGRATIONS_DIR, scripts, ignore=shutil.ignore_patterns("__pycache__"))
    (scripts / "versions" / "0002_failure.py").write_text(
        'from alembic import op\nrevision = "0002_failure"\ndown_revision = "0001_identity"\n'
        'def upgrade():\n    op.execute("SELECT 1 / 0")\n', encoding="utf-8",
    )
    monkeypatch.setattr(migrate, "MIGRATIONS_DIR", scripts)
    with pytest.raises(DBAPIError):
        upgrade(target)
    with postgres_cluster.admin(target.name) as admin:
        assert admin.execute("SELECT to_regnamespace('nutrition_identity')").fetchone() == (None,)
        assert admin.execute("SELECT to_regnamespace('nutrition_migrations')").fetchone() == (None,)


def test_server_marker_mismatch_prevents_ddl(postgres_cluster):
    target = postgres_cluster.new_target("identity_wrong_marker")
    with postgres_cluster.admin() as admin:
        admin.execute("ALTER DATABASE identity_wrong_marker RESET nutrition.migration_target")
    with pytest.raises(DatabaseConfigurationError, match="marker"):
        upgrade(target)
    with postgres_cluster.admin(target.name) as admin:
        assert admin.execute("SELECT to_regnamespace('nutrition_identity')").fetchone() == (None,)


def test_isolated_database_copy_preserves_identity_and_revision(postgres_cluster):
    source = postgres_cluster.new_target("identity_recovery_source")
    upgrade(source)
    database = Database(create_engine(source.runtime, hide_parameters=True))
    try:
        identity = principal("user_recovery")
        user_id = IdentityRepository(database, identity).provision()
    finally:
        database.close()
    # Exercise an isolated server-side database copy. Hosted backup/PITR is a separate drill.
    with postgres_cluster.admin() as admin:
        admin.execute(sql.SQL("CREATE DATABASE identity_recovery_copy TEMPLATE {} OWNER {}").format(
            sql.Identifier(source.name), sql.Identifier(migrate.MIGRATOR),
        ))
    restored = Database(create_engine(source.runtime.set(database="identity_recovery_copy"), hide_parameters=True))
    try:
        assert IdentityRepository(restored, identity).lookup() == user_id
        assert IdentityRepository(restored, principal("user_other")).lookup() is None
    finally:
        restored.close()
    with postgres_cluster.admin("identity_recovery_copy") as admin:
        assert admin.execute("SELECT version_num FROM nutrition_migrations.alembic_version").fetchone() == (
            "0001_identity",
        )


def test_real_statement_and_pool_timeouts_release_sessions(target):
    store = Database(create_engine(target.runtime, pool_size=1, max_overflow=0,
                                   pool_timeout=0.1, hide_parameters=True))
    try:
        with store.transaction():
            with pytest.raises(DatabaseUnavailable) as failure:
                with store.transaction():
                    pytest.fail("A second checkout must wait for the only connection")
            assert failure.value.category == "pool_timeout"
        with pytest.raises(DatabaseUnavailable) as failure:
            with store.transaction() as session:
                session.execute(text("SET LOCAL statement_timeout TO '50ms'"))
                session.execute(text("SELECT pg_sleep(0.2)"))
        assert failure.value.category == "statement_timeout"
        assert store.health() == "ready"
        assert store.engine.pool.checkedout() == 0
    finally:
        store.close()
