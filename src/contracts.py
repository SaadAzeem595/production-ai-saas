"""Closed AI wire contracts. All untrusted candidates pass through decode()."""

import json
import re
import unicodedata
from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, AfterValidator, model_validator

VERSION = "ai.v2.0"
MEDIA = "application/vnd.nutrition-coach.ai.v2+json"
Workflow = Literal["analysis", "recipe"]
Stage = Literal["recognition", "cleanup", "diet", "recipe", "analysis"]
Outcome = Literal[
    "SUCCESS",
    "PARTIAL_SUCCESS",
    "NO_FOOD_DETECTED",
    "LOW_CONFIDENCE",
    "CLARIFICATION_REQUIRED",
    "REFUSAL",
    "INVALID_INPUT",
    "INVALID_OUTPUT",
    "PROVIDER_ERROR",
    "RATE_LIMITED",
    "TIMEOUT",
    "INTERNAL_ERROR",
]


def clean(value: str) -> str:
    value = value.strip()
    if not value or any(unicodedata.category(c) in {"Cc", "Cs", "Cf"} for c in value):
        raise ValueError("invalid text")
    return value


def safe_text(value):
    value = clean(value)
    if re.search(
        r"\b(?:guaranteed safe|allergen[- ]free|clinically proven|cures?|prevents? disease|"
        r"safe for (?:all|anyone|people with)|(?:treats?|reverses?|prevents?) "
        r"(?:diabetes|cancer|hypertension|allergies)|replaces? (?:insulin|medication))\b",
        value,
        re.IGNORECASE,
    ):
        raise ValueError("unsupported claim")
    return value


Name = Annotated[str, Field(max_length=120), AfterValidator(safe_text)]
Description = Annotated[str, Field(max_length=1000), AfterValidator(safe_text)]
Warnings = Annotated[list[Name], Field(max_length=8)]
Number = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]
T = TypeVar("T")
Items = Annotated[list[T], Field(max_length=40)]


class Closed(BaseModel):
    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        allow_inf_nan=False,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )


class Versioned(Closed):
    schema_version: Literal["ai.v2.0"]


class ServingSize(Closed):
    quantity: Annotated[Number, Field(gt=0)]
    unit: Literal["g", "kg", "mL", "L", "piece", "serving", "cup", "tbsp", "tsp"]
    source: Literal["estimated", "suggested"]


class Ingredient(Closed):
    name: Name
    amount: ServingSize | None


class FoodItem(Closed):
    label: Name
    candidates: Annotated[list[Name], Field(max_length=5)]
    portion: ServingSize | None
    ingredients: Items[Ingredient]
    # The existing vision adapters have no calibrated recognition score.
    confidence: None
    ambiguous: bool


class FoodRecognitionResult(Versioned):
    decision: Literal["detected", "ambiguous", "no_food", "clarify"]
    items: Items[FoodItem]

    @model_validator(mode="after")
    def coherent(self):
        if self.decision in ("detected", "ambiguous") and not self.items:
            raise ValueError("missing food")
        if self.decision == "no_food" and self.items:
            raise ValueError("inconsistent food")
        for item in self.items:
            if self.decision == "detected" and (item.ambiguous or item.candidates):
                raise ValueError("uncertain identification")
            for amount in [item.portion, *(i.amount for i in item.ingredients)]:
                if amount and amount.source != "estimated":
                    raise ValueError("image portion provenance")
        return self


class IngredientExtractionResult(Versioned):
    # IDs are positions assigned by deterministic cleanup.
    ingredients: Annotated[list[Name], Field(min_length=1, max_length=40)]


Index = Annotated[int, Field(ge=0, lt=40)]


class DietaryConstraintResult(Versioned):
    allowed: Items[Index]
    excluded: Items[Index]
    unresolved: Items[Index]
    warnings: Warnings

    def check_partition(self, count):
        if sorted(self.allowed + self.excluded + self.unresolved) != list(range(count)):
            raise ValueError("invalid ingredient partition")


class Micronutrient(Closed):
    name: Name
    amount: Number
    unit: Literal["g", "mg", "µg", "percent_dv"]


CORE = ("energy_kcal", "protein_g", "carbohydrate_g", "fat_g")


class NutrientValues(Closed):
    energy_kcal: Number | None
    protein_g: Number | None
    carbohydrate_g: Number | None
    fat_g: Number | None
    micronutrients: Items[Micronutrient]

    @model_validator(mode="after")
    def unique_names(self):
        names = set()
        for nutrient in self.micronutrients:
            name = unicodedata.normalize("NFKC", nutrient.name).casefold()
            name = re.sub(r"[^\w]|_", "", name)
            if re.fullmatch(
                r"(?:total)?(?:energy|calories?|kcals?|protein|carbs?|carbohydrates?|fat)"
                r"(?:g|grams?|kcal|kj)?",
                name,
            ):
                raise ValueError("core nutrient in micronutrients")
            names.add(name)
        if len(names) != len(self.micronutrients):
            raise ValueError("duplicate nutrient")
        return self


