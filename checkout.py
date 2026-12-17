"""Server-owned Checkout catalog and isolated Stripe test-mode operations."""

import logging
import os
import re
from dataclasses import dataclass
from uuid import UUID
from sqlalchemy import text
from datetime import datetime, timezone, timedelta

import stripe
from fastapi import HTTPException
from stripe import _util as stripe_logging

from server_auth import is_origin

# The SDK includes Stripe session references in its request URLs and debug output.
logging.getLogger("stripe").disabled = True
stripe.log = None
stripe_logging.STRIPE_LOG = None


@dataclass(frozen=True)
class Offer:
    price_id: str
    cents: int
    credits: int


def fields(obj):
    return obj.to_dict() if isinstance(obj, stripe.StripeObject) else obj


class Checkout:
    marker = "nutrition-coach-order-v2"

    def __init__(self, sandbox_enabled):
        self.public_origin = os.getenv("APP_PUBLIC_ORIGIN", "").strip()
        self.stripe_key = os.getenv("STRIPE_SECRET_KEY", "")
        self.account = os.getenv("STRIPE_TEST_ACCOUNT_ID", "")
        self.offers = {
            "pro": Offer(os.getenv("STRIPE_PRICE_PRO_ID", ""), 500, 5),
            "team": Offer(os.getenv("STRIPE_PRICE_TEAM_ID", ""), 2000, 25),
        }
        self.products = {
            plan: os.getenv(f"STRIPE_PRODUCT_{plan.upper()}_ID", "")
            for plan in self.offers
        }
        self.secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
        self.enabled = (
            self.secret.startswith("whsec_")
            and all(
                re.fullmatch(r"prod_[A-Za-z0-9]+", p) for p in self.products.values()
            )
            and sandbox_enabled
            and is_origin(self.public_origin)
            and self.stripe_key.startswith(("sk_test_", "rk_test_"))
            and re.fullmatch(r"acct_[A-Za-z0-9]+", self.account) is not None
            and all(
                re.fullmatch(r"price_[A-Za-z0-9]+", offer.price_id)
                for offer in self.offers.values()
            )
            and len({offer.price_id for offer in self.offers.values()})
            == len(self.offers)
        )
        self.client = None
        if self.enabled:
            self.client = stripe.StripeClient(
                self.stripe_key,
                max_network_retries=0,
                http_client=stripe.RequestsClient(timeout=10),
            )
        self._account_verified = False

    def require_enabled(self):
        if not self.enabled:
            raise HTTPException(503, "Checkout is currently unavailable.")

    def _verify_account(self):
        self.require_enabled()
        if not self._account_verified:
            account = fields(self.client.v1.accounts.retrieve_current())
            if account.get("id") != self.account:
                raise HTTPException(503, "Checkout is currently unavailable.")
            self._account_verified = True

    def create(self, plan, credits, intent):
        if not isinstance(plan, str) or plan not in self.offers:
            raise HTTPException(400, "Choose a valid credit pack.")
        self._verify_account()
        offer = self.offers[plan]
        price = fields(self.client.v1.prices.retrieve(offer.price_id))
        if (
            price.get("id") != offer.price_id
            or price.get("livemode") is not False
            or price.get("active") is not True
            or price.get("type") != "one_time"
            or price.get("currency") != "usd"
            or price.get("unit_amount") != offer.cents
            or price.get("product") != self.products[plan]
            or price.get("custom_unit_amount") is not None
        ):
            raise HTTPException(503, "This credit pack is currently unavailable.")
        credits.identity.provision()
        with credits.transaction() as db:
            order = db.execute(
                text("""
                SELECT * FROM nutrition_billing.start_order(:i,:p,:a,:x,:y,:c,:n,:o)
            """),
                dict(
                    i=intent,
                    p=plan,
                    a=self.account,
                    x=offer.price_id,
                    y=self.products[plan],
                    c=offer.cents,
                    n=offer.credits,
                    o=self.public_origin,
                ),
            ).one()
        if (
            order.plan != plan
            or order.account != self.account
            or order.state != "pending"
            or order.created < datetime.now(timezone.utc) - timedelta(hours=23)
        ):
            raise HTTPException(
                409, "Review the existing order before starting another payment."
            )
        key = str(order.id)
        checkout = fields(
            self.client.v1.checkout.sessions.create(
                {
                    "payment_method_types": ["card"],
                    "mode": "payment",
                    "line_items": [{"price": order.price, "quantity": 1}],
                    "success_url": f"{order.origin}/payment-success?session_id={{CHECKOUT_SESSION_ID}}",
                    "cancel_url": f"{order.origin}/",
                    "client_reference_id": key,
                    "metadata": {"source": self.marker, "order": key, "plan": plan},
                },
                options={"idempotency_key": key},
            )
        )
        url, sid = checkout.get("url"), checkout.get("id")
        if (
            not isinstance(url, str)
            or not url.startswith("https://checkout.stripe.com/")
            or not isinstance(sid, str)
            or not re.fullmatch(r"cs_test_[A-Za-z0-9]{1,200}", sid)
        ):
            raise HTTPException(502, "Checkout could not be started.")
        with credits.transaction() as db:
            if not db.scalar(
                text("SELECT nutrition_billing.bind_order(:i,:s)"),
                dict(i=order.id, s=sid),
            ):
                raise HTTPException(409, "Order already bound.")
        return url

    def webhook(self, database, raw, signature):
        self.require_enabled()
        if database is None:
            raise HTTPException(503, "Payment receiver unavailable.")
        try:
            event = fields(
                stripe.Webhook.construct_event(
                    raw, signature, self.secret, tolerance=300
                )
            )
            if (
                event.get("livemode") is not False
                or event.get("account")
                or event.get("context")
            ):
                raise ValueError
            if event.get("type") != "checkout.session.completed":
                return "ignored"
            event_id = event["id"]
            sid = event["data"]["object"]["id"]
            if not re.fullmatch(
                r"evt_[A-Za-z0-9]{1,200}", event_id
            ) or not re.fullmatch(r"cs_test_[A-Za-z0-9]{1,200}", sid):
                raise ValueError
        except (
            stripe.SignatureVerificationError,
            ValueError,
            KeyError,
            TypeError,
            AttributeError,
        ):
            raise HTTPException(400, "Invalid webhook.") from None
        with database.transaction() as db:
            if db.scalar(
                text("SELECT nutrition_billing.processed(:a,:e)"),
                dict(a=self.account, e=event_id),
            ):
                logging.getLogger(__name__).info("payment outcome=duplicate_event")
                return "duplicate_event"
        return self.reconcile(database, sid, event_id)

    def reconcile(self, database, sid, event_id):
        self._verify_account()
        session = fields(
            self.client.v1.checkout.sessions.retrieve(sid, {"expand": ["line_items"]})
        )
        meta = session.get("metadata") or {}
        try:
            key = UUID(str(meta.get("order")))
        except ValueError:
            key = None
        with database.transaction() as db:
            order = db.execute(
                text("""
                SELECT * FROM nutrition_billing.orders WHERE account=:a AND id=:i
            """),
                dict(a=self.account, i=key),
            ).one_or_none()
            outcome = "invalid"
            if (
                order
                and order.sid is None
                and order.created > datetime.now(timezone.utc) - timedelta(minutes=15)
            ):
                raise HTTPException(503, "Checkout binding pending.")
            if (
                order
                and order.sid == sid == session.get("id")
                and session.get("livemode") is False
                and session.get("client_reference_id") == str(order.id)
                and session.get("status") == "expired"
            ):
                outcome = "expired"
            elif order and self.matches(order, session, sid):
                outcome = (
                    "paid" if session.get("payment_status") == "paid" else "unpaid"
                )
            result = db.scalar(
                text("""
                SELECT nutrition_billing.settle(:a,:e,:s,:i,:pi,:result)
            """),
                dict(
                    a=self.account,
                    e=event_id,
                    s=sid,
                    i=key,
                    pi=session.get("payment_intent") if outcome == "paid" else None,
                    result=outcome,
                ),
            )
        logging.getLogger(__name__).info("payment outcome=%s", result)
        return result

    def matches(self, order, session, sid):
        lines = session.get("line_items") or {}
        items = lines.get("data") or []
        if lines.get("has_more") is not False or len(items) != 1:
            return False
        line = items[0]
        price = line.get("price") or {}
        meta = session["metadata"]
        return (
            order.sid == sid == session.get("id")
            and session.get("client_reference_id") == str(order.id) == meta.get("order")
            and meta.get("source") == self.marker
            and meta.get("plan") == order.plan
            and session.get("livemode") is False
            and session.get("mode") == "payment"
            and session.get("status") == "complete"
            and session.get("currency") == "usd"
            and session.get("amount_total") == order.cents == line.get("amount_total")
            and line.get("quantity") == 1
            and price.get("id") == order.price
            and price.get("product") == order.product
            and (
                session.get("payment_status") != "paid"
                or bool(
                    re.fullmatch(
                        r"pi_[A-Za-z0-9]+", session.get("payment_intent") or ""
                    )
                )
            )
        )
