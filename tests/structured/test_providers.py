import json
from types import SimpleNamespace

import pytest
import requests

from evaluation.structured import summarize
from src.contracts import VERSION, FoodRecognitionResult
from src.providers import Failure, configured, normalize, translate, transport
from src.execution import Execution


@pytest.fixture(autouse=True)
def local_only(monkeypatch):
    monkeypatch.delenv("AI_NATIVE_SCHEMA_MODELS", raising=False)
    for key in (
        "OLLAMA_HOST",
        "OLLAMA_MODEL",
        "OLLAMA_VISION_MODEL",
        "VERCEL",
        "AI_RESEARCH_MODE",
        "AI_VISION_FALLBACK_MODEL",
        "AI_TEXT_FALLBACK_MODEL",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("VISION_PROVIDER", "ollama")


def message(content=None, **kwargs):
    return dict(choices=[dict(message=dict(content=content, **kwargs))])


def ok():
    return message(
        json.dumps(dict(schema_version=VERSION, decision="no_food", items=[]))
    )


@pytest.mark.parametrize(
    "raw",
    [
        None,
        {},
        {"choices": []},
        message(),
        message("  "),
        message(reasoning_content="hidden"),
        message(5),
        message([{"type": "unknown"}]),
        message(tool_calls=[{}]),
        message("{}", tool_calls={}),
        message(
            parsed={},
            tool_calls=[dict(id="1", function=dict(name="x", arguments="{}"))],
        ),
    ],
)
def test_bad_content(raw):
    with pytest.raises(Failure):
        normalize(raw)


def test_tool_only():
    call = dict(id="1", function=dict(name="lookup", arguments='{"index":0}'))
    reply = normalize(message(tool_calls=[call]))
    assert reply.kind == "calls" and reply.value[0].arguments == {"index": 0}
    with pytest.raises(Failure) as caught:
        normalize(message(tool_calls=[call], refusal="blocked"))
    assert caught.value.outcome == "REFUSAL"
    with pytest.raises(Failure):
        normalize(message("mixed", tool_calls=[call]))
    assert (
        normalize(
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="ok"))]
            )
        ).value
        == "ok"
    )
    assert normalize(message([{"type": "text", "text": "one"}])).value == "one"
    assert normalize(message(parsed={"answer": 1})).kind == "structured"


def http(status, delay=None):
    return requests.HTTPError(
        response=SimpleNamespace(status_code=status, headers={"Retry-After": delay})
    )


@pytest.mark.parametrize(
    "status,kind,retry",
    [
        (400, "invalid_request", False),
        (401, "authentication", False),
        (403, "permission", False),
        (404, "invalid_request", False),
        (408, "timeout", True),
        (429, "rate", True),
        (500, "unavailable", True),
        (503, "unavailable", True),
    ],
)
def test_http_errors(status, kind, retry):
    error = translate(http(status)).error
    assert (error.category, error.retryable) == (kind, retry)


def execute(script, calls, waits, clock=lambda: 0):
    def send(route, system, data, image, timeout):
        calls.append((route.model, timeout))
        value = script.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    context = Execution(
        "recipe", send=send, clock=clock, sleep=waits.append, jitter=lambda x, y: y
    )
    return context.ask("recognition", FoodRecognitionResult, {}, "synthetic")


@pytest.mark.parametrize(
    "first",
    [
        http(429, "3"),
        http(503),
        TimeoutError(),
        requests.ConnectionError(),
        None,
        message("{"),
    ],
)
def test_transient_recovery(first):
    calls, waits = [], []
    assert execute([first, ok()], calls, waits).decision == "no_food"
    assert len(calls) == 2
    assert waits == (
        [3]
        if isinstance(first, requests.HTTPError) and first.response.status_code == 429
        else [0.5]
    )


