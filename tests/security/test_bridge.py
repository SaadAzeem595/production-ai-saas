from uuid import uuid4
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from threading import Barrier

import pytest
from PIL import Image

ORIGIN = "https://app.example.test"


def typed_output(options, title, workflow="recipe"):
    from src.contracts import VERSION, NutritionAnalysisResult, RecipeResult
    from src.crew import terminal
    if workflow=="recipe":
        payload=RecipeResult(schema_version=VERSION,recipes=[dict(
            name=title,description=None,ingredients=[dict(name="apple",source_id=0,amount=None)],
            steps=["Slice the apple."],servings=1,prep_minutes=5,cook_minutes=0,
            warnings=[],nutrition=None,missing=["description","nutrition","ingredient_amounts"])])
    else:
        payload=NutritionAnalysisResult(schema_version=VERSION,description=title,portion=None,
            basis="pictured_portion",provenance="model_estimate",warnings=[],missing=["portion"],
            nutrients=dict(energy_kcal=40,protein_g=8,carbohydrate_g=1,fat_g=0,micronutrients=[]))
    return terminal(options["execution"],options["operation_id"],"PARTIAL_SUCCESS",payload)


def image_payload(workflow="recipe", color="red"):
    image = BytesIO()
    Image.new("RGB", (24, 24), color).save(image, format="PNG")
    return {
        "image": b64encode(image.getvalue()).decode("ascii"),
        "workflow": workflow,
        "dietary_restrictions": "vegan",
    }


def test_public_shell_and_script(http):
    document = http.get("/")
    assert document.status_code == 200
    assert "AI Saad" in document.text
    assert http.get("/config").status_code == 200
    assert http.get("/examples/food-1.jpg").headers["content-type"] == "image/jpeg"
    assert http.get("/examples/other.jpg").status_code == 404
    browser = http.get("/ui/secure_browser.js").text
    assert 'credentials: "same-origin"' in browser
    assert "mountSignIn" in browser and "mountUserButton" in browser
    assert "clerk-user-id-field" not in document.text
    assert "localStorage" not in browser and "sessionStorage" not in browser


def test_database_lifespan_is_composed_with_gradio(modules, monkeypatch):
    from unittest.mock import Mock

    from fastapi.testclient import TestClient

    app = modules.application.app
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/").status_code == 200
        assert app.state.database is None
    engine = Mock()
    monkeypatch.setattr("database.session.create_engine", engine)
    monkeypatch.setenv("DATABASE_URL", "postgresql://nutrition_identity:synthetic@127.0.0.1/fixture")
    with TestClient(app, base_url=ORIGIN) as client:
        assert client.get("/").status_code == 200
        assert app.state.database is not None
        engine.return_value.connect.assert_not_called()
    assert app.state.database is None
    engine.return_value.dispose.assert_called_once()


@pytest.mark.parametrize(("method", "path"), [
    ("POST", "/gradio_api/run/analyze_food"),
    ("POST", "/gradio_api/call/analyze_food"),
    ("POST", "/gradio_api/queue/join"),
    ("POST", "/gradio_api/upload"),
    ("GET", "/gradio_api/queue/data"),
    ("GET", "/gradio_api/call/analyze_food/example-event"),
    ("GET", "/gradio_api/file=internal-placeholder.txt"),
    ("GET", "/gradio_api/stream/example-session"),
])
def test_disabled_gradio_private_routes(http, signed_in, method, path):
    assert signed_in.request(method, path).status_code == 404
    signed_in.cookies.clear()
    assert http.request(method, path).status_code == 404


def test_analysis_denial_runs_no_business_logic(http, application, token):
    _, credits = application
    assert http.post("/api/analyze", json=image_payload(), headers={"Origin": ORIGIN}).status_code == 401
    http.cookies.set("__session", token())
    assert http.post("/api/analyze", json=image_payload()).status_code == 403
    payload = image_payload()
    assert http.post(
        "/api/analyze", json={**payload, "clerk_user_id": "user_b"}, headers={"Origin": ORIGIN},
    ).status_code == 400
    assert http.post(
        "/api/analyze", json={**payload, "image": "invalid-image"}, headers={"Origin": ORIGIN},
    ).status_code == 422
    assert http.post("/api/analyze", json={**payload, "workflow": []}, headers={"Origin": ORIGIN}).status_code == 400
    assert not credits.exists()


