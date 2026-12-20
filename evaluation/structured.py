"""Aggregate redacted execution observations without mixing run modes."""

from math import ceil, isfinite
from statistics import mean, median
from src.contracts import VERSION


def observation(terminal, attempts, mode):
    """Join one ordered trace, keeping only fields used by the evaluator."""
    attempts = list(attempts)
    if not terminal.get("trace") or any(
        any(a.get(k) != terminal[k] for k in ("trace", "workflow", "schema_version"))
        for a in attempts
    ):
        raise ValueError("unrelated execution events")
    fields = (
        "workflow",
        "schema_version",
        "outcome",
        "retries",
        "fallback",
        "duration_ms",
    )
    metrics = (
        "outcome",
        "input_tokens",
        "output_tokens",
        "cached_tokens",
        "estimated_cost_usd",
    )
    return {
        **{k: terminal[k] for k in fields},
        "mode": mode,
        "attempts": [{k: a.get(k) for k in metrics} for a in attempts],
    }


def summarize(rows):
    rows = list(rows)

    def rate(n, d):
        return n / d if d else None

    def valid_number(x):
        return type(x) in (int, float) and isfinite(x) and x >= 0

    if len({(r["mode"], r["workflow"], r["schema_version"]) for r in rows}) > 1:
        raise ValueError("separate workflow, run mode and version")
    if any(
        r["schema_version"] != VERSION
        or r["mode"] not in ("mock", "replay", "observation")
        for r in rows
    ):
        raise ValueError("unknown run")
    n = len(rows)
    terminal = [r["outcome"] for r in rows]
    useful = {"SUCCESS", "PARTIAL_SUCCESS"}
    completed = sum(o in useful for o in terminal)
    elapsed = sorted(
        r["duration_ms"] for r in rows if valid_number(r.get("duration_ms"))
    )
    transient = [
        r
        for r in rows
        if r["attempts"]
        and r["attempts"][0]["outcome"] in ("rate", "network", "timeout", "unavailable")
    ]
    attempts = [a for r in rows for a in r["attempts"]]
    valid = sum(a["outcome"] == "valid" for a in attempts)
    invalid = sum(a["outcome"] in ("malformed", "protocol", "empty") for a in attempts)
    result = dict(
        count=n,
        usable=completed,
        completion_rate=rate(completed, n),
        no_food=terminal.count("NO_FOOD_DETECTED"),
        candidate_count=valid + invalid,
        validity_rate=rate(valid, valid + invalid),
        validation_failure_rate=rate(invalid, valid + invalid),
        recovery_rate=rate(
            sum(r["outcome"] in useful for r in transient), len(transient)
        ),
        retry_frequency=rate(sum(r["retries"] > 0 for r in rows), n),
        fallback_frequency=rate(sum(r["fallback"] > 0 for r in rows), n),
        latency_samples=len(elapsed),
        mean_ms=mean(elapsed) if elapsed else None,
        p50_ms=median(elapsed) if elapsed else None,
        p95_ms=elapsed[ceil(0.95 * len(elapsed)) - 1] if elapsed else None,
    )
    for key in ("input_tokens", "output_tokens", "cached_tokens", "estimated_cost_usd"):
        available = [a[key] for a in attempts if valid_number(a.get(key))]
        result[key] = sum(available) if available else None
        result[key + "_coverage"] = rate(len(available), len(attempts))
        if key == "estimated_cost_usd":
            total = (
                result[key] if available and len(available) == len(attempts) else None
            )
            result["cost_per_submission"] = (
                rate(total, n) if total is not None else None
            )
            result["cost_per_usable"] = (
                rate(total, completed) if total is not None else None
            )
    reported = [a for a in attempts if valid_number(a.get("cached_tokens"))]
    result["cache_hit_rate"] = rate(
        sum(a["cached_tokens"] > 0 for a in reported), len(reported)
    )
    paired = [
        a
        for a in reported
        if valid_number(a.get("input_tokens"))
        and a["cached_tokens"] <= a["input_tokens"]
    ]
    result["cached_input_share"] = rate(
        sum(a["cached_tokens"] for a in paired), sum(a["input_tokens"] for a in paired)
    )
    return result
