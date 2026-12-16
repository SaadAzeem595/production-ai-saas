from types import SimpleNamespace

import pytest


def paid_session(checkout, *, owner="user_a", **changes):
    return {
        "id": "cs_test_Synthetic",
        "mode": "payment",
        "status": "complete",
        "payment_status": "paid",
        "livemode": False,
        "client_reference_id": owner,
        "currency": "usd",
        "amount_total": 500,
        "created": 1780000000,
        "metadata": {"source": checkout.marker, "issuer": "https://clerk.example.test", "plan": "pro"},
        **changes,
    }


def test_checkout_denies_no_session_and_legacy_get(http, stripe_services):
    assert http.post("/create-checkout-session", json={"plan": "pro"}).status_code == 401
    response = http.get("/create-checkout-session?plan=pro&user_id=any")
    assert response.status_code == 405 and response.headers["allow"] == "POST"
    stripe_services[1].v1.checkout.sessions.create.assert_not_called()


@pytest.mark.parametrize("body", [
    {"plan": "invalid"}, {"plan": []}, {"plan": "pro", "user_id": "user_b"},
    {"plan": "pro", "price": "price_other"}, {"plan": "pro", "amount": 1},
    {"plan": "pro", "credits": 100}, {"plan": "pro", "quantity": 99},
    {"plan": "pro", "success_url": "https://other.example.test"},
])
def test_checkout_rejects_untrusted_fields(signed_in, stripe_services, body):
    assert signed_in.post("/create-checkout-session", json=body).status_code == 400
    stripe_services[1].v1.checkout.sessions.create.assert_not_called()


@pytest.mark.parametrize("plan", ["pro", "team"])
def test_checkout_configured_price_and_urls(signed_in, stripe_services, plan):
    response = signed_in.post("/create-checkout-session", json={"plan": plan}, headers={"Host": "other.example.test"})
    assert response.json() == {"url": "https://checkout.stripe.com/mock"}
    create = stripe_services[1].v1.checkout.sessions.create.call_args
    options = create.kwargs["options"]
    assert options["idempotency_key"]
    data = create.args[0]
    assert data["mode"] == "payment"
    assert data["line_items"] == [{"price": f"price_{plan}", "quantity": 1}]
    assert data["metadata"]["plan"] == plan
    assert data["client_reference_id"] == "user_a"
    assert data["success_url"] == "https://app.example.test/payment-success?session_id={CHECKOUT_SESSION_ID}"
    assert data["cancel_url"] == "https://app.example.test/"


def test_wrong_catalog_and_media(signed_in, stripe_services):
    _, stripe = stripe_services
    assert signed_in.post("/create-checkout-session", content="plan=pro").status_code == 415
    stripe.v1.prices.retrieve.side_effect = None
    stripe.v1.prices.retrieve.return_value = {"id": "price_pro", "livemode": True}
    assert signed_in.post("/create-checkout-session", json={"plan": "pro"}).status_code == 503
    stripe.v1.checkout.sessions.create.assert_not_called()


def test_duplicate_checkout_fields_and_wrong_account(signed_in, stripe_services):
    _, stripe = stripe_services
    assert signed_in.post(
        "/create-checkout-session",
        content='{"plan":"pro","plan":"team"}',
        headers={"Content-Type": "application/json"},
    ).status_code == 400
    stripe.v1.accounts.retrieve_current.assert_not_called()
    stripe.v1.accounts.retrieve_current.return_value = {"id": "acct_unexpected"}
    assert signed_in.post("/create-checkout-session", json={"plan": "pro"}).status_code == 503
    stripe.v1.prices.retrieve.assert_not_called()
    stripe.v1.checkout.sessions.create.assert_not_called()


def test_return_is_read_only_and_history_is_owned(signed_in, stripe_services, application):
    checkout, stripe = stripe_services
    response = signed_in.get("/payment-success?session_id=cs_test_Synthetic")
    assert response.status_code == 200
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "cs_test_Synthetic" not in response.text
    stripe.v1.checkout.sessions.retrieve.assert_not_called()
    assert not application[1].exists()
    stripe.v1.checkout.sessions.list.return_value.data = [
        paid_session(checkout), paid_session(checkout, owner="user_b"),
        paid_session(checkout, metadata={"user_id": "user_a"}),
    ]
    data = signed_in.get("/api/payment-history").json()["history"]
    assert len(data) == 1 and data[0]["credits"] == 5 and "id" not in data[0]


def test_testmode_confirmation_is_owner_bound_and_replay_safe(signed_in, stripe_services, token):
    checkout, stripe = stripe_services
    sessions = stripe.v1.checkout.sessions
    sessions.retrieve.return_value = paid_session(checkout)
    sessions.line_items.list.return_value = SimpleNamespace(
        has_more=False, data=[{"quantity": 1, "amount_total": 500, "price": {"id": "price_pro"}}],
    )
    body = {"session_id": "cs_test_Synthetic"}
    signed_in.cookies.set("__session", token("user_b"))
    assert signed_in.post("/api/payment-return/confirm", json=body).status_code == 404
    signed_in.cookies.set("__session", token())
    for changes in (
        {"livemode": True}, {"payment_status": "unpaid"},
        {"metadata": {"user_id": "user_a"}}, {"amount_total": 2000},
    ):
        sessions.retrieve.return_value = paid_session(checkout, **changes)
        assert signed_in.post("/api/payment-return/confirm", json=body).status_code == 404
    sessions.retrieve.return_value = paid_session(checkout)
    for _ in range(2):
        assert signed_in.post("/api/payment-return/confirm", json=body).json() == {"status": "confirmed"}
    assert signed_in.get("/api/credits").json() == {"credits": 6}


def test_checkout_never_constructs_live_client(modules, monkeypatch):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_placeholder")
    assert modules.checkout.Checkout(True).client is None


def test_parallel_test_mode_replay_applies_one_grant(signed_in, modules):
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(
            lambda _: modules.credits.add_credits_for_session("user_a", "cs_test_Synthetic", 5),
            range(8),
        ))
    assert results.count(True) == 1
    assert signed_in.get("/api/credits").json() == {"credits": 6}
