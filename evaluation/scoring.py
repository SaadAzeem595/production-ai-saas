"""Score sanitized observations without calling a model."""

from collections import Counter, defaultdict
from math import ceil
from statistics import median


def rate(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None}


def recognition(rows):
    labeled = [row for row in rows if row["reference_labels"] is not None]
    matches = predictions = references = exact = 0
    for row in labeled:
        expected = set(row["reference_labels"])
        observed = set(row["labels"] or [])
        matches += len(expected & observed)
        predictions += len(observed)
        references += len(expected)
        exact += row["labels"] is not None and expected == observed
    return {
        "precision": rate(matches, predictions),
        "recall": rate(matches, references),
        "exact_match": rate(exact, len(labeled)),
        "label_coverage": rate(len(labeled), len(rows)),
        "prediction_coverage": rate(sum(row["labels"] is not None for row in labeled), len(labeled)),
    }


def nutrition_errors(rows):
    reference_counts = Counter()
    errors = defaultdict(list)
    for row in rows:
        for nutrient, ref in (row.get("nutrition_reference") or {}).items():
            key = (nutrient, ref["unit"])
            reference_counts[key] += 1
            value = (row.get("nutrition") or {}).get(nutrient)
            if value and value["unit"] == ref["unit"] and value["basis"] == ref["basis"]:
                errors[key].append(abs(value["value"] - ref["value"]))
    return {
        "reference_coverage": rate(sum(bool(row.get("nutrition_reference")) for row in rows), len(rows)),
        "by_nutrient_and_unit": [
            {
                "nutrient": nutrient,
                "unit": unit,
                "absolute_errors": errors[nutrient, unit],
                "mae": sum(errors[nutrient, unit]) / len(errors[nutrient, unit]) if errors[nutrient, unit] else None,
                "aligned_coverage": rate(len(errors[nutrient, unit]), count),
            }
            for (nutrient, unit), count in sorted(reference_counts.items())
        ],
    }


def latency(rows):
    by_workflow = defaultdict(list)
    for row in rows:
        if row["latency_ms"] is not None:
            by_workflow[row["workflow"]].append(row["latency_ms"])
    return {
        workflow: {"count": len(samples), "p50_ms": median(samples),
                   "p95_ms": sorted(samples)[ceil(0.95 * len(samples)) - 1]}
        for workflow, samples in sorted(by_workflow.items())
    }


def dietary(rows):
    results = {}
    for kind in ("preference", "allergy"):
        cases = [row for row in rows if row["constraint_kind"] == kind]
        usable = [row for row in cases if row["valid"]]
        assessable = [row for row in usable if row["violation"] is not None]
        results[kind] = {
            "violations": rate(sum(row["violation"] for row in assessable), len(assessable)),
            "assessable_coverage": rate(len(assessable), len(usable)),
            "usable_coverage": rate(len(usable), len(cases)),
            "indeterminate_usable": len(usable) - len(assessable),
        }
    return results


def usage(rows):
    attempts = [(row, attempt) for row in rows for attempt in row["attempts"]]
    fields = ("input_tokens", "output_tokens", "billed_usd", "estimated_usd")
    result = {}
    for field in fields:
        selected = [(row, attempt[field]) for row, attempt in attempts if attempt.get(field) is not None]
        usable = sum(row["valid"] for row in rows)
        run_count = sum(bool(row["attempts"]) for row in rows)
        total = sum(value for _, value in selected) if selected else None
        populated_runs = len({row["id"] for row, _ in selected})
        result[field] = {
            "observed_total": total,
            "attempt_coverage": rate(len(selected), len(attempts)),
            "run_coverage": rate(populated_runs, run_count),
            "observed_per_attempted_run": total / run_count if total is not None and run_count else None,
            "observed_per_usable_result": total / usable if total is not None and usable else None,
        }
        if field == "estimated_usd":
            result[field]["pricing_dates"] = sorted({
                attempt["pricing_date"] for _, attempt in attempts
                if attempt.get(field) is not None
            })
    return result


def summarize(rows):
    supported = [row for row in rows if row["workflow"] != "unsupported"]
    expected_success = [row for row in supported if row["expected"] == "success"]
    model_runs = [row for row in supported if row["attempts"]]
    attempts = [attempt for row in model_runs for attempt in row["attempts"]]
    failure_kinds = {"provider_error", "timeout"}
    return {
        "statuses": dict(sorted(Counter(row["status"] for row in rows).items())),
        "expected_completion": rate(sum(row["status"] == row["expected"] for row in supported), len(supported)),
        "usable_completion": rate(sum(row["valid"] for row in expected_success), len(expected_success)),
        "parseable": rate(sum(row["parseable"] for row in expected_success), len(expected_success)),
        "rubric_valid": rate(sum(row["valid"] for row in expected_success), len(expected_success)),
        "recognition": recognition(supported),
        "nutrition": nutrition_errors([row for row in supported if row["workflow"] == "analysis"]),
        "dietary": dietary(supported),
        "latency": latency(supported),
        "terminal_provider_failure": rate(sum(row["status"] in failure_kinds for row in model_runs), len(model_runs)),
        "provider_attempt_failure": rate(sum(attempt["outcome"] in failure_kinds for attempt in attempts), len(attempts)),
        "provider_attempt_outcomes": dict(sorted(Counter(attempt["outcome"] for attempt in attempts).items())),
        "usage": usage(supported),
    }
