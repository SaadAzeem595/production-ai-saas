"""Single-attempt transports and provider-independent response normalization."""

import json
import os
import re
import time
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import urlsplit

import requests

from src.contracts import Closed, Name, ProviderError, decode


class Failure(Exception):
    def __init__(self, category, status=None, delay=None):
        self.reason = None
        self.error = ProviderError(
            category=category,
            status=status,
            retry_after=delay,
            retryable=category
            in {"timeout", "network", "rate", "unavailable", "empty", "malformed"},
        )
        super().__init__(category)

    @property
    def outcome(self):
        return {
            "timeout": "TIMEOUT",
            "rate": "RATE_LIMITED",
            "refusal": "REFUSAL",
            "empty": "INVALID_OUTPUT",
            "malformed": "INVALID_OUTPUT",
            "protocol": "INVALID_OUTPUT",
        }.get(self.error.category, "PROVIDER_ERROR")


def field(obj, key, default=None):
    return (
        obj.get(key, default) if isinstance(obj, dict) else getattr(obj, key, default)
    )


class ToolCall(Closed):
    id: Name
    name: Name
    arguments: dict


@dataclass(frozen=True)
class Reply:
    kind: Literal["text", "structured", "calls"]
    value: str | dict | list[ToolCall]


def normalize(response, provider=None):
    choices = field(response, "choices")
    choice = None
    if choices is not None:
        if not isinstance(choices, (list, tuple)) or not choices:
            raise Failure("empty")
        choice = choices[0]
        message = field(choice, "message")
        finish = field(choice, "finish_reason")
    else:
        message = field(response, "message")
        finish = field(response, "done_reason")
    if finish in ("content_filter", "safety", "blocked") or field(message, "refusal"):
        raise Failure("refusal")
    if finish in ("length", "max_tokens"):
        raise Failure("malformed")
    if (
        finish not in (None, "stop", "tool_calls", "function_call")
        or field(response, "error")
        or field(choice, "error")
        or field(message, "error")
        or field(response, "done") is False
    ):
        raise Failure("protocol")
    if message is None:
        raise Failure("empty")
    content = field(message, "content")
    calls = field(message, "tool_calls")
    if calls is not None and not isinstance(calls, (list, tuple)):
        raise Failure("protocol")
    if isinstance(content, list):
        if any(field(block, "type") == "refusal" for block in content):
            raise Failure("refusal")
        if not all(
            field(b, "type") in ("text", "output_text")
            and isinstance(field(b, "text"), str)
            for b in content
        ):
            raise Failure("protocol")
        content = "".join(field(b, "text") for b in content)
    if calls:
        if (
            len(calls) > 4
            or field(message, "parsed") is not None
            or (
                content is not None
                and (not isinstance(content, str) or content.strip())
            )
        ):
            raise Failure("protocol")
        try:
            parsed = []
            for index, call in enumerate(calls):
                call_id = field(call, "id")
                if call_id is None and provider == "ollama" and choices is None:
                    # Correlation only. No authority to dispatch a tool.
                    call_id = f"local-{index}"
                fn = field(call, "function")
                if field(call, "type", "function") != "function":
                    raise ValueError
                parsed.append(
                    ToolCall(
                        id=call_id,
                        name=field(fn, "name"),
                        arguments=decode(field(fn, "arguments")),
                    )
                )
            if len({c.id for c in parsed}) != len(parsed):
                raise ValueError
            return Reply("calls", parsed)
        except (ValueError, TypeError, RecursionError):
            raise Failure("protocol") from None
    if finish in ("tool_calls", "function_call") or field(message, "function_call"):
        raise Failure("protocol")
    if isinstance(content, str) and re.match(
        r"^(?:sorry[, ]*|i(?:'m| am) sorry[, ]*)?(?:i (?:cannot|can't|am unable to)|i must decline)\b",
        content.strip(),
        re.IGNORECASE,
    ):
        raise Failure("refusal")
    structured = field(message, "parsed")
    if structured is not None:
        parsed = (
            structured.model_dump(mode="json")
            if hasattr(structured, "model_dump")
            else structured
        )
        try:
            if not isinstance(parsed, dict) or (
                content is not None
                and content != ""
                and json.dumps(decode(content), sort_keys=True)
                != json.dumps(decode(parsed), sort_keys=True)
            ):
                raise Failure("protocol")
        except (ValueError, TypeError, RecursionError):
            raise Failure("protocol") from None
        content = parsed
    if isinstance(content, dict):
        return Reply("structured", content)
    if isinstance(content, str) and content.strip():
        return Reply("text", content.strip())
    if content is None or isinstance(content, str):
        raise Failure("empty")
    raise Failure("protocol")


