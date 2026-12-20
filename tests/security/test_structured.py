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
def test_structured_single_debit(
    signed_in, monkeypatch, mode, caplog, postgres_cluster, billing_target
):
    from src import execution
    from evaluation.structured import observation

    caplog.set_level("INFO", logger="src.execution")
    caplog.set_level("INFO", logger="app")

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

    def events(prefix):
        return [
            json.loads(r.getMessage()[len(prefix) :])
            for r in caplog.records
            if r.getMessage().startswith(prefix)
        ]

    (terminal,) = events("ai_terminal ")
    row = observation(terminal, events("ai_attempt "), "mock")
    assert len(row["attempts"]) == count
    assert terminal["trace"] == result.json()["trace"]
    assert terminal["settlement"] == {
        "timeout": "timeout",
        "refusal": "failed",
        "malformed": "invalid",
    }.get(mode, "success")
    with postgres_cluster.admin(billing_target.name) as connection:
        state = connection.execute(
            """SELECT r.state, r.outcome, count(l.id), sum(l.delta)
               FROM nutrition_billing.reservations r
               JOIN nutrition_billing.ledger l ON l.owner=r.owner AND l.ref=r.ref
               WHERE r.ref=%s AND l.kind='use' GROUP BY r.state, r.outcome""",
            (result.json()["operation_id"],),
        ).fetchall()
    assert state == [("captured", terminal["settlement"], 1, -1)]
    if mode == "fallback":
        assert calls == ["llama3.2-vision", "llava"]


def test_invalid_input_after_capture(signed_in, monkeypatch):
    from src.crew import NourishBotAnalysisCrew, terminal

    def invalid(self, inputs):
        return terminal(self.ctx, self.ref, "INVALID_INPUT")

    monkeypatch.setattr(NourishBotAnalysisCrew, "kickoff", invalid)
    response = signed_in.post(
        "/api/analyze", json=request_body(), headers={"Accept": MEDIA}
    )
    assert (
        response.status_code == 502 and response.json()["outcome"] == "INVALID_OUTPUT"
    )
    assert signed_in.get("/api/credits").json() == {"credits": 0}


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


def test_lost_acknowledgement_after_commit(
    signed_in, modules, monkeypatch, postgres_cluster, billing_target, caplog
):
    from src import execution

    calls = []

    def send(*args):
        calls.append(1)
        return {"message": {"content": candidate()}}

    monkeypatch.setattr(execution, "transport", send)
    original = modules.credits.Credits.operate

    def lose_ack(self, action, *args, **kwargs):
        result = original(self, action, *args, **kwargs)
        if action == "success":
            raise ConnectionError("synthetic lost acknowledgement")
        return result

    monkeypatch.setattr(modules.credits.Credits, "operate", lose_ack)
    body = request_body()
    response = signed_in.post("/api/analyze", json=body)
    assert response.status_code == 503
    assert "unconfirmed" in response.text and "synthetic lost" not in response.text
    assert "ai_reconciliation" in caplog.text
    assert signed_in.post("/api/analyze", json=body).status_code == 409
    assert calls == [1]
    with postgres_cluster.admin(billing_target.name) as connection:
        row = connection.execute(
            """SELECT r.outcome, count(l.id), sum(l.delta)
               FROM nutrition_billing.reservations r
               JOIN nutrition_billing.ledger l ON l.owner=r.owner AND l.ref=r.ref
               WHERE r.ref=%s AND l.kind='use' GROUP BY r.outcome""",
            (signed_in.headers["Idempotency-Key"],),
        ).fetchall()
    assert row == [("success", 1, -1)]
