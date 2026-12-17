from uuid import uuid4
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from PIL import Image

from evaluation.baseline_source import offline_source

ORIGIN = "https://app.example.test"
ISSUER = "https://clerk.example.test"
BASE_URL = ORIGIN


@pytest.fixture(scope="module")
def source(tmp_path_factory, postgres_cluster):
    directory = tmp_path_factory.mktemp("task02")
    with offline_source(directory, current=True) as import_source:
        examples = directory / "examples"
        examples.mkdir()
        for index in range(1, 5):
            Image.new("RGB", (20, 20), "orange").save(examples / f"food-{index}.jpg")
        yield directory, import_source


@pytest.fixture(scope="module")
def modules(source):
    _, import_source = source
    with pytest.MonkeyPatch.context() as setup:
        setup.setenv("CLERK_PUBLISHABLE_KEY", "pk_test_synthetic")
        application = import_source("app")
    return SimpleNamespace(
        application=application,
        auth=import_source("server_auth"),
        credits=import_source("credits_manager"),
        limits=import_source("api_security"),
        checkout=import_source("checkout"),
    )


@pytest.fixture(scope="module")
def signing_keys():
    return [rsa.generate_private_key(public_exponent=65537, key_size=2048) for _ in range(2)]


@pytest.fixture
def token(signing_keys):
    def mint(subject="user_a", *, kid="key-a", signer=0, **overrides):
        now = int(time.time())
        claims = {
            "iss": ISSUER, "sub": subject, "sid": f"session_{subject}",
            "azp": ORIGIN, "aud": "nutrition", "exp": now + 600, "iat": now, "nbf": now,
        }
        claims.update(overrides)
        return jwt.encode(claims, signing_keys[signer], algorithm="RS256", headers={"kid": kid})
    return mint


@pytest.fixture
def clerk(modules, signing_keys, monkeypatch):
    verifier = modules.auth.ClerkVerifier(ISSUER, [ORIGIN], "nutrition")
    monkeypatch.setattr(verifier, "_download_keys", lambda: {"key-a": signing_keys[0].public_key()})
    return verifier


@pytest.fixture
def stripe_services(modules, monkeypatch):
    monkeypatch.setenv("APP_PUBLIC_ORIGIN", ORIGIN)
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_synthetic")
    monkeypatch.setenv("STRIPE_TEST_ACCOUNT_ID", "acct_synthetic")
    monkeypatch.setenv("STRIPE_PRICE_PRO_ID", "price_pro")
    monkeypatch.setenv("STRIPE_PRICE_TEAM_ID", "price_team")
    monkeypatch.setenv("STRIPE_PRODUCT_PRO_ID", "prod_pro")
    monkeypatch.setenv("STRIPE_PRODUCT_TEAM_ID", "prod_team")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_synthetic")
    checkout = modules.checkout.Checkout(True)
    assert checkout.enabled
    from unittest.mock import Mock

    client = Mock()
    checkout.client = client
    client.v1.accounts.retrieve_current.return_value = {"id": "acct_synthetic"}
    client.v1.prices.retrieve.side_effect = lambda price: {
        "id": price, "product":price.replace("price_", "prod_"), "active": True, "livemode": False, "currency": "usd",
        "type": "one_time", "unit_amount": 500 if price == "price_pro" else 2000,
    }
    client.v1.checkout.sessions.create.return_value = {"id":"cs_test_Synthetic","url": "https://checkout.stripe.com/mock"}
    client.v1.checkout.sessions.list.return_value = SimpleNamespace(data=[])
    return checkout, client


@pytest.fixture
def application(modules, clerk, stripe_services, tmp_path, monkeypatch, billing_target):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    sandbox_file = tmp_path / "credits.json"
    monkeypatch.setenv("DATABASE_URL",billing_target.runtime.render_as_string(hide_password=False))
    monkeypatch.setenv("FULFILLMENT_DATABASE_URL",billing_target.role("nutrition_fulfillment").render_as_string(hide_password=False))
    monkeypatch.setenv("CREDIT_DIGEST_SECRET", "s"*32)
    app = modules.application.app
    monkeypatch.setitem(app.state._state, "clerk", clerk)
    monkeypatch.setitem(app.state._state, "limits", modules.limits.RequestLimits())
    monkeypatch.setitem(app.state._state, "sandbox_enabled", True)
    monkeypatch.setitem(app.state._state, "credit_issuer", ISSUER)
    monkeypatch.setitem(app.state._state, "checkout", stripe_services[0])
    return app, sandbox_file


@pytest.fixture
def http(application):
    app, _ = application
    with TestClient(app, base_url=BASE_URL) as client:
        client.headers["Idempotency-Key"]=str(uuid4())
        yield client


@pytest.fixture
def signed_in(http, token):
    http.cookies.set("__session", token())
    http.headers["Origin"] = ORIGIN
    return http