def translate(error):
    response = field(error, "response")
    status = field(error, "status_code") or field(response, "status_code")
    status = status if type(status) is int else None
    headers = field(response, "headers") or field(error, "headers") or {}
    retry = headers.get("Retry-After", headers.get("retry-after"))
    delay = None
    if retry is not None:
        try:
            delay = (
                float(retry)
                if str(retry).isdigit()
                else max(0.0, parsedate_to_datetime(retry).timestamp() - time.time())
            )
            if delay > 86400:
                delay = 86401.0
        except (ValueError, TypeError, OverflowError):
            delay = None
    name = type(error).__name__
    code = field(error, "code")
    if code in ("insufficient_quota", "billing_hard_limit_reached"):
        kind = "quota"
    elif name == "ContentPolicyViolationError" or code == "content_filter":
        kind = "refusal"
    elif status == 401 or name == "AuthenticationError":
        kind = "authentication"
    elif status == 403:
        kind = "permission"
    elif code in ("model_not_found", "model_decommissioned", "model_not_available"):
        failure = Failure("invalid_request", status)
        failure.reason = "model_unavailable"
        return failure
    elif status == 429 or name == "RateLimitError":
        kind = "rate"
    elif (
        status == 408
        or isinstance(error, (TimeoutError, requests.Timeout))
        or name in ("Timeout", "APITimeoutError")
    ):
        kind = "timeout"
    elif status in (500, 502, 503, 504):
        kind = "unavailable"
    elif not status and (
        isinstance(error, (ConnectionError, requests.ConnectionError))
        or name == "APIConnectionError"
    ):
        kind = "network"
    else:
        kind = "invalid_request"
    return Failure(kind, status, delay)


# (text, vision). No key-presence routing or implicit paid candidates.
DEFAULTS = {
    "openrouter": ("google/gemma-4-26b-a4b-it:free", "qwen/qwen-2-vl-72b-instruct"),
    "ollama": ("llama3.2", "llama3.2-vision"),
    "github": ("gpt-4o-mini", "gpt-4o-mini"),
    "gemini": ("gemini-2.5-flash", "gemini-2.5-flash"),
    "groq": ("llama-3.3-70b-versatile", None),
    "watsonx": ("ibm/granite-4-h-small", "meta-llama/llama-3-2-90b-vision-instruct"),
}
MODELS = {
    "openrouter": ("OPENROUTER_MODEL", "OPENROUTER_VISION_MODEL"),
    "ollama": ("OLLAMA_MODEL", "OLLAMA_VISION_MODEL"),
    "gemini": ("GEMINI_MODEL", "GEMINI_MODEL"),
}
KEYS = {"watsonx": "IBM_WATSONX_APIKEY"}
ALTERNATES = {
    ("openrouter", False): {
        "google/gemma-4-31b-it:free",
        "google/gemma-4-26b-a4b-it:free",
    },
    ("openrouter", True): {"nvidia/nemotron-nano-12b-v2-vl:free"},
    ("ollama", True): {"llava", "llama3.2-vision"},
}


@dataclass(frozen=True)
class Route:
    provider: str
    model: str
    vision: bool
    alternate: str | None = None
    schema: type[Closed] | None = None


def native_schema(provider, model):
    return f"{provider}:{model}" in os.getenv("AI_NATIVE_SCHEMA_MODELS", "").split(",")


