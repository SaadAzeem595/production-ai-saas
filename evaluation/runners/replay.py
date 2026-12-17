"""Replay the frozen V1 workflows against scripted, offline transport replies."""

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import logging
import math
from pathlib import Path
import platform
import re
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from evaluation.baseline_source import ROOT, SOURCE_COMMIT, git, offline_source
from evaluation.fixtures import SCENES, render_scene
from evaluation.scoring import summarize

DATASET = ROOT / "evaluation" / "datasets" / "v1-replay.json"
PROMPT_PATHS = ("src/tools.py", "src/crew.py", "config/agents.yaml", "config/tasks.yaml")
HARNESS_PATHS = (
    "evaluation/baseline_source.py", "evaluation/fixtures.py",
    "evaluation/scoring.py", "evaluation/runners/replay.py",
)
FAILURES = {"provider_error": RuntimeError, "timeout": TimeoutError}


def load_dataset(path):
    raw = path.read_bytes()
    dataset = json.loads(raw)
    seen = set()
    for case in dataset["cases"]:
        case_id = case["id"]
        if not re.fullmatch(r"V1-\d{3}", case_id) or case_id in seen:
            raise ValueError(f"Invalid or duplicate case ID {case_id}")
        seen.add(case_id)
        for field in ("category", "expected", "criteria", "provenance", "limitations"):
            if not isinstance(case[field], str) or not case[field].strip():
                raise ValueError(f"{case_id} requires {field}")
        if case["reference"] is not None and not isinstance(case["reference"], dict):
            raise ValueError(f"{case_id} has an invalid reference")
        if case["workflow"] == "unsupported":
            if case["script"] or not case["input"].get("description"):
                raise ValueError(f"{case_id} requires an unsupported description without provider calls")
        elif case["workflow"] not in {"analysis", "recipe"} or case["input"].get("scene") not in SCENES or not case["script"]:
            raise ValueError(f"{case_id} requires a supported workflow, scene and script")
        for step in case["script"]:
            count = step.get("repeat", 1)
            content_step = isinstance(step.get("content"), str) and "failure" not in step
            failure_step = step.get("failure") in FAILURES and "content" not in step
            if type(count) is not int or not 1 <= count <= 20 or not (content_step or failure_step):
                raise ValueError(f"{case_id} has an invalid script step")
    if not seen or not dataset["version"] or not dataset["split"]:
        raise ValueError("Dataset requires at least one case, a version and split")
    return dataset, hashlib.sha256(raw).hexdigest()


class ScriptedCompletion:
    def __init__(self, script):
        self.steps = [step for step in script for _ in range(step.get("repeat", 1))]
        self.attempts = []
        self.last_content = ""

    def __call__(self, *, model, timeout, messages, **settings):
        index = len(self.attempts)
        if index >= len(self.steps):
            raise AssertionError("V1 requested more completions than the fixture provides")
        step = self.steps[index]
        is_vision = isinstance(messages[0]["content"], list)
        self.last_content = step.get("content", "")
        outcome = step.get("failure") or ("reply" if self.last_content.strip() else "empty_output")
        self.attempts.append({
            "provider": "openrouter", "model": model, "stage": "vision" if is_vision else "text",
            "outcome": outcome, "timeout_seconds": timeout, "max_tokens": settings.get("max_tokens"),
        })
        if outcome in FAILURES:
            raise FAILURES[outcome](f"synthetic {outcome}")
        return {"choices": [{"message": {"content": self.last_content}}]}


def text_present(value):
    return isinstance(value, str) and bool(value.strip())


def normalized(items):
    return sorted({item.strip().casefold() for item in items if text_present(item)})


def assess(case, data, labels):
    if case["workflow"] == "analysis":
        if not data:
            return "invalid_output", labels, None, None
        dish = data.get("dish")
        labels = normalized([dish]) or None
        if labels and labels[0] in {"no food detected", "no food", "none", "empty refrigerator", "empty fridge", "not food"}:
            return "no_food", [], None, None
        energy = data.get("estimated_calories")
        portion = data.get("portion_size")
        nutrients = data.get("nutrients")
        valid = bool(
            labels and text_present(portion) and type(energy) in (int, float)
            and math.isfinite(energy) and energy >= 0 and isinstance(nutrients, dict)
            and all(text_present(nutrients.get(name)) for name in ("protein", "carbohydrates", "fats"))
        )
        nutrition = {"energy": {"value": energy, "unit": "kcal", "basis": portion}} if valid else None
        return ("success" if valid else "invalid_output"), labels, None, nutrition

    recipes = data.get("recipes", [])
    if not recipes:
        message = data.get("message", "")
        status = "invalid_output"
        if "match your dietary restriction" in message:
            status = "no_dietary_match"
        elif labels == [] and "No food ingredients" in message:
            status = "no_food"
        return status, labels, None, None
    valid = all(
        isinstance(recipe, dict) and text_present(recipe.get("title"))
        and text_present(recipe.get("instructions")) and isinstance(recipe.get("ingredients"), list)
        and recipe["ingredients"] and all(text_present(item) for item in recipe["ingredients"])
        for recipe in recipes
    )
    constraint = case["input"].get("constraint")
    violation = None
    if constraint and valid:
        ingredients = normalized(item for recipe in recipes for item in recipe["ingredients"])
        violation = any(
            re.search(rf"(?<!\w){re.escape(term.casefold())}(?!\w)", ingredient)
            for term in constraint["excluded"] for ingredient in ingredients
        )
    return ("success" if valid else "invalid_output"), labels, violation, None


