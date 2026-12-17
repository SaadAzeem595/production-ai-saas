import hashlib
import hmac
import json
import time
import stripe

import pytest


def test_checkout_denies_no_session_and_legacy_get(http, stripe_services):
    assert (
        http.post("/create-checkout-session", json={"plan": "pro"}).status_code == 401
    )
    response = http.get("/create-checkout-session?plan=pro&user_id=any")
    assert response.status_code == 405 and response.headers["allow"] == "POST"
    stripe_services[1].v1.checkout.sessions.create.assert_not_called()


@pytest.mark.parametrize(
    "body",
    [
        {"plan": "invalid"},
        {"plan": []},
        {"plan": "pro", "user_id": "user_b"},
        {"plan": "pro", "price": "price_other"},
        {"plan": "pro", "amount": 1},
        {"plan": "pro", "credits": 100},
        {"plan": "pro", "quantity": 99},
        {"plan": "pro", "success_url": "https://other.example.test"},
    ],
)
def test_checkout_rejects_untrusted_fields(signed_in, stripe_services, body):
    assert signed_in.post("/create-checkout-session", json=body).status_code == 400
    stripe_services[1].v1.checkout.sessions.create.assert_not_called()


@pytest.mark.parametrize("plan", ["pro", "team"])
def test_checkout_configured_price_and_urls(signed_in, stripe_services, plan):
    response = signed_in.post(
        "/create-checkout-session",
        json={"plan": plan},
        headers={"Host": "other.example.test"},
    )
    assert response.json() == {"url": "https://checkout.stripe.com/mock"}
    create = stripe_services[1].v1.checkout.sessions.create.call_args
    options = create.kwargs["options"]
    assert options["idempotency_key"]
    data = create.args[0]
    assert data["mode"] == "payment"
    assert data["line_items"] == [{"price": f"price_{plan}", "quantity": 1}]
    assert data["metadata"]["plan"] == plan
    assert (
        data["client_reference_id"]
        == data["metadata"]["order"]
        == options["idempotency_key"]
    )
    assert (
        data["success_url"]
        == "https://app.example.test/payment-success?session_id={CHECKOUT_SESSION_ID}"
    )
    assert data["cancel_url"] == "https://app.example.test/"


def test_wrong_catalog_and_media(signed_in, stripe_services):
    _, stripe = stripe_services
    assert (
        signed_in.post("/create-checkout-session", content="plan=pro").status_code
        == 415
    )
    stripe.v1.prices.retrieve.side_effect = None
    stripe.v1.prices.retrieve.return_value = {"id": "price_pro", "livemode": True}
    assert (
        signed_in.post("/create-checkout-session", json={"plan": "pro"}).status_code
        == 503
    )
    stripe.v1.checkout.sessions.create.assert_not_called()


def test_duplicate_checkout_fields_and_wrong_account(signed_in, stripe_services):
    _, stripe = stripe_services
    assert (
        signed_in.post(
            "/create-checkout-session",
            content='{"plan":"pro","plan":"team"}',
            headers={"Content-Type": "application/json"},
        ).status_code
        == 400
    )
    stripe.v1.accounts.retrieve_current.assert_not_called()
    stripe.v1.accounts.retrieve_current.return_value = {"id": "acct_unexpected"}
    assert (
        signed_in.post("/create-checkout-session", json={"plan": "pro"}).status_code
        == 503
    )
    stripe.v1.prices.retrieve.assert_not_called()
    stripe.v1.checkout.sessions.create.assert_not_called()


def test_return_is_read_only_and_history_is_owned(
    signed_in, stripe_services, application
):
    checkout, stripe = stripe_services
    response = signed_in.get("/payment-success?session_id=cs_test_Synthetic")
    assert response.status_code == 200
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "cs_test_Synthetic" not in response.text
    stripe.v1.checkout.sessions.retrieve.assert_not_called()
    assert not application[1].exists()
    data = signed_in.get("/api/payment-history").json()["history"]
    assert data == []


def test_testmode_confirmation_is_owner_bound_and_replay_safe(
    signed_in, stripe_services, token
):
    checkout, stripe = stripe_services
    assert (
        signed_in.post("/create-checkout-session", json={"plan": "pro"}).status_code
        == 200
    )
    body = {"session_id": "cs_test_Synthetic"}
    for _ in range(2):
        assert signed_in.post("/api/payment-return/confirm", json=body).json() == {
            "status": "pending"
        }
    assert signed_in.get("/api/credits").json() == {"credits": 0}


