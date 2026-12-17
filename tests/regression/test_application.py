import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image


class Metadata(dict):
    def to_dict(self):
        return dict(self)


def session(user="synthetic-a", paid=True):
    return SimpleNamespace(
        id="synthetic-session",
        payment_status="paid" if paid else "unpaid",
        metadata=Metadata(user_id=user, credits="5", plan="pro"),
        amount_total=500,
        currency="usd",
        status="complete",
        created=1,
        customer_details=None,
    )


@pytest.fixture
def client(application, monkeypatch):
    stripe = application.stripe.checkout.Session
    fake = SimpleNamespace(create=Mock(), list=Mock(), retrieve=Mock())
    for name in ("create", "list", "retrieve"):
        monkeypatch.setattr(stripe, name, getattr(fake, name))
    with TestClient(application.app, follow_redirects=False) as client:
        yield client, fake


def test_credit_route(client):
    http, _ = client
    assert http.get("/api/credits").status_code == 422
    assert http.get("/api/credits", params={"user_id": ""}).status_code == 400
    assert http.get("/api/credits", params={"user_id": "synthetic-a"}).json() == {"credits": 1}


def test_mounted_gradio_home(client):
    http, stripe = client
    response = http.get("/")
    assert response.status_code == 200
    assert "AI Saad" in response.text
    stripe.list.assert_not_called()


def test_history_filters_and_caches(client):
    http, stripe = client
    stripe.list.return_value = SimpleNamespace(data=[session(), session("synthetic-b"), session(paid=False)])
    for _ in range(2):
        response = http.get("/api/payment-history", params={"user_id": "synthetic-a"})
        assert response.status_code == 200
        assert [item["amount"] for item in response.json()["history"]] == [5.0]
    stripe.list.assert_called_once_with(limit=50)


@pytest.mark.parametrize(("plan", "cents", "count"), [("pro", 500, 5), ("team", 2000, 25)])
def test_checkout(client, plan, cents, count):
    http, stripe = client
    stripe.create.return_value = SimpleNamespace(url="https://checkout.invalid/synthetic")
    response = http.get("/create-checkout-session", params={"plan": plan, "user_id": "synthetic-a"})
    assert response.status_code == 307
    assert response.headers["location"] == "https://checkout.invalid/synthetic"
    _, kwargs = stripe.create.call_args
    assert kwargs["mode"] == "payment"
    assert kwargs["line_items"][0]["price_data"]["unit_amount"] == cents
    assert kwargs["metadata"]["credits"] == count
    assert kwargs["success_url"].endswith("/payment-success?session_id={CHECKOUT_SESSION_ID}")


def test_invalid_plan_and_sdk_errors(client):
    http, stripe = client
    params = {"plan": "unsold", "user_id": "synthetic-a"}
    assert http.get("/create-checkout-session", params=params).status_code == 400
    stripe.create.assert_not_called()
    stripe.create.side_effect = stripe.list.side_effect = stripe.retrieve.side_effect = RuntimeError("synthetic error")
    assert http.get("/create-checkout-session", params=params | {"plan": "pro"}).status_code == 500
    assert http.get("/api/payment-history", params=params).status_code == 500
    assert http.get("/payment-success", params={"session_id": "synthetic"}).status_code == 500


def test_paid_return_replay_and_unpaid_return(client, credits):
    http, stripe = client
    stripe.retrieve.side_effect = [session(), session(), session(paid=False)]
    for status in (200, 200, 400):
        assert http.get("/payment-success", params={"session_id": "synthetic-session"}).status_code == status
    assert credits.get_user_credits("synthetic-a") == 6


def test_legacy_and_wrapped_credits(credits):
    with open(credits.DB_FILE, "w", encoding="utf-8") as file:
        json.dump({"synthetic-legacy": {"credits": 2}}, file)
    assert credits.get_user_credits("synthetic-legacy") == 2
    assert credits.deduct_credit("synthetic-legacy")
    assert credits.deduct_credit("synthetic-legacy")
    assert not credits.deduct_credit("synthetic-legacy")
    assert credits.get_user_credits("synthetic-new") == 1
    assert credits.add_credits_for_session("synthetic-new", "synthetic-session", 5)
    assert not credits.add_credits_for_session("synthetic-new", "synthetic-session", 5)
    assert credits.get_user_credits("synthetic-new") == 6
    with open(credits.DB_FILE, encoding="utf-8") as file:
        assert json.load(file)["processed_sessions"] == ["synthetic-session"]


def test_malformed_legacy_state_defaults_to_empty(credits):
    with open(credits.DB_FILE, "w", encoding="utf-8") as file:
        file.write("{")
    assert credits.get_user_credits("synthetic-new") == 1


@pytest.mark.parametrize(
    ("workflow", "raw", "expected"),
    [
        ("analysis", ['{"dish":"Apple"}'], "Apple"),
        ("recipe", ["rice", '{"recipes":[{"title":"Rice bowl","ingredients":["rice"],"instructions":"Cook."}]}'], "Rice bowl"),
        ("analysis", [], "Error processing request"),
        ("unknown", [], "Invalid workflow selection"),
    ],
)
def test_callback_spends_before_execution(application, credits, v1, monkeypatch, workflow, raw, expected):
    tools = v1("src.tools")
    replies = [{"choices": [{"message": {"content": content}}]} for content in raw]
    # Fail the first attempt, then either return the scripted calls or exhaust.
    mock = Mock(side_effect=[TimeoutError("timeout"), *replies] if replies else TimeoutError("timeout"))
    monkeypatch.setattr(tools.litellm, "completion", mock)
    deduct = Mock(wraps=credits.deduct_credit)
    monkeypatch.setattr(credits, "deduct_credit", deduct)
    image = Image.new("RGB", (24, 24), "orange")
    assert expected in application.analyze_food(image, "", workflow, "synthetic-a")
    deduct.assert_called_once_with("synthetic-a")
    assert credits.get_user_credits("synthetic-a") == 0
    assert mock.call_count == (len(raw) + 1 if raw else 5 if workflow == "analysis" else 0)
    assert "Out of credits" in application.analyze_food(image, "", workflow, "synthetic-a")
    assert "Session authentication error" in application.analyze_food(image, "", workflow, "")
    assert "Please upload" in application.analyze_food(None, "", workflow, "synthetic-a")