@pytest.mark.parametrize(
    "script,n",
    [
        ([http(401)], 1),
        ([http(403)], 1),
        ([http(404)], 1),
        ([http(429, "120")], 1),
        ([message(refusal="blocked")], 1),
        ([None, None], 2),
        ([TimeoutError()] * 3, 3),
        ([message('{"schema_version":"v0"}')], 1),
    ],
)
def test_stopping(script, n, monkeypatch):
    monkeypatch.setenv("AI_VISION_FALLBACK_MODEL", "llava")
    calls = []
    with pytest.raises(Failure):
        execute(script, calls, [])
    assert len(calls) == n


def test_deadline():
    calls = []
    clock = iter([0, 89, 89.1, 89.2, 91])
    with pytest.raises(Failure) as caught:
        execute([TimeoutError(), ok()], calls, [], lambda: next(clock, 91))
    assert caught.value.outcome == "TIMEOUT" and len(calls) == 1


def test_fallback_and_research(monkeypatch):
    monkeypatch.setenv("AI_VISION_FALLBACK_MODEL", "llama3.2")
    with pytest.raises(Failure):
        configured(True)
    monkeypatch.setenv("AI_VISION_FALLBACK_MODEL", "llava")
    calls = []
    execute([http(503), ok()], calls, [])
    assert [c[0] for c in calls] == ["llama3.2-vision", "llava"]
    monkeypatch.setenv("AI_RESEARCH_MODE", "true")
    assert configured(True).alternate is None


def test_ollama_transport(monkeypatch):
    def fake(url, **kw):
        assert url.startswith("http://localhost:")
        assert kw["json"]["messages"][1]["images"] == ["synthetic"]
        assert kw["timeout"] == 3 and kw["allow_redirects"] is False
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: ok())

    monkeypatch.setattr(requests, "post", fake)
    assert transport(configured(True), "", "", "synthetic", 3) == ok()
    with pytest.raises(Failure):
        transport(configured(False), "", "", "synthetic", 3)


@pytest.mark.parametrize(
    "provider", ["gemini", "github", "openrouter", "watsonx", "groq"]
)
def test_single_attempt_adapter(monkeypatch, provider):
    import sys

    monkeypatch.setenv("LLM_PROVIDER", provider)
    key = (
        "IBM_WATSONX_APIKEY" if provider == "watsonx" else provider.upper() + "_API_KEY"
    )
    monkeypatch.setenv(key, "synthetic")

    def complete(**options):
        assert options["num_retries"] == 0 and options["timeout"] == 3
        return ok()

    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=complete))
    assert transport(configured(False), "", "", None, 3) == ok()


def test_observations():
    assert summarize([])["p95_ms"] is None
    row = dict(
        workflow="recipe",
        mode="mock",
        schema_version=VERSION,
        outcome="SUCCESS",
        retries=1,
        fallback=0,
        duration_ms=10,
        attempts=[dict(outcome="timeout"), dict(outcome="valid", input_tokens=3)],
    )
    result = summarize([row, dict(row, duration_ms=30)])
    assert (
        result["mean_ms"] == 20
        and result["p95_ms"] == 30
        and result["recovery_rate"] == 1
    )
    assert result["input_tokens"] == 6 and result["estimated_cost_usd"] is None
    with pytest.raises(ValueError):
        summarize([row, dict(row, mode="observation")])


def test_joined_cache_coverage():
    from evaluation.structured import observation

    common = dict(trace="test", workflow="recipe", schema_version=VERSION)
    terminal = dict(**common, outcome="SUCCESS", retries=0, fallback=0, duration_ms=10)
    attempt = dict(**common, outcome="valid", input_tokens=10, private="discard")
    row = observation(
        terminal,
        [dict(attempt, cached_tokens=4), dict(attempt, cached_tokens=0), attempt],
        "mock",
    )
    assert "private" not in str(row) and "trace" not in row
    result = summarize([row])
    assert result["cache_hit_rate"] == 0.5
    assert result["cached_input_share"] == 0.2
    assert summarize([])["cache_hit_rate"] is None
    with pytest.raises(ValueError):
        observation(terminal, [dict(attempt, trace="other")], "mock")