class NutritionAnalysisResult(Versioned):
    description: Name
    portion: ServingSize | None
    basis: Literal["pictured_portion", "serving", "100g"]
    nutrients: NutrientValues
    provenance: Literal["model_estimate"]
    missing: Items[Name]
    warnings: Warnings

    @model_validator(mode="after")
    def consistent(self):
        absent = [k for k in CORE if getattr(self.nutrients, k) is None]
        if len(absent) == len(CORE):
            raise ValueError("no usable nutrients")
        if self.portion is None:
            absent.append("portion")
        elif self.portion.source != "estimated":
            raise ValueError("unsupported measurement")
        if sorted(self.missing) != sorted(absent):
            raise ValueError("incorrect missing fields")
        # Gross data-quality bounds, not recommended dietary targets.
        grams = None
        if self.basis == "100g":
            grams = 100
        elif self.portion and self.portion.unit in ("g", "kg"):
            grams = self.portion.quantity * (1000 if self.portion.unit == "kg" else 1)
        energy_limit = 20000
        macro_limit = 5000
        if grams is not None:
            energy_limit = min(energy_limit, 10 * grams)
            macro_limit = min(macro_limit, grams * 1.01)
        if (self.nutrients.energy_kcal or 0) > energy_limit:
            raise ValueError("inconsistent energy")
        if sum(getattr(self.nutrients, k) or 0 for k in CORE[1:]) > macro_limit:
            raise ValueError("inconsistent mass")
        for item in self.nutrients.micronutrients:
            scale = {"g": 1, "mg": 0.001, "\u00b5g": 0.000001}.get(item.unit)
            if scale and item.amount * scale > macro_limit:
                raise ValueError("inconsistent micronutrient mass")
        return self


class AnalysisCandidate(Versioned):
    recognition: FoodRecognitionResult
    nutrition: NutritionAnalysisResult | None

    @model_validator(mode="after")
    def consistent(self):
        if (self.recognition.decision == "detected") != (self.nutrition is not None):
            raise ValueError("unsupported nutrition")
        return self


class RecipeIngredient(Ingredient):
    source_id: Index


class Recipe(Closed):
    name: Name
    description: Description | None
    ingredients: Annotated[list[RecipeIngredient], Field(min_length=1, max_length=40)]
    steps: Annotated[list[Description], Field(min_length=1, max_length=30)]
    servings: Annotated[int, Field(gt=0, le=1000)] | None
    prep_minutes: Annotated[int, Field(ge=0, le=10080)] | None
    cook_minutes: Annotated[int, Field(ge=0, le=10080)] | None
    nutrition: NutritionAnalysisResult | None
    warnings: Warnings
    missing: Items[Name]

    @model_validator(mode="after")
    def consistent(self):
        absent = [
            k
            for k in (
                "description",
                "servings",
                "prep_minutes",
                "cook_minutes",
                "nutrition",
            )
            if getattr(self, k) is None
        ]
        if any(i.amount is None for i in self.ingredients):
            absent.append("ingredient_amounts")
        if sorted(absent) != sorted(self.missing):
            raise ValueError("incorrect recipe missing fields")
        if self.nutrition and self.nutrition.basis != "serving":
            raise ValueError("recipe nutrition must be per serving")
        return self


class RecipeResult(Versioned):
    recipes: Annotated[list[Recipe], Field(min_length=1, max_length=5)]


class StageResult(Closed, Generic[T]):
    stage: Stage
    value: T


class ProviderError(Closed):
    category: Literal[
        "configuration",
        "authentication",
        "permission",
        "invalid_request",
        "unavailable",
        "network",
        "timeout",
        "rate",
        "quota",
        "refusal",
        "empty",
        "malformed",
        "protocol",
        "budget",
    ]
    status: int | None
    retryable: bool
    retry_after: float | None


class AgentExecutionMetadata(Closed):
    trace: UUID
    workflow: Workflow
    stage: Stage
    provider: Name
    model: Name
    prompt_version: Name
    schema_version: Literal["ai.v2.0"]
    attempt: int
    fallback: bool
    duration_ms: int
    outcome: Name


class AIResponseEnvelope(Versioned):
    operation_id: UUID
    trace: UUID
    workflow: Workflow
    outcome: Outcome
    data: NutritionAnalysisResult | RecipeResult | None
    candidates: Annotated[list[Name], Field(max_length=5)]
    warnings: Warnings
    clarification: Name | None

    @model_validator(mode="after")
    def coherent(self):
        if self.outcome in ("SUCCESS", "PARTIAL_SUCCESS"):
            expected = (
                RecipeResult if self.workflow == "recipe" else NutritionAnalysisResult
            )
            if not isinstance(self.data, expected):
                raise ValueError("workflow mismatch")
            partial = (
                bool(self.data.missing)
                if self.workflow == "analysis"
                else any(
                    r.missing or (r.nutrition and r.nutrition.missing)
                    for r in self.data.recipes
                )
            )
            if partial != (self.outcome == "PARTIAL_SUCCESS"):
                raise ValueError("wrong completeness")
        elif self.data is not None:
            raise ValueError("unexpected payload")
        if self.candidates and self.outcome != "LOW_CONFIDENCE":
            raise ValueError("unexpected candidates")
        if (self.outcome == "CLARIFICATION_REQUIRED") != (
            self.clarification is not None
        ):
            raise ValueError("invalid clarification")
        return self


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate keys")
    return result


def decode(value):
    """Never search for fragments, promote prose, or silently drop extra fields."""
    raw = value if isinstance(value, str) else json.dumps(value, allow_nan=False)
    if len(raw) > 65536 or len(raw.encode()) > 65536:
        raise ValueError("response too large")
    depth = 0
    quoted = escaped = False
    for c in raw:
        if escaped:
            escaped = False
        elif quoted and c == "\\":
            escaped = True
        elif c == '"':
            quoted = not quoted
        elif not quoted:
            depth += int(c in "[{") - int(c in "]}")
            if depth > 12:
                raise ValueError("response too deep")
    result = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(result, dict):
        raise ValueError("expected object")
    # Tool arguments can contain arbitrary nested values, including overflow
    # from valid JSON exponents that the Python decoder converts to infinity.
    json.dumps(result, allow_nan=False)
    return result
