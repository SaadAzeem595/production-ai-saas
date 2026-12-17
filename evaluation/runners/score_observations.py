"""Score sanitized observations collected separately in an authorized model run."""

import argparse
import json
from pathlib import Path

from evaluation.scoring import summarize

REQUIRED_METADATA = {
    "source_commit", "harness_head", "provider", "model", "prompt_blobs",
    "inference", "dataset_version", "dataset_sha256", "timestamp_utc",
    "python", "platform", "dependencies",
}
ROW_FIELDS = {
    "id", "workflow", "expected", "status", "valid", "parseable", "labels",
    "reference_labels", "nutrition_reference", "nutrition", "latency_ms",
    "constraint_kind", "violation", "attempts",
}


def score(report):
    metadata = report["metadata"]
    if metadata.get("mode") != "model_observations" or REQUIRED_METADATA - metadata.keys():
        raise ValueError("Expected model_observations metadata and full experiment provenance")
    rows = report["cases"]
    ids = set()
    for row in rows:
        if ROW_FIELDS - row.keys() or row["id"] in ids:
            raise ValueError("Observation rows need the scoring fields and unique run IDs")
        ids.add(row["id"])
        for attempt in row["attempts"]:
            if not {"provider", "model", "outcome"} <= attempt.keys():
                raise ValueError("Each observed attempt needs a provider, model and outcome")
    if not ids:
        raise ValueError("Expected at least one observation")
    return {"mode": "model_observations", "summary": summarize(rows)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(json.dumps(score(json.loads(args.report.read_text(encoding="utf-8"))), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