def test_conversational_refusal_never_retries():
    calls = []
    with pytest.raises(Failure) as error:
        execute([message("I cannot help with that.")], calls, [])
    assert error.value.outcome == "REFUSAL" and len(calls) == 1


def test_workflow_cannot_request_other_stage():
    context = Execution(
        "analysis", send=lambda *a: pytest.fail("unexpected provider request")
    )
    with pytest.raises(Failure):
        context.ask("recognition", FoodRecognitionResult, {}, "fixture")


def test_stage_schema_precedes_transport():
    from src.contracts import RecipeResult

    ctx = Execution("recipe", send=lambda *a: pytest.fail("unexpected dispatch"))
    with pytest.raises(Failure):
        ctx.ask("recognition", RecipeResult, {}, "fixture")
    assert ctx.remaining == 5


def test_native_fallback_preflight(monkeypatch):
    monkeypatch.setenv("AI_VISION_FALLBACK_MODEL", "llava")
    primary = "ollama:llama3.2-vision"
    monkeypatch.setenv("AI_NATIVE_SCHEMA_MODELS", primary)
    with pytest.raises(Failure) as caught:
        configured(True)
    assert caught.value.error.category == "configuration"
    monkeypatch.setenv("AI_NATIVE_SCHEMA_MODELS", primary + ",ollama:llava")
    assert configured(True).alternate == "llava"


def test_model_error_is_permanent():
    error = http(404)
    error.code = "model_not_found"
    failure = translate(error)
    assert failure.reason == "model_unavailable"
    assert failure.outcome == "PROVIDER_ERROR" and not failure.error.retryable


@pytest.mark.parametrize("argument", ["NaN", "Infinity", "1e999"])
def test_nonfinite_tool_arguments(argument):
    call = dict(
        id="1", function=dict(name="lookup", arguments='{"n":' + argument + "}")
    )
    with pytest.raises(Failure) as caught:
        normalize(message(tool_calls=[call]))
    assert caught.value.error.category == "protocol"


def test_tool_turn_has_no_dispatch_authority():
    calls = []
    call = dict(id="1", function=dict(name="lookup", arguments="{}"))
    with pytest.raises(Failure) as caught:
        execute([message(tool_calls=[call])], calls, [])
    assert caught.value.error.category == "protocol" and len(calls) == 1


def test_deadline_includes_validation():
    ticks = iter([0, 1, 2, 91])
    with pytest.raises(Failure) as caught:
        execute([ok()], [], [], lambda: next(ticks, 91))
    assert caught.value.outcome == "TIMEOUT"


def test_retry_after_http_date(monkeypatch):
    monkeypatch.setattr("src.providers.time.time", lambda: 0)
    waits = []
    execute([http(429, "Thu, 01 Jan 1970 00:00:05 GMT"), ok()], [], waits)
    assert waits == [5]


def test_overall_deadline_discards_late_reply():
    calls = []
    ticks = iter([0, 1, 91])
    with pytest.raises(Failure) as caught:
        execute([ok()], calls, [], lambda: next(ticks, 91))
    assert caught.value.outcome == "TIMEOUT" and len(calls) == 1


def test_blocking_transport_is_not_repeated():
    from threading import Event
    from src.execution import bounded

    gate = Event()
    try:
        with pytest.raises(Failure) as error:
            bounded(lambda: gate.wait(2), 0.01)
        assert error.value.outcome == "TIMEOUT" and not error.value.error.retryable
    finally:
        gate.set()


def test_optional_native_schema_and_sdk_controls(monkeypatch):
    from dataclasses import replace
    import sys

    monkeypatch.setenv("VISION_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic")
    monkeypatch.delenv("OPENROUTER_VISION_MODEL", raising=False)
    route = replace(configured(True), schema=FoodRecognitionResult)
    monkeypatch.setenv("AI_NATIVE_SCHEMA_MODELS", "openrouter:" + route.model)

    def complete(**kwargs):
        assert (
            kwargs["response_format"]["json_schema"]["schema"]["additionalProperties"]
            is False
        )
        assert (
            kwargs["no_log"] and not kwargs["fallbacks"] and not kwargs["num_retries"]
        )
        assert not kwargs["extra_body"]["provider"]["allow_fallbacks"]
        return ok()

    monkeypatch.setitem(sys.modules, "litellm", SimpleNamespace(completion=complete))
    assert transport(route, "", "", "fixture", 3) == ok()


