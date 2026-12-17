"""Regenerate the versioned JSON Schema bundle, without importing the app."""

import json
from pathlib import Path
from src import contracts as c

TARGET = (
    Path(__file__).resolve().parents[2]
    / "docs/architecture/schemas/ai/2.0/contracts.json"
)


def bundle():
    models = (
        c.AIResponseEnvelope,
        c.FoodRecognitionResult,
        c.IngredientExtractionResult,
        c.AnalysisCandidate,
        c.NutritionAnalysisResult,
        c.RecipeResult,
        c.DietaryConstraintResult,
        c.AgentExecutionMetadata,
        c.ProviderError,
    )
    return (
        json.dumps(
            {m.__name__: m.model_json_schema() for m in models},
            ensure_ascii=True,
            sort_keys=True,
            indent=2,
        )
        + "\n"
    )


if __name__ == "__main__":
    TARGET.parent.mkdir(exist_ok=True, parents=True)
    TARGET.write_text(bundle(), encoding="utf-8", newline="\n")
