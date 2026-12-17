"""Inspect test-mode orders against Stripe. Only --settle can write."""

import argparse
import json
import os
from collections import Counter
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text
import stripe

from checkout import Checkout, fields
from database.session import DatabaseUnavailable, pool
from database.settings import parse_database_url


def inspect_orders(database, checkout, settle=False):
    checkout._verify_account()
    totals = Counter()
    after = None
    while True:
        with database.transaction() as db:
            page = db.execute(
                text("""
                SELECT * FROM nutrition_billing.orders
                WHERE account=:account AND (CAST(:after AS uuid) IS NULL OR id>CAST(:after AS uuid))
                ORDER BY id LIMIT 100
            """),
                dict(account=checkout.account, after=after),
            ).all()
        if not page:
            return dict(totals)
        for order in page:
            after = order.id
            if not order.sid:
                totals["binding_missing"] += 1
                continue
            session = fields(
                checkout.client.v1.checkout.sessions.retrieve(
                    order.sid, {"expand": ["line_items"]}
                )
            )
            if session.get("status") == "open":
                totals["open" if order.state == "pending" else "review"] += 1
                continue
            paid = (
                checkout.matches(order, session, order.sid)
                and session.get("payment_status") == "paid"
            )
            if order.state == "fulfilled":
                totals["matched" if paid else "review"] += 1
            elif (
                settle
                and order.state == "pending"
                and (paid or session.get("status") == "expired")
            ):
                result = checkout.reconcile(
                    database, order.sid, "reconcile_" + uuid4().hex
                )
                totals[result] += 1
            else:
                totals["paid_unfulfilled" if paid else "review"] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settle", action="store_true")
    args = parser.parse_args()
    try:
        url = parse_database_url(os.getenv("FULFILLMENT_DATABASE_URL", ""))
        if url.host != "127.0.0.1" or url.username != "nutrition_fulfillment":
            raise ValueError
        db = pool(url)
        try:
            result = inspect_orders(
                db, Checkout(os.getenv("APP_ISOLATED_MODE") == "true"), args.settle
            )
        finally:
            db.close()
    except (ValueError, DatabaseUnavailable, stripe.StripeError, HTTPException):
        parser.exit(
            1, "Reconciliation stopped. Check the isolated account and database.\n"
        )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
