"""Offline operator commands. Dry-run by default. No dotenv or browser access."""

import argparse
import hashlib
import json
import logging
import os
import re
import time
from pathlib import Path
from uuid import UUID

from sqlalchemy import text

from api_security import unique_fields
from database.session import DatabaseUnavailable, pool
from database.settings import parse_database_url

log = logging.getLogger(__name__)


def snapshot(raw):
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=unique_fields,
            parse_constant=lambda _: None,
        )
    except (ValueError, RecursionError):
        raise ValueError("Invalid JSON snapshot") from None
    if not isinstance(data, dict) or not data:
        raise ValueError("Missing credit records")
    if "users" in data:
        if data.keys() - {"users", "processed_sessions"}:
            raise ValueError("Ambiguous snapshot")
        users, sessions = data["users"], data.get("processed_sessions", [])
    else:
        users, sessions = data, []
    if not isinstance(users, dict) or not users or not isinstance(sessions, list):
        raise ValueError("Invalid snapshot structure")
    return users, sessions


def migrate(db, raw, issuer, approved=None):
    users, sessions = snapshot(raw)
    if not issuer or not issuer.startswith("https://"):
        raise ValueError("Verified issuer required")
    digest = hashlib.sha256(issuer.encode() + b"\0" + raw).hexdigest()
    report = dict(
        digest=digest,
        users=len(users),
        sessions=len(sessions),
        total=0,
        invalid=[],
        unmatched=[],
        conflicts=[],
        invalid_sessions=[],
        applied=0,
        suppressed=0,
        replay=0,
    )
    rows = []
    seen = set()
    with db.transaction() as s:
        for index, (subject, record) in enumerate(users.items(), 1):
            amount = record.get("credits") if type(record) is dict else None
            if (
                not re.fullmatch(r"user_[a-zA-Z0-9_-]{1,200}", subject)
                or type(amount) is not int
                or not 0 <= amount < 2**63
                or record.keys() - {"credits", "email"}
                or not isinstance(record.get("email", ""), str)
            ):
                report["invalid"].append(index)
                continue
            owner = s.scalar(
                text("SELECT nutrition_billing.mapped(:iss,:sub)"),
                dict(iss=issuer, sub=subject),
            )
            if not owner:
                report["unmatched"].append(index)
                continue
            state = s.scalar(
                text("SELECT nutrition_billing.import_status(:u,:d,:h)"),
                dict(u=owner, d=amount, h=digest),
            )
            if state == "conflict":
                report["conflicts"].append(index)
            rows.append((owner, amount))
            report["total"] += amount
    for index, sid in enumerate(sessions, 1):
        if (
            not isinstance(sid, str)
            or not re.fullmatch(r"cs_test_[A-Za-z0-9]{1,200}", sid)
            or sid in seen
        ):
            report["invalid_sessions"].append(index)
        else:
            seen.add(sid)
            with db.transaction() as s:
                if (
                    s.scalar(
                        text("SELECT nutrition_billing.session_status(:sid,:h)"),
                        dict(sid=sid, h=digest),
                    )
                    == "conflict"
                ):
                    report["invalid_sessions"].append(index)
    if (
        report["conflicts"]
        or report["invalid"]
        or report["unmatched"]
        or report["invalid_sessions"]
    ):
        log.warning("migration outcome=blocked")
        report["status"] = "blocked"
        return report
    if approved is None:
        return dict(report, status="dry-run")
    if approved != digest:
        raise ValueError("Unapproved snapshot")
    for sid in sessions:
        with db.transaction() as s:
            added = s.scalar(
                text("SELECT nutrition_billing.suppress(:sid,:h,:iss)"),
                dict(sid=sid, h=digest, iss=issuer),
            )
        report["suppressed"] += int(added)
    for owner, amount in rows:
        with db.transaction() as s:
            added = s.scalar(
                text("SELECT nutrition_billing.import_opening(:u,:d,:h,:iss)"),
                dict(u=owner, d=amount, h=digest, iss=issuer),
            )
        report["applied" if added else "replay"] += 1
    return dict(report, status="applied", **reconcile(db))


def adjust(db, owner, ticket, delta, reason):
    if (
        not isinstance(owner, UUID)
        or not isinstance(ticket, UUID)
        or type(delta) is not int
        or not 0 < abs(delta) < 2**63
        or not isinstance(reason, str)
        or not 1 <= len(reason.strip()) <= 200
    ):
        raise ValueError("Invalid adjustment")
    with db.transaction() as s:
        return s.scalar(
            text("SELECT nutrition_billing.adjust(:u,:r,:d,:why)"),
            dict(u=owner, r=ticket, d=delta, why=reason),
        )


def reconcile(db):
    with db.transaction() as s:
        return dict(
            s.execute(text("SELECT * FROM nutrition_billing.reconciliation"))
            .mappings()
            .one()
        )


def recover(db):
    with db.transaction() as s:
        count = s.scalar(text("SELECT nutrition_billing.recover()"))
    log.info("reservation recovery released=%d", count)
    return {"released": count}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["import", "recover", "reconcile"])
    parser.add_argument("--watch", action="store_true", help="Run recovery immediately and once a minute")
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--apply-digest")
    args = parser.parse_args()
    if args.watch and args.command != "recover":
        parser.error("--watch is only for recovery")
    try:
        url = parse_database_url(os.getenv("BILLING_OPERATOR_URL", ""))
        if url.username != "nutrition_operator" or url.host != "127.0.0.1":
            raise ValueError
        db = pool(url)
        try:
            if args.watch:
                while True:
                    print(json.dumps(recover(db)), flush=True)
                    time.sleep(60)
            if args.command == "import":
                if not args.snapshot:
                    raise ValueError
                result = migrate(
                    db,
                    args.snapshot.read_bytes(),
                    os.getenv("CREDIT_STATE_ISSUER", ""),
                    args.apply_digest,
                )
            else:
                result = recover(db) if args.command == "recover" else reconcile(db)
        finally:
            db.close()
    except (DatabaseUnavailable, OSError, ValueError):
        parser.exit(
            1,
            "Operation stopped. Check isolated configuration, snapshot and audit records.\n",
        )
    print(json.dumps(result))
    if (
        result.get("status") == "blocked"
        or result.get("drift")
        or result.get("inconsistent")
    ):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
