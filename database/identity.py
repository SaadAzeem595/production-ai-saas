"""Identity lookup and provisioning bound to Task 02's verified principal."""

from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import Column, DateTime, MetaData, Table, Text, Uuid, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from database.session import Database, DatabaseUnavailable
from server_auth import Principal, authenticated_user

users = Table(
    "users", MetaData(),
    Column("id", Uuid, primary_key=True, server_default=text("pg_catalog.gen_random_uuid()")),
    Column("clerk_issuer", Text, nullable=False),
    Column("clerk_subject", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False, server_default=text("pg_catalog.now()")),
    schema="nutrition_identity",
)


class IdentityRepository:
    def __init__(self, database: Database, principal: Principal):
        self.database = database
        self.principal = principal

    def _bind_identity(self, session: Session) -> None:
        session.execute(text("""
            SELECT pg_catalog.set_config('nutrition.clerk_issuer', :issuer, true),
                   pg_catalog.set_config('nutrition.clerk_subject', :subject, true)
        """), {"issuer": self.principal.issuer, "subject": self.principal.subject})

    def _lookup(self, session: Session) -> UUID | None:
        return session.scalar(select(users.c.id).where(
            users.c.clerk_issuer == self.principal.issuer,
            users.c.clerk_subject == self.principal.subject,
        ))

    def lookup(self) -> UUID | None:
        with self.database.transaction() as session:
            self._bind_identity(session)
            return self._lookup(session)

    def provision(self) -> UUID:
        with self.database.transaction() as session:
            self._bind_identity(session)
            user_id = session.scalar(insert(users).values(
                clerk_issuer=self.principal.issuer, clerk_subject=self.principal.subject,
            ).on_conflict_do_nothing(
                index_elements=[users.c.clerk_issuer, users.c.clerk_subject],
            ).returning(users.c.id))
            if user_id is None:
                # At READ COMMITTED a separate statement sees the committed winner.
                user_id = self._lookup(session)
            if user_id is None:
                raise DatabaseUnavailable("identity_unavailable")
            return user_id


def authenticated_identity_repository(
    request: Request, principal: Principal = Depends(authenticated_user),
) -> IdentityRepository:
    database = request.app.state.database
    if database is None:
        raise HTTPException(503, "The identity store is temporarily unavailable.")
    return IdentityRepository(database, principal)