@pytest.mark.parametrize("workflow", ["analysis", "recipe"])
def test_authorized_workflow_spends_only_own_credit(signed_in, application, token, workflow, monkeypatch):
    app, _ = application
    paths = []

    class FakeCrew:
        def __init__(self, image_data, **kwargs):
            self.options=kwargs
            paths.append(Path(image_data))
            assert paths[-1].is_file()

        def crew(self):
            return self

        def kickoff(self, inputs):
            assert inputs["workflow_type"] == workflow
            assert inputs["dietary_restrictions"] == "vegan"
            assert Path(inputs["uploaded_image"]) == paths[-1]
            hostile = "<img src=x onerror=alert(1)>"
            return typed_output(self.options,hostile,workflow)

    monkeypatch.setitem(app.state._state, "workflow_classes", {workflow: FakeCrew})
    response = signed_in.post("/api/analyze", json=image_payload(workflow))
    assert response.status_code == 200, response.text
    assert "<img src=x" not in response.json()["html"]
    assert "&lt;img" in response.json()["html"]
    assert response.headers["cache-control"] == "no-store"
    assert len(paths) == 1 and not paths[0].exists()
    assert signed_in.get("/api/credits").json() == {"credits": 0}
    assert signed_in.post("/api/credits/initialize", json={}).json() == {"credits": 0}
    assert signed_in.post("/api/analyze", json=image_payload(workflow)).status_code == 409
    signed_in.headers["Idempotency-Key"] = str(uuid4())
    assert signed_in.post("/api/analyze", json=image_payload(workflow)).status_code == 409
    signed_in.cookies.set("__session", token(subject="user_b"))
    assert signed_in.post("/api/credits/initialize", json={}).json() == {"credits": 1}
    assert len(paths) == 1


def test_expiry_before_spending(signed_in, application, clerk, monkeypatch):
    from fastapi import HTTPException

    verify = clerk.verify
    calls = 0

    def expiring(token):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise HTTPException(401, "Session expired.")
        return verify(token)

    monkeypatch.setattr(clerk, "verify", expiring)
    response = signed_in.post("/api/analyze", json=image_payload())
    assert response.status_code == 401 and calls == 2
    assert not application[1].exists()


def test_image_and_body_limits_precede_spend(signed_in, application):
    image = BytesIO()
    Image.new("RGB", (4097, 1)).save(image, format="PNG")
    assert signed_in.post("/api/analyze", json={
        **image_payload(),
        "image": b64encode(image.getvalue()).decode("ascii"),
    }).status_code == 422
    assert signed_in.post("/api/analyze", json={
        **image_payload(),
        "image": b64encode(b"0" * (5 * 1024 * 1024 + 1)).decode("ascii"),
    }).status_code == 413
    assert signed_in.post(
        "/api/analyze", content=b"0" * 7_000_001, headers={"Content-Type": "application/json"},
    ).status_code == 413
    assert not application[1].exists()


def test_workflow_failure_keeps_private_details_out_of_response_and_logs(
    signed_in, application, monkeypatch, caplog,
):
    marker = "synthetic private workflow details"

    def broken_workflow(**kwargs):
        raise RuntimeError(marker)

    app, _ = application
    monkeypatch.setitem(app.state._state, "workflow_classes", {"recipe": broken_workflow})
    response = signed_in.post("/api/analyze", json=image_payload())
    assert response.status_code == 502
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-request-id"] in caplog.text
    assert marker not in caplog.text and marker not in response.text


def test_concurrent_owners_receive_only_their_own_image_result(application, token, monkeypatch, http):
    app, _ = application
    concurrent = Barrier(2, timeout=10)
    paths = []

    class FakeCrew:
        def __init__(self, image_data, **kwargs):
            self.options=kwargs
            self.path = Path(image_data)
            paths.append(self.path)

        def crew(self):
            return self

        def kickoff(self, inputs):
            concurrent.wait()
            with Image.open(self.path) as image:
                red, _, blue = image.getpixel((0, 0))
            return typed_output(self.options,"red result" if red > blue else "blue result")

    monkeypatch.setitem(app.state._state, "workflow_classes", {"recipe": FakeCrew})

    def submit(subject, color):
        # Both requests share one application lifespan and independent session headers.
        headers = {"Origin": ORIGIN, "Idempotency-Key": str(uuid4()),
                   "Cookie": "__session=" + token(subject)}
        response = http.post("/api/analyze", headers=headers, json=image_payload(color=color))
        assert response.status_code == 200
        assert http.get("/api/credits", headers=headers).json() == {"credits": 0}
        return response.json()["html"]

    with ThreadPoolExecutor(max_workers=2) as executor:
        red = executor.submit(submit, "user_a", "red")
        blue = executor.submit(submit, "user_b", "blue")
        assert "red result" in red.result() and "blue result" not in red.result()
        assert "blue result" in blue.result() and "red result" not in blue.result()
    assert len(set(paths)) == 2 and all(not path.exists() for path in paths)


@pytest.mark.parametrize("bad",[TimeoutError,{},None,{"recipes":"bad"}])
def test_bad_provider_is_charged_once(signed_in,application,monkeypatch,bad):
    calls=[]
    class Broken:
        def __init__(self,**kwargs):
            calls.append(1)

        def crew(self):
            return self

        def kickoff(self,inputs):
            if bad is TimeoutError:
                raise TimeoutError
            return bad

    monkeypatch.setitem(application[0].state._state,"workflow_classes",{"recipe":Broken})
    assert signed_in.post("/api/analyze",json=image_payload()).status_code==502
    assert signed_in.post("/api/analyze",json=image_payload()).status_code==409
    assert calls==[1] and signed_in.get("/api/credits").json()=={"credits":0}