def test_checkout_never_constructs_live_client(modules, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_placeholder")
    assert modules.checkout.Checkout(True).client is None


def delivery(
    http,
    sid,
    event="evt_one",
    *,
    age=0,
    tamper=False,
    kind="checkout.session.completed",
):
    body = json.dumps(
        {
            "id": event,
            "object": "event",
            "type": kind,
            "livemode": False,
            "data": {"object": {"id": sid, "object": "checkout.session"}},
        }
    ).encode()
    stamp = int(time.time()) - age
    mac = hmac.new(
        b"whsec_synthetic", str(stamp).encode() + b"." + body, hashlib.sha256
    ).hexdigest()
    return http.post(
        "/api/stripe/webhook",
        content=body + (b" " if tamper else b""),
        headers={"Stripe-Signature": f"t={stamp},v1={mac}"},
    )


def test_signed_checkout_end_to_end(signed_in, stripe_services, token, application):
    _, client = stripe_services
    sessions = client.v1.checkout.sessions
    sid = "cs_test_Synthetic"
    assert delivery(signed_in, sid, tamper=True).status_code == 400
    assert delivery(signed_in, sid, age=600).status_code == 400
    assert delivery(signed_in, sid, kind="invoice.paid").status_code == 200
    sessions.retrieve.assert_not_called()
    for _ in range(2):
        assert (
            signed_in.post("/create-checkout-session", json={"plan": "pro"}).status_code
            == 200
        )
    assert sessions.create.call_args_list[0] == sessions.create.call_args_list[1]
    data = sessions.create.call_args.args[0]
    line = {
        "price": {"id": "price_pro", "product": "prod_pro"},
        "amount_total": 500,
        "quantity": 1,
    }
    base = {
        "id": sid,
        "object": "checkout.session",
        "mode": "payment",
        "status": "complete",
        "payment_status": "paid",
        "payment_intent": "pi_test",
        "currency": "usd",
        "amount_total": 500,
        "livemode": False,
        "metadata": data["metadata"],
        "client_reference_id": data["client_reference_id"],
        "line_items": {"has_more": False, "data": [line]},
    }

    def send(n, **changes):
        sessions.retrieve.return_value = stripe.StripeObject.construct_from(
            {**base, **changes}, None
        )
        assert delivery(signed_in, sid, f"evt_{n}").status_code == 200

    send(1, payment_status="unpaid")
    send(2, client_reference_id="other")
    send(3, status="open")
    send(4, amount_total=1)
    send(
        5,
        line_items={
            "has_more": False,
            "data": [{**line, "price": {"id": "price_other"}}],
        },
    )
    send(
        6,
        line_items={
            "has_more": False,
            "data": [{**line, "price": {"id": "price_pro", "product": "prod_other"}}],
        },
    )
    assert signed_in.get("/api/credits").json() == {"credits": 0}
    from database.reconcile_payments import inspect_orders

    sessions.retrieve.return_value = base
    assert inspect_orders(application[0].state.fulfillment, stripe_services[0]) == {
        "paid_unfulfilled": 1
    }
    send(7)
    send(7)
    send(8)
    assert inspect_orders(application[0].state.fulfillment, stripe_services[0]) == {
        "matched": 1
    }
    send(9, payment_status="unpaid")
    assert signed_in.get("/api/credits").json() == {"credits": 6}
    body = {"session_id": sid}
    assert signed_in.post("/api/payment-return/confirm", json=body).json() == {
        "status": "fulfilled"
    }
    assert signed_in.get("/api/payment-history").json()["history"][0]["credits"] == 5
    signed_in.cookies.set("__session", token("user_b"))
    assert signed_in.post("/api/payment-return/confirm", json=body).status_code == 404
    assert signed_in.get("/api/payment-history").json() == {"history": []}


def test_team_early_delivery_and_parallel_replay(
    signed_in, stripe_services, application
):
    from concurrent.futures import ThreadPoolExecutor
    from fastapi import HTTPException

    checkout, client = stripe_services
    db = application[0].state.fulfillment
    sessions = client.v1.checkout.sessions
    sid = "cs_test_Team"

    def create(params, options):
        sessions.retrieve.return_value = {
            "id": sid,
            "mode": "payment",
            "status": "complete",
            "payment_status": "paid",
            "payment_intent": "pi_team",
            "currency": "usd",
            "amount_total": 2000,
            "livemode": False,
            "metadata": params["metadata"],
            "client_reference_id": params["client_reference_id"],
            "line_items": {
                "has_more": False,
                "data": [
                    {
                        "quantity": 1,
                        "amount_total": 2000,
                        "price": {"id": "price_team", "product": "prod_team"},
                    }
                ],
            },
        }
        with pytest.raises(HTTPException) as exc:
            checkout.reconcile(db, sid, "evt_early")
        assert exc.value.status_code == 503
        return {"id": sid, "url": "https://checkout.stripe.com/mock"}

    sessions.create.side_effect = create
    assert (
        signed_in.post("/create-checkout-session", json={"plan": "team"}).status_code
        == 200
    )
    with ThreadPoolExecutor(4) as workers:
        responses = list(
            workers.map(
                lambda n: delivery(
                    signed_in, sid, "evt_early" if n % 2 else "evt_later"
                ),
                range(8),
            )
        )
    assert all(response.status_code == 200 for response in responses)
    assert signed_in.get("/api/credits").json() == {"credits": 26}
