"""Owner-bound PostgreSQL operations. No file-store fallback."""

import hashlib
import hmac
import logging
import os
from contextlib import contextmanager
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from database.identity import IdentityRepository

log = logging.getLogger(__name__)


def intent(request):
    try:
        value = UUID(request.headers.get("Idempotency-Key", ""))
        if value.version != 4:
            raise ValueError
        return value
    except ValueError:
        raise HTTPException(400, "A new request identifier is required.") from None


class Credits:
    def __init__(self, app, principal):
        database = app.state.database
        if database is None:
            raise HTTPException(503, "Credits are temporarily unavailable.")
        self.identity = IdentityRepository(database, principal)

    @contextmanager
    def transaction(self):
        with self.identity.database.transaction() as session:
            self.identity._bind_identity(session)
            yield session

    def balance(self):
        with self.transaction() as s:
            return (
                s.scalar(
                    text("SELECT posted-held FROM nutrition_billing.credit_accounts")
                )
                or 0
            )

    def operate(self, action, ref=None, workflow=None, digest=None, fence=None):
        with self.transaction() as s:
            result = s.scalar(
                text("SELECT nutrition_billing.operate(:a,:r,:w,:h,:f)"),
                dict(a=action, r=ref, w=workflow, h=digest, f=fence),
            )
        log.info(
            "credit action=%s outcome=%s",
            action,
            "reserved"
            if len(result) == 36
            else "initialized"
            if action == "init"
            else result,
        )
        return result

    def initialize(self):
        self.identity.provision()
        return int(self.operate("init"))

    def reserve(self, ref, workflow, image, dietary):
        key = os.getenv("CREDIT_DIGEST_SECRET", "").encode()
        if len(key) < 32:
            raise HTTPException(503, "Credit processing is unavailable.")
        if workflow not in ("recipe", "analysis") or not isinstance(ref, UUID):
            raise HTTPException(400, "Invalid operation.")
        digest = hmac.new(
            key, hashlib.sha256(image).digest() + dietary.encode(), "sha256"
        ).hexdigest()
        self.identity.provision()
        result = self.operate("reserve", ref, workflow, digest)
        if result == "declined":
            raise HTTPException(409, "You are out of credits.")
        if result == "conflict":
            raise HTTPException(
                409, "Request identifier already used for different inputs."
            )
        if len(result) != 36:
            raise HTTPException(
                409, f"Existing request status: {result}. No new analysis started."
            )
        return UUID(result)

    def capture(self, ref, fence):
        return self.operate("capture", ref, fence=fence) == "execute"

    def release(self, ref, fence):
        return self.operate("release", ref, fence=fence)

    def history(self, payments=False, before=None):
        query = (
            "SELECT cents/100.0 AS amount,upper(currency) AS currency,state AS status,"
            "extract(epoch from created)::bigint AS created,credits FROM nutrition_billing.orders"
            if payments
            else "SELECT id,kind,delta,created FROM nutrition_billing.ledger"
        )
        table = "orders" if payments else "ledger"
        if before:
            query += f" WHERE (created,id)<(SELECT created,id FROM nutrition_billing.{table} WHERE id=:cursor)"
        with self.transaction() as s:
            return [
                dict(row)
                for row in s.execute(
                    text(query + " ORDER BY created DESC,id DESC LIMIT 50"),
                    {"cursor": before},
                ).mappings()
            ]

    def status(self, sid):
        if not isinstance(sid, str) or not sid.startswith("cs_test_") or len(sid) > 208:
            raise HTTPException(404, "No payment found.")
        with self.transaction() as s:
            result = s.scalar(
                text("SELECT state FROM nutrition_billing.orders WHERE sid=:sid"),
                {"sid": sid},
            )
        if not result:
            raise HTTPException(404, "No payment found.")
        return {"status": result}