def configured(vision):
    provider = os.getenv("LLM_PROVIDER", "openrouter").lower()
    if vision:
        provider = os.getenv("VISION_PROVIDER", provider).lower()
    if provider not in DEFAULTS or DEFAULTS[provider][vision] is None:
        raise Failure("configuration")
    default = DEFAULTS[provider][vision]
    model = (
        os.getenv(MODELS[provider][vision], default) if provider in MODELS else default
    )
    if provider == "openrouter":
        model = model.removeprefix("openrouter/")
    if (
        not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,119}", model)
        or model in ("auto", "openrouter/auto")
        or ".." in model
        or "://" in model
    ):
        raise Failure("configuration")
    approved = os.getenv(
        "AI_APPROVED_VISION_MODELS" if vision else "AI_APPROVED_TEXT_MODELS", ""
    ).split(",")
    if (
        model != default
        and model not in ALTERNATES.get((provider, vision), set())
        and f"{provider}:{model}" not in approved
    ):
        raise Failure("configuration")
    if (
        provider != "ollama"
        and not os.getenv(KEYS.get(provider, provider.upper() + "_API_KEY"), "").strip()
    ):
        raise Failure("configuration")
    if provider == "ollama":
        parsed = urlsplit(os.getenv("OLLAMA_HOST", "http://localhost:11434"))
        if (
            os.getenv("VERCEL")
            or parsed.port == 0
            or parsed.scheme not in ("http", "https")
            or parsed.hostname not in ("localhost", "127.0.0.1", "::1")
            or parsed.username
            or parsed.query
            or parsed.fragment
            or parsed.path not in ("", "/")
        ):
            raise Failure("configuration")
    if provider == "github" and os.getenv(
        "GITHUB_BASE_URL", "https://models.inference.ai.azure.com"
    ).rstrip("/") not in (
        "https://models.inference.ai.azure.com",
        "https://models.github.ai/inference",
    ):
        raise Failure("configuration")
    if provider == "watsonx" and not re.fullmatch(
        r"https://[a-z0-9-]+\.ml\.cloud\.ibm\.com/?",
        os.getenv("IBM_WATSONX_URL", "https://us-south.ml.cloud.ibm.com"),
    ):
        raise Failure("configuration")
    alt = None
    if os.getenv("AI_RESEARCH_MODE", "false") == "false":
        alt = (
            os.getenv(
                "AI_VISION_FALLBACK_MODEL" if vision else "AI_TEXT_FALLBACK_MODEL"
            )
            or None
        )
        if alt and (
            alt == model
            or alt not in ALTERNATES.get((provider, vision), set())
            or (native_schema(provider, model) and not native_schema(provider, alt))
        ):
            raise Failure("configuration")
    return Route(provider, model, vision, alt)


def transport(route, system, data, image, timeout):
    provider = route.provider
    if route.vision != bool(image):
        raise Failure("configuration")
    native = native_schema(provider, route.model)
    schema = route.schema.model_json_schema() if native and route.schema else None
    user = {"role": "user", "content": data}
    messages = [{"role": "system", "content": system}, user]
    if provider == "ollama":
        if image:
            user["images"] = [image]
        response = requests.post(
            os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
            + "/api/chat",
            json={
                "model": route.model,
                "messages": messages,
                "stream": False,
                "format": schema or "json",
                "options": {"num_predict": 4096},
            },
            timeout=timeout,
            allow_redirects=False,
        )
        response.raise_for_status()
        return response.json()
    if image:
        user["content"] = [
            {"type": "text", "text": data},
            {
                "type": "image_url",
                "image_url": {"url": "data:image/jpeg;base64," + image},
            },
        ]
    import litellm

    options = {}
    if schema:
        options["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": route.schema.__name__,
                "schema": schema,
                "strict": True,
            },
        }
    if provider == "github":
        options["base_url"] = os.getenv(
            "GITHUB_BASE_URL", "https://models.inference.ai.azure.com"
        )
    if provider == "watsonx":
        options.update(
            api_base=os.getenv("IBM_WATSONX_URL", "https://us-south.ml.cloud.ibm.com"),
            project_id=os.getenv("IBM_WATSONX_PROJECT_ID", "skills-network"),
        )
    if provider == "openrouter":
        options["extra_body"] = {"provider": {"allow_fallbacks": False}}
    model = route.model if provider == "github" else provider + "/" + route.model
    return litellm.completion(
        model=model,
        messages=messages,
        timeout=timeout,
        num_retries=0,
        fallbacks=[],
        no_log=True,
        max_tokens=4096,
        api_key=os.environ[KEYS.get(provider, provider.upper() + "_API_KEY")],
        **options,
    )
