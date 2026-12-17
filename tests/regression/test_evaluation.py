import json
import subprocess
import sys

import pytest

from evaluation.baseline_source import ROOT
from evaluation.runners.replay import DATASET, load_dataset
from evaluation.runners.score_observations import score
from evaluation.scoring import nutrition_errors, rate, usage


def test_zero_denominator_and_nutrition_alignment():
    assert rate(0, 0) == {"numerator": 0, "denominator": 0, "value": None}
    reference = {"energy": {"value": 100, "unit": "kcal", "basis": "100 g"}}
    aligned = {"energy": {"value": 120, "unit": "kcal", "basis": "100 g"}}
    wrong_basis = {"energy": {"value": 100, "unit": "kcal", "basis": "one plate"}}
    result = nutrition_errors([
        {"nutrition_reference": reference, "nutrition": aligned},
        {"nutrition_reference": reference, "nutrition": wrong_basis},
        {"nutrition_reference": None, "nutrition": aligned},
    ])
    assert result["reference_coverage"] == rate(2, 3)
    assert result["by_nutrient_and_unit"][0] == {
        "nutrient": "energy", "unit": "kcal", "absolute_errors": [20],
        "mae": 20, "aligned_coverage": rate(1, 2),
    }


def test_usage_partial_coverage():
    result = usage([
        {"id": "a", "valid": True, "attempts": [
            {"input_tokens": 12, "estimated_usd": 0.04, "pricing_date": "2000-01-01"},
            {},
        ]},
        {"id": "b", "valid": False, "attempts": [{}]},
    ])
    assert result["input_tokens"]["observed_total"] == 12
    assert result["input_tokens"]["attempt_coverage"] == rate(1, 3)
    assert result["input_tokens"]["run_coverage"] == rate(1, 2)
    assert result["estimated_usd"]["pricing_dates"] == ["2000-01-01"]
    assert result["billed_usd"]["observed_total"] is None


def test_duplicate_case_ids_fail(tmp_path):
    dataset, _ = load_dataset(DATASET)
    dataset["cases"].append(dataset["cases"][0])
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps(dataset), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate case ID"):
        load_dataset(path)


def test_replay_cli(tmp_path):
    path = tmp_path / "summary.json"
    result = subprocess.run(
        [sys.executable, "-m", "evaluation.runners.replay", "--output", str(path)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(path.read_text(encoding="utf-8"))
    assert report["metadata"]["mode"] == "mocked_replay"
    assert len(report["cases"]) == 13
    summary = report["summary"]
    assert summary["expected_completion"] == rate(12, 12)
    assert summary["rubric_valid"] == rate(6, 6)
    assert summary["recognition"]["exact_match"] == rate(4, 4)
    assert summary["dietary"]["allergy"]["violations"] == rate(1, 1)
    assert summary["terminal_provider_failure"] == rate(2, 12)
    assert summary["nutrition"]["by_nutrient_and_unit"] == []
    assert summary["usage"]["input_tokens"]["observed_total"] is None
    with pytest.raises(ValueError, match="model_observations"):
        score(report)