@pytest.mark.parametrize("finish", ["error", "unknown", "cancelled"])
def test_failed_finish_never_uses_payload(finish):
    raw = ok()
    raw["choices"][0]["finish_reason"] = finish
    with pytest.raises(Failure, match="protocol"):
        normalize(raw)


def test_parsed_content_cannot_override_refusal_or_conflict():
    with pytest.raises(Failure, match="refusal"):
        normalize(message("I cannot help with that.", parsed={"ok": True}))
    with pytest.raises(Failure, match="protocol"):
        normalize(message('{"a":1}', parsed={"a": True}))
    assert normalize(message('{"a":1}', parsed={"a": 1})).kind == "structured"


def test_ollama_local_calls_only():
    fn = dict(function=dict(name="lookup", arguments={"index": 1}))
    raw = {"message": {"content": None, "tool_calls": [fn, fn]}}
    reply = normalize(raw, "ollama")
    assert reply.kind == "calls" and len({c.id for c in reply.value}) == 2
    with pytest.raises(Failure, match="protocol"):
        normalize(message(tool_calls=[fn]), "openrouter")


def test_litellm_single_http_attempt(tmp_path, monkeypatch):
    # Real SDK and serializer, synthetic HTTP responses. No external sockets.
    import httpx
    import tiktoken
    from unittest.mock import MagicMock
    from evaluation.baseline_source import offline_source

    with offline_source(tmp_path, current=True) as load:
        # No tokenizer assets are fetched. The SDK itself, including retry
        # and provider dispatch logic, runs unchanged.
        monkeypatch.setattr(tiktoken, "get_encoding", MagicMock())
        monkeypatch.setattr(tiktoken, "encoding_for_model", MagicMock())
        providers = load("src.providers")
        monkeypatch.setenv("LLM_PROVIDER", "openrouter")
        route = providers.configured(False)
        calls = []

        def respond(self, request, **kwargs):
            calls.append(request.url.host)
            if reason == "timeout":
                raise httpx.ReadTimeout("fixture", request=request)
            return httpx.Response(
                reason,
                request=request,
                json={
                    "error": {"message": "fixture", "code": reason, "type": "fixture"}
                },
            )

        monkeypatch.setattr(httpx.Client, "send", respond)
        for reason in (429, 503, "timeout"):
            calls.clear()
            with pytest.raises(Exception) as caught:
                providers.transport(route, "fixture", "{}", None, 2)
            assert calls == ["openrouter.ai"]
            assert (
                providers.translate(caught.value).error.category
                == {429: "rate", 503: "unavailable", "timeout": "timeout"}[reason]
            )


def test_choice_error_cannot_return_success():
    raw = ok()
    raw["choices"][0]["error"] = {"code": "fixture"}
    with pytest.raises(Failure, match="protocol"):
        normalize(raw)


def test_capacity_recovers_only_when_late_worker_finishes(monkeypatch):
    from threading import BoundedSemaphore, Event
    from src import execution

    slots = BoundedSemaphore(1)
    monkeypatch.setattr(execution, "SLOTS", slots)
    started, stop = Event(), Event()

    def blocked():
        started.set()
        stop.wait(5)

    try:
        with pytest.raises(Failure, match="timeout"):
            execution.bounded(blocked, 0.2)
        assert started.is_set()
        with pytest.raises(Failure, match="budget"):
            execution.bounded(lambda: None, 1)
    finally:
        stop.set()
    assert slots.acquire(timeout=2)
    slots.release()
    assert execution.bounded(lambda: 42, 1) == 42
