import time

import pytest
import requests

ORIGIN = "https://app.example.test"


@pytest.mark.parametrize("changes", [
    {"exp": 1},
    {"nbf": int(time.time()) + 3600},
    {"iat": int(time.time()) + 3600},
    {"iss": "https://other.example.test"},
    {"aud": "wrong"},
    {"aud": None},
    {"azp": "https://other.example.test"},
    {"azp": None},
    {"sub": ""},
    {"sid": ""},
    {"sts": "pending"},
    {"signer": 1},
    {"kid": "unknown"},
])
def test_bad_claims_and_keys(http, token, application, changes):
    http.cookies.set("__session", token(**changes))
    response = http.get("/api/credits")
    assert response.status_code == 401
    assert response.headers["cache-control"] == "no-store"
    assert not application[1].exists()


@pytest.mark.parametrize("malformed", [None, "not-a-token", "a.b.c"])
def test_missing_or_malformed(http, malformed):
    if malformed:
        http.cookies.set("__session", malformed)
    assert http.get("/api/credits").status_code == 401


def test_rotation_and_jwks_outage(http, token, clerk, signing_keys, monkeypatch):
    http.cookies.set("__session", token())
    assert http.get("/api/credits").status_code == 200
    monkeypatch.setattr(clerk, "_last_attempt", float("-inf"))
    monkeypatch.setattr(clerk, "_download_keys", lambda: {"key-b": signing_keys[1].public_key()})
    http.cookies.set("__session", token(kid="key-b", signer=1))
    assert http.get("/api/credits").status_code == 200
    http.cookies.set("__session", token())
    assert http.get("/api/credits").status_code == 401

    def unavailable():
        raise requests.ConnectionError("must not appear")

    monkeypatch.setattr(clerk, "_last_attempt", float("-inf"))
    monkeypatch.setattr(clerk, "_expires", 0)
    monkeypatch.setattr(clerk, "_download_keys", unavailable)
    response = http.get("/api/credits")
    assert response.status_code == 503
    assert "must not appear" not in response.text


def test_missing_and_wrong_origin(http, token):
    http.cookies.set("__session", token())
    assert http.post("/api/credits/initialize", json={}).status_code == 403
    hostile = {"Origin": "https://other.example.test"}
    assert http.post("/api/credits/initialize", json={}, headers=hostile).status_code == 403
    preflight = http.options(
        "/api/credits/initialize", headers={**hostile, "Access-Control-Request-Method": "POST"}
    )
    assert "access-control-allow-origin" not in preflight.headers
    assert http.get("/api/credits", headers=hostile).status_code == 403


def test_credit_ownership_and_read_only_balance(signed_in, token, application):
    client = signed_in
    assert client.get("/api/credits").json() == {"credits": 0}
    assert not application[1].exists()
    assert client.post("/api/credits/initialize", json={}).json() == {"credits": 1}
    assert client.post("/api/credits/initialize", json={}).json() == {"credits": 1}
    client.cookies.set("__session", token(subject="user_b"))
    assert client.get("/api/credits").json() == {"credits": 0}
    assert client.get("/api/credits?user_id=user_a").status_code == 400
    assert client.get("/api/payment-history?user_id=user_a").status_code == 400
    assert client.post("/api/credits/initialize", json={"user_id": "user_a"}).status_code == 400


def test_issuer_binding_and_mode_gate(signed_in, application, monkeypatch):
    app, file = application
    monkeypatch.setitem(app.state._state, "sandbox_enabled", False)
    assert signed_in.post("/api/credits/initialize", json={}).status_code == 503
    monkeypatch.setitem(app.state._state, "credit_issuer", "https://other.example.test")
    assert signed_in.get("/api/credits").status_code == 503
    assert not file.exists()


def test_legacy_flat_state_preserves_zero_and_existing_balances(signed_in, application, token):
    _, credit_file = application
    credit_file.write_text('{"user_a":{"credits":0},"user_b":{"credits":7}}', encoding="utf-8")
    assert signed_in.post("/api/credits/initialize", json={}).json() == {"credits": 0}
    signed_in.cookies.set("__session", token("user_b"))
    assert signed_in.get("/api/credits").json() == {"credits": 7}
    assert signed_in.post("/api/credits/initialize", json={}).json() == {"credits": 7}


def test_unsigned_token(http, token):
    import jwt

    claims = jwt.decode(token(), options={"verify_signature": False})
    http.cookies.set("__session", jwt.encode(claims, "", algorithm="none"))
    assert http.get("/api/credits").status_code == 401


def test_request_limit(signed_in, application):
    app, _ = application
    for _ in range(12):
        assert signed_in.get("/api/payment-history").status_code == 200
    response = signed_in.get("/api/payment-history")
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"


def test_fixed_jwks_source_and_verifies_downloaded_key(http, token, clerk, signing_keys, monkeypatch):
    import json
    from unittest.mock import Mock

    import jwt

    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(signing_keys[0].public_key(), as_dict=True)
    public_jwk.update(kid="key-a", alg="RS256", use="sig")
    response = Mock()
    response.status_code = 200
    response.iter_content.return_value = [json.dumps({"keys": [public_jwk]}).encode()]
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    get = Mock(return_value=response)
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(clerk, "_download_keys", type(clerk)._download_keys.__get__(clerk))
    http.cookies.set("__session", token())
    assert http.get("/api/credits").status_code == 200
    assert get.call_args.args == ("https://clerk.example.test/.well-known/jwks.json",)
    assert get.call_args.kwargs["allow_redirects"] is False
    assert get.call_args.kwargs["timeout"] == (2, 3)
