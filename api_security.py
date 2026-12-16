"""Strict request parsing and per-process limits for the application API."""

import asyncio
import json
import time
from threading import Lock

from fastapi import HTTPException


class RequestLimits:
    """Bound retained counters and refuse new counters when capacity is reached."""

    def __init__(self):
        self._window = -1
        self._counts = {}
        self._lock = Lock()

    def check(self, operation, subject, maximum):
        with self._lock:
            window = int(time.monotonic() // 60)
            if window != self._window:
                self._counts.clear()
                self._window = window
            key = (operation, subject)
            used = self._counts.get(key, 0)
            if used >= maximum or (not used and len(self._counts) >= 8192):
                raise HTTPException(429, "Too many requests. Try again shortly.", headers={"Retry-After": "60"})
            self._counts[key] = used + 1


async def limited_body(request, maximum):
    body = bytearray()
    try:
        async with asyncio.timeout(15):
            async for chunk in request.stream():
                if len(body) + len(chunk) > maximum:
                    raise HTTPException(413, "The request is too large.")
                body.extend(chunk)
    except TimeoutError:
        raise HTTPException(408, "The request took too long.") from None
    return bytes(body)


async def json_body(request, fields, *, maximum=1024):
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send a JSON request.")
    body = await limited_body(request, maximum)
    try:
        values = json.loads(body.decode("utf-8"), object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid request.") from None
    if not isinstance(values, dict) or values.keys() != fields:
        raise HTTPException(400, "Invalid request fields.")
    return values


def unique_fields(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("Duplicate JSON fields")
    return values


def no_query(request):
    if request.query_params:
        raise HTTPException(400, "Unexpected query parameters.")