def run_case(case, import_v1, directory):
    reference = case["reference"] or {}
    row = {
        "id": case["id"], "category": case["category"], "workflow": case["workflow"],
        "expected": case["expected"], "reference_labels": reference.get("labels"),
        "nutrition_reference": reference.get("nutrition"),
        "constraint_kind": case["input"].get("constraint", {}).get("kind"),
        "status": "unsupported", "parseable": False, "valid": False,
        "latency_ms": None, "labels": None, "nutrition": None, "violation": None, "attempts": [],
    }
    if case["workflow"] == "unsupported":
        return row

    image = render_scene(case["input"]["scene"])
    path = directory / "replay-image.png"
    image.save(path)
    row["fixture_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    tools = import_v1("src.tools")
    crew = import_v1("src.crew")
    transport = ScriptedCompletion(case["script"])
    labels = None
    original_filter = tools.FilterIngredientsTool.filter_ingredients

    def record_ingredients(*args, **kwargs):
        nonlocal labels
        ingredients = original_filter(*args, **kwargs)
        labels = normalized(ingredients.split(","))
        return ingredients

    if case["workflow"] == "analysis":
        workflow = crew.NourishBotAnalysisCrew(str(path))
    else:
        workflow = crew.NourishBotRecipeCrew(str(path), case["input"].get("dietary"))
    with (
        patch.object(tools.litellm, "completion", side_effect=transport),
        patch.object(tools.FilterIngredientsTool, "filter_ingredients", side_effect=record_ingredients),
    ):
        start = perf_counter()
        try:
            try:
                output = workflow.crew().kickoff()
            finally:
                row["latency_ms"] = round(1000 * (perf_counter() - start), 3)
        except RuntimeError:
            outcome = transport.attempts[-1]["outcome"] if transport.attempts else None
            if outcome not in {"provider_error", "timeout", "empty_output"}:
                raise
            row["status"] = outcome
        else:
            if case["workflow"] == "recipe" and tools.is_empty_or_refusal_response(transport.last_content):
                if transport.attempts[-1]["stage"] == "vision":
                    labels = []
            row["status"], row["labels"], row["violation"], row["nutrition"] = assess(
                case, output.json_dict, labels
            )
            parsed = workflow._parse_json(transport.last_content)
            row["parseable"] = bool(transport.last_content.strip()) and parsed != {"raw": transport.last_content}
            row["valid"] = row["status"] == "success"
    row["attempts"] = transport.attempts
    if len(transport.attempts) != len(transport.steps):
        raise AssertionError(f"{case['id']} did not consume the full transport script")
    return row


def metadata(dataset, digest):
    return {
        "mode": "mocked_replay",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "source_commit": SOURCE_COMMIT,
        "harness_head": git("rev-parse", "HEAD").decode().strip(),
        "harness_dirty": bool(git("status", "--porcelain")),
        "harness_sha256": {
            path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            for path in HARNESS_PATHS
        },
        "dataset_version": dataset["version"], "dataset_split": dataset["split"], "dataset_sha256": digest,
        "prompt_blobs": {path: git("rev-parse", f"{SOURCE_COMMIT}:{path}").decode().strip() for path in PROMPT_PATHS},
        "python": platform.python_version(), "platform": platform.platform(),
        "dependencies": dict(sorted((dist.metadata["Name"], dist.version) for dist in importlib.metadata.distributions())),
        "inference": {"provider": "openrouter", "temperature": None, "seed": None,
                      "observed_models": None, "attempt_models_are_simulated": True},
    }


def replay(path=DATASET):
    dataset, digest = load_dataset(path)
    manifest = metadata(dataset, digest)
    with TemporaryDirectory(prefix="nutrition-v1-") as name:
        directory = Path(name)
        with offline_source(directory) as import_v1:
            manifest["crewai_import_available"] = import_v1("src.crew").HAS_CREWAI
            rows = [run_case(case, import_v1, directory) for case in dataset["cases"]]
    return {"metadata": manifest, "summary": summarize(rows), "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DATASET)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    previous_level = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        result = replay(args.dataset)
    finally:
        logging.disable(previous_level)
    payload = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_text(payload, encoding="utf-8")
    else:
        print(payload, end="")
    return int(any(row["expected"] != row["status"] for row in result["cases"]))


if __name__ == "__main__":
    raise SystemExit(main())
