"""Real protected HTTP bridge and PostgreSQL, synthetic provider transport."""

from base64 import b64encode
from io import BytesIO
import json
from PIL import Image
import pytest

MEDIA = "application/vnd.nutrition-coach.ai.v2+json"
VERSION = "ai.v2.0"


def request_body(workflow="analysis"):
    buf = BytesIO()
    Image.new("RGB", (10, 10), "green").save(buf, format="PNG")
    return dict(
        image=b64encode(buf.getvalue()).decode(),
        workflow=workflow,
        dietary_restrictions="",
    )


def recognized():
    return dict(
        schema_version=VERSION,
        decision="detected",
        items=[
            dict(
                label="apple",
                ingredients=[],
                candidates=[],
                portion=None,
                ambiguous=False,
                confidence=None,
            )
        ],
    )


def candidate():
    return dict(
        schema_version=VERSION,
        recognition=recognized(),
        nutrition=dict(
            schema_version=VERSION,
            description="apple",
            portion=None,
            basis="pictured_portion",
            provenance="model_estimate",
            missing=["portion", "fat_g"],
            warnings=[],
            nutrients=dict(
                energy_kcal=50,
                protein_g=0,
                carbohydrate_g=12,
                fat_g=None,
                micronutrients=[],
            ),
        ),
    )


@pytest.mark.parametrize(
    "mode", ["retry", "fallback", "timeout", "malformed", "refusal", "no_food"]
)
def test_structured_single_debit(signed_in, monkeypatch, mode):
    from src import execution

    calls = []

    def send(route, system, data, image, timeout):
        calls.append(route.model)
        if mode == "timeout" or (mode in ("retry", "fallback") and len(calls) == 1):
            raise TimeoutError
        if mode == "refusal":
            return {"message": {"content": None, "refusal": "private"}}
        value = candidate()
        if mode == "no_food":
            value.update(
                recognition=dict(schema_version=VERSION, decision="no_food", items=[]),
                nutrition=None,
            )
        return {
            "message": {"content": "{" if mode == "malformed" else json.dumps(value)}
        }

    monkeypatch.setattr(execution, "transport", send)
    if mode == "fallback":
        monkeypatch.setenv("AI_VISION_FALLBACK_MODEL", "llava")
    headers = {"Accept": MEDIA}
    body = request_body()
    result = signed_in.post("/api/analyze", json=body, headers=headers)
    code, outcome, count = {
        "timeout": (504, "TIMEOUT", 3),
        "malformed": (502, "INVALID_OUTPUT", 2),
        "refusal": (200, "REFUSAL", 1),
        "no_food": (200, "NO_FOOD_DETECTED", 1),
    }.get(mode, (200, "PARTIAL_SUCCESS", 2))
    assert result.status_code == code
    assert result.json()["outcome"] == outcome and "private" not in result.text
    assert result.json()["operation_id"] == signed_in.headers["Idempotency-Key"]
    assert signed_in.post("/api/analyze", json=body, headers=headers).status_code == 409
    assert signed_in.get("/api/credits").json() == {"credits": 0}
    assert len(calls) == count
    if mode == "fallback":
        assert calls == ["llama3.2-vision", "llava"]


def test_version_and_bad_route_precede_charge(signed_in, monkeypatch):
    from src.contracts import MEDIA

    body = request_body()
    assert (
        signed_in.post(
            "/api/analyze", json=body, headers={"Accept": MEDIA.replace("v2", "v9")}
        ).status_code
        == 406
    )
    monkeypatch.setenv("VISION_PROVIDER", "groq")
    assert signed_in.post("/api/analyze", json=body).status_code == 503
    assert signed_in.post("/api/credits/initialize", json={}).json() == {"credits": 1}


def test_dietary_filter_stops_generation(signed_in, monkeypatch):
    from src import execution

    calls = []

    def send(route, system, data, image, timeout):
        calls.append(route.vision)
        value = (
            recognized()
            if route.vision
            else dict(
                schema_version=VERSION,
                allowed=[],
                excluded=[0],
                unresolved=[],
                warnings=[],
            )
        )
        return {"message": {"content": json.dumps(value)}}

    monkeypatch.setattr(execution, "transport", send)
    body = request_body("recipe")
    body["dietary_restrictions"] = "avoid apple"
    result = signed_in.post("/api/analyze", json=body, headers={"Accept": MEDIA})
    assert result.json()["outcome"] == "CLARIFICATION_REQUIRED"
    assert calls == [True, False]
    assert signed_in.get("/api/credits").json() == {"credits": 0}


def test_invalid_input_has_version_and_no_charge(signed_in):
    body = request_body()
    body["image"] = "???"
    response = signed_in.post("/api/analyze", json=body, headers={"Accept": MEDIA})
    assert response.status_code == 422 and response.json()["outcome"] == "INVALID_INPUT"
    assert signed_in.post("/api/credits/initialize", json={}).json() == {"credits": 1}


def test_retry_then_recipe_with_untrusted_labels(signed_in, monkeypatch):
    from src import execution

    calls = []

    def send(route, system, data, image, timeout):
        calls.append(route.vision)
        if len(calls) == 1:
            raise ConnectionError
        if route.vision:
            return {"message": {"content": recognized()}}
        meal = {
            "name": "<script>unsafe</script>",
            "description": None,
            "ingredients": [{"name": "apple", "amount": None, "source_id": 0}],
            "steps": ["Slice the apple."],
            "servings": 1,
            "prep_minutes": 1,
            "cook_minutes": 0,
            "nutrition": None,
            "warnings": [],
            "missing": ["nutrition", "description", "ingredient_amounts"],
        }
        return {"message": {"content": {"schema_version": VERSION, "recipes": [meal]}}}

    monkeypatch.setattr(execution, "transport", send)
    result = signed_in.post("/api/analyze", json=request_body("recipe"))
    assert result.status_code == 200
    assert (
        "&lt;script&gt;" in result.json()["html"]
        and "<script>" not in result.json()["html"]
    )
    assert calls == [True, True, False]
    assert signed_in.get("/api/credits").json() == {"credits": 0}
