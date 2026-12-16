"""Server-owned Checkout catalog and isolated Stripe test-mode operations."""

import logging
import os
import re
from dataclasses import dataclass
from uuid import uuid4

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


class Checkout:
    marker = "nutrition-coach-auth-v1"

    def __init__(self, sandbox_enabled):
        self.public_origin = os.getenv("APP_PUBLIC_ORIGIN", "").strip()
        self.stripe_key = os.getenv("STRIPE_SECRET_KEY", "")
        self.account = os.getenv("STRIPE_TEST_ACCOUNT_ID", "")
        self.offers = {
            "pro": Offer(os.getenv("STRIPE_PRICE_PRO_ID", ""), 500, 5),
            "team": Offer(os.getenv("STRIPE_PRICE_TEAM_ID", ""), 2000, 25),
        }
        self.enabled = (
            sandbox_enabled
            and is_origin(self.public_origin)
            and self.stripe_key.startswith(("sk_test_", "rk_test_"))
            and re.fullmatch(r"acct_[A-Za-z0-9]+", self.account) is not None
            and all(re.fullmatch(r"price_[A-Za-z0-9]+", offer.price_id) for offer in self.offers.values())
            and len({offer.price_id for offer in self.offers.values()}) == len(self.offers)
        )
        self.client = None
        if self.enabled:
            self.client = stripe.StripeClient(
                self.stripe_key, max_network_retries=0, http_client=stripe.RequestsClient(timeout=10)
            )
        self._account_verified = False

    def require_enabled(self):
        if not self.enabled:
            raise HTTPException(503, "Checkout is currently unavailable.")

    def _verify_account(self):
        self.require_enabled()
        if not self._account_verified:
            account = self.client.v1.accounts.retrieve_current()
            if account.get("id") != self.account:
                raise HTTPException(503, "Checkout is currently unavailable.")
            self._account_verified = True

    def create(self, plan, owner):
        if not isinstance(plan, str) or plan not in self.offers:
            raise HTTPException(400, "Choose a valid credit pack.")
        self._verify_account()
        offer = self.offers[plan]
        price = self.client.v1.prices.retrieve(offer.price_id)
        if (
            price.get("id") != offer.price_id or price.get("livemode") is not False
            or price.get("active") is not True or price.get("type") != "one_time"
            or price.get("currency") != "usd" or price.get("unit_amount") != offer.cents
            or price.get("custom_unit_amount") is not None
        ):
            raise HTTPException(503, "This credit pack is currently unavailable.")
        checkout = self.client.v1.checkout.sessions.create(
            {
                "payment_method_types": ["card"],
                "mode": "payment",
                "line_items": [{"price": offer.price_id, "quantity": 1}],
                "success_url": f"{self.public_origin}/payment-success?session_id={{CHECKOUT_SESSION_ID}}",
                "cancel_url": f"{self.public_origin}/",
                "client_reference_id": owner.subject,
                "metadata": {"source": self.marker, "issuer": owner.issuer, "plan": plan},
            },
            options={"idempotency_key": str(uuid4())},
        )
        url = checkout.get("url")
        if not isinstance(url, str) or not url.startswith("https://checkout.stripe.com/"):
            raise HTTPException(502, "Checkout could not be started.")
        return url

    def _paid_offer(self, session, owner):
        metadata = session.get("metadata") or {}
        if (
            session.get("client_reference_id") != owner.subject
            or metadata.get("issuer") != owner.issuer
            or metadata.get("source") != self.marker
            or session.get("livemode") is not False
            or session.get("mode") != "payment"
            or session.get("status") != "complete"
            or session.get("payment_status") != "paid"
        ):
            return None
        plan = metadata.get("plan")
        offer = self.offers.get(plan) if isinstance(plan, str) else None
        if offer and session.get("currency") == "usd" and session.get("amount_total") == offer.cents:
            return offer
        return None

    def history(self, owner):
        if not self.enabled:
            return []
        self._verify_account()
        sessions = self.client.v1.checkout.sessions.list({"limit": 50})
        return [
            {
                "amount": offer.cents / 100,
                "currency": "USD",
                "status": "complete",
                "created": session["created"],
                "credits": offer.credits,
            }
            for session in sessions.data
            if (offer := self._paid_offer(session, owner)) and type(session.get("created")) is int
        ]

    def confirmed_credits(self, session_id, owner):
        if not isinstance(session_id, str) or not re.fullmatch(r"cs_test_[A-Za-z0-9]{1,200}", session_id):
            raise HTTPException(404, "No eligible payment was found.")
        self._verify_account()
        try:
            session = self.client.v1.checkout.sessions.retrieve(session_id)
        except stripe.InvalidRequestError as error:
            if error.http_status == 404:
                raise HTTPException(404, "No eligible payment was found.") from None
            raise
        offer = self._paid_offer(session, owner)
        if session.get("id") != session_id or offer is None:
            raise HTTPException(404, "No eligible payment was found.")
        lines = self.client.v1.checkout.sessions.line_items.list(session_id, {"limit": 2})
        if lines.has_more or len(lines.data) != 1:
            raise HTTPException(404, "No eligible payment was found.")
        line = lines.data[0]
        price = line.get("price") or {}
        if (
            line.get("quantity") != 1 or line.get("amount_total") != offer.cents
            or price.get("id") != offer.price_id
        ):
            raise HTTPException(404, "No eligible payment was found.")
        return offer.credits
