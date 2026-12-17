"""Typed tools for the existing direct runner. Only server-owned files are encoded."""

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
    return execution.ask(
        stage, schema, {}, validate_and_preprocess_image(arg.image_input)
    )


def call_llm_text(execution, stage, schema, payload):
    return execution.ask(stage, schema, payload)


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


def generate(execution, ingredients, decision, restrictions):
    ingredients = IngredientExtractionResult.model_validate(ingredients)
    decision = DietaryConstraintResult.model_validate(decision)
    decision.check_partition(len(ingredients.ingredients))
    if decision.unresolved or not decision.allowed:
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
        instructions = " ".join(
            [recipe.name, recipe.description or "", *recipe.steps]
        ).casefold()
        if any(
            ingredients.ingredients[i].casefold() in instructions
            for i in decision.excluded
        ):
            raise Failure("protocol")
    return result
