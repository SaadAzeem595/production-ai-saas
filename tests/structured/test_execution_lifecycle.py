"""Exercise the protected runner with a credit spy, without a database."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import Mock, call
from uuid import uuid4
import time

import pytest
from PIL import Image

from evaluation.baseline_source import offline_source


@pytest.fixture(scope="module")
def runner(tmp_path_factory):
    directory = tmp_path_factory.mktemp("offline-lifecycle")
    with offline_source(directory, current=True) as load:
        examples = directory / "examples"
        examples.mkdir()
        for index in range(1, 5):
            Image.new("RGB", (8, 8)).save(examples / f"food-{index}.jpg")
        with pytest.MonkeyPatch.context() as setup:
            setup.setenv("CLERK_PUBLISHABLE_KEY", "pk_test_synthetic")
            yield load("app"), load("src.execution"), load("src.crew")


@pytest.mark.parametrize(
    "mode", ["retry", "fallback", "invalid", "expired", "busy", "conflict", "lost"]
)
def test_capture_boundary(runner, mode, monkeypatch):
    app, execution, crew = runner
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    if mode == "fallback":
        monkeypatch.setenv("AI_VISION_FALLBACK_MODEL", "llava")
    image = BytesIO()
    Image.new("RGB", (8, 8)).save(image, format="PNG")
    owner = SimpleNamespace(expires_at=time.time() + 120)
    verify = Mock(side_effect=[owner, None if mode == "expired" else owner])
    server = SimpleNamespace(
        state=SimpleNamespace(clerk=SimpleNamespace(verify=verify))
    )
    credits = Mock()
    credits.reserve.return_value = 1
    credits.capture.return_value = True
    credits.operate.side_effect = lambda status, *args, **kwargs: status
    monkeypatch.setattr(app, "Credits", lambda *_: credits)
    ref = uuid4()
    attempts = []

    def send(route, *_):
        attempts.append(route.model)
        if len(attempts) == 1:
            raise TimeoutError
        recognition = dict(schema_version=app.VERSION, decision="no_food", items=[])
        candidate = dict(
            schema_version=app.VERSION, recognition=recognition, nutrition=None
        )
        return {"message": {"content": candidate}}

    monkeypatch.setattr(execution, "transport", send)
    if mode == "invalid":
        monkeypatch.setattr(
            crew.NourishBotAnalysisCrew,
            "kickoff",
            lambda self, inputs: crew.terminal(self.ctx, self.ref, "INVALID_INPUT"),
        )
    args = (server, image.getvalue(), "", "analysis", "fixture", owner, ref)
    reserve = call.reserve(ref, "analysis", image.getvalue(), "")
    if mode == "busy":
        from threading import BoundedSemaphore

        monkeypatch.setattr(execution, "SLOTS", BoundedSemaphore(0))
        with pytest.raises(app.HTTPException) as caught:
            app.analyze_food(*args)
        assert caught.value.status_code == 503
        assert not credits.method_calls and not attempts
        return
    if mode in ("conflict", "lost"):
        credits.operate.side_effect = [
            ConnectionError() if mode == "lost" else "conflict"
        ]
        with pytest.raises(app.HTTPException) as caught:
            app.analyze_food(*args)
        assert caught.value.status_code == 503
        assert credits.method_calls == [
            reserve,
            call.capture(ref, 1),
            call.operate("success", ref, fence=1),
        ]
        assert len(attempts) == 2
        return
    if mode == "expired":
        with pytest.raises(app.HTTPException) as caught:
            app.analyze_food(*args)
        assert caught.value.status_code == 401
        assert credits.method_calls == [reserve, call.release(ref, 1)]
        assert not attempts
        return

    result = app.analyze_food(*args)
    status = "invalid" if mode == "invalid" else "success"
    assert credits.method_calls == [
        reserve,
        call.capture(ref, 1),
        call.operate(status, ref, fence=1),
    ]
    if mode == "invalid":
        assert result.outcome == "INVALID_OUTPUT" and not attempts
    else:
        assert result.outcome == "NO_FOOD_DETECTED"
        assert attempts == [
            "llama3.2-vision",
            "llava" if mode == "fallback" else "llama3.2-vision",
        ]
