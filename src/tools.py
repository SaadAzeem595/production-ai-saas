"""Typed tools for the existing direct runner. Only server-owned files are encoded."""

import re
import unicodedata
from base64 import b64encode
from io import BytesIO
from pathlib import Path
from PIL import Image
from pydantic import Field
from src.contracts import (
    VERSION,
    Closed,
    AnalysisCandidate,
    FoodRecognitionResult,
    IngredientExtractionResult,
    DietaryConstraintResult,
    RecipeResult,
    clean,
)
from src.providers import Failure


class ImageInput(Closed):
    image_input: Path


class DietInput(Closed):
    ingredients: IngredientExtractionResult
    dietary_restrictions: str = Field(min_length=1, max_length=500)


def validate_and_preprocess_image(image_input: Path):
    with Image.open(image_input) as image:
        if image.format != "JPEG" or image.width * image.height > 12_000_000:
            raise Failure("protocol")
        image.thumbnail((1024, 1024))
        buf = BytesIO()
        image.convert("RGB").save(buf, "JPEG", quality=85)
    return b64encode(buf.getvalue()).decode("ascii")


def call_llm_vision(execution, stage, schema, image):
    arg = ImageInput.model_validate({"image_input": image})
    value = execution.ask(
        stage, schema, {}, validate_and_preprocess_image(arg.image_input)
    )
    return schema.model_validate(value)


def call_llm_text(execution, stage, schema, payload):
    return schema.model_validate(execution.ask(stage, schema, payload))


class ExtractIngredientsTool:
    @staticmethod
    def extract_ingredient(execution, image_input):
        return call_llm_vision(
            execution, "recognition", FoodRecognitionResult, image_input
        )


class FilterIngredientsTool:
    @staticmethod
    def filter_ingredients(raw_ingredients):
        food = FoodRecognitionResult.model_validate(raw_ingredients)
        if food.decision != "detected":
            raise Failure("protocol")
        names = {}
        for item in food.items:
            for name in [i.name for i in item.ingredients] or [item.label]:
                names.setdefault(name.casefold(), name)
        return IngredientExtractionResult(
            schema_version=VERSION, ingredients=list(names.values())
        )


class DietaryFilterTool:
    @staticmethod
    def filter_based_on_restrictions(execution, ingredients, dietary_restrictions):
        args = DietInput(
            ingredients=ingredients, dietary_restrictions=clean(dietary_restrictions)
        )
        result = call_llm_text(
            execution, "diet", DietaryConstraintResult, args.model_dump()
        )
        result.check_partition(len(ingredients.ingredients))
        return result


class NutrientAnalysisTool:
    @staticmethod
    def analyze_image(execution, image_input):
        return call_llm_vision(execution, "analysis", AnalysisCandidate, image_input)


# Conservative checks for common exclusions. Unknown relationships still
# require label review. These groups are not a medical allergen database.
FOOD_GROUPS = {
    "dairy": {"milk", "butter", "cheese", "cream", "whey", "casein", "yogurt", "ghee"},
    "peanut": {"peanut", "groundnut", "arachis"},
    "gluten": {"gluten", "wheat", "rye", "barley"},
    "egg": {"egg", "albumen"},
}


def words(value):
    return set(
        re.findall(r"[^\W\d_]+", unicodedata.normalize("NFKC", value).casefold())
    )


def variants(tokens):
    return tokens | {t[:-1] for t in tokens if len(t) > 3 and t.endswith("s")}


def conflicts(ingredients, decision, restrictions):
    """Stop when a diet decision contradicts a recognized explicit exclusion."""
    text = unicodedata.normalize("NFKC", restrictions).casefold()
    blocked = set()
    for index in decision.allowed:
        label = re.escape(
            unicodedata.normalize("NFKC", ingredients.ingredients[index]).casefold()
        )
        if re.search(
            rf"\b(?:(?:no|avoid|without|exclude)\s+{label}s?|{label}s?[- ]free)\b", text
        ):
            return True
    for group, members in FOOD_GROUPS.items():
        for term in members | {group}:
            if re.search(
                rf"\b(?:(?:no|avoid|without|exclude)\s+{term}s?|{term}s?[- ]free)\b",
                text,
            ):
                blocked.update(members | {group} if term in (group, "milk") else {term})
    if re.search(r"\bvegan\b", text):
        blocked.update(
            FOOD_GROUPS["dairy"]
            | FOOD_GROUPS["egg"]
            | {"meat", "beef", "pork", "chicken", "fish", "honey"}
        )
    return any(
        variants(words(ingredients.ingredients[i])) & blocked for i in decision.allowed
    )


def check_instructions(recipe, excluded):
    declared = variants(words(" ".join(i.name for i in recipe.ingredients)))
    text = " ".join([recipe.name, recipe.description or "", *recipe.steps])
    tokens = variants(words(text))
    for name in excluded:
        parts = variants(words(name))
        if words(name) and words(name) <= tokens:
            raise Failure("protocol")
        for group, members in FOOD_GROUPS.items():
            if parts & (members | {group}) and tokens & (members | {group}):
                raise Failure("protocol")
    # Reject common undeclared ingredients even if the diet tool omitted them.
    known = set().union(*FOOD_GROUPS.values()) | {
        "salt",
        "sugar",
        "oil",
        "flour",
        "chicken",
        "beef",
        "pork",
        "fish",
        "honey",
        "shrimp",
        "almond",
        "soy",
        "walnut",
        "sesame",
        "bacon",
        "garlic",
        "onion",
    }
    for step in recipe.steps:
        if (variants(words(step)) - declared) & known:
            raise Failure("protocol")


def generate(execution, ingredients, decision, restrictions):
    if not isinstance(restrictions, str) or len(restrictions) > 500:
        raise Failure("protocol")
    if restrictions.strip():
        restrictions = clean(restrictions)
    ingredients = IngredientExtractionResult.model_validate(ingredients)
    decision = DietaryConstraintResult.model_validate(decision)
    decision.check_partition(len(ingredients.ingredients))
    if (
        decision.unresolved
        or not decision.allowed
        or conflicts(ingredients, decision, restrictions)
    ):
        raise Failure("protocol")
    allowed = {i: ingredients.ingredients[i] for i in decision.allowed}
    result = call_llm_text(
        execution,
        "recipe",
        RecipeResult,
        {
            "ingredients": [
                {"source_id": i, "name": name} for i, name in allowed.items()
            ],
            "restrictions": restrictions,
        },
    )
    for recipe in result.recipes:
        for item in recipe.ingredients:
            if allowed.get(item.source_id) != item.name:
                raise Failure("protocol")
        check_instructions(
            recipe, [ingredients.ingredients[i] for i in decision.excluded]
        )
    return result
