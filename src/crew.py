"""Original direct crew().kickoff() workflows with validated boundaries.

The V1 parser and prompts remain in the frozen research Git object.
"""

from pathlib import Path
import re
from src.contracts import (
    AIResponseEnvelope,
    VERSION,
    DietaryConstraintResult,
    NutritionAnalysisResult,
    RecipeResult,
)
from src.tools import (
    ExtractIngredientsTool,
    FilterIngredientsTool,
    DietaryFilterTool,
    NutrientAnalysisTool,
    generate,
    conflicts,
)
from src.providers import Failure


def terminal(
    ctx, ref, outcome, data=None, candidates=(), clarification=None, warnings=()
):
    return AIResponseEnvelope(
        schema_version=VERSION,
        workflow=ctx.workflow,
        trace=ctx.trace,
        operation_id=ref,
        outcome=outcome,
        data=data,
        candidates=list(candidates),
        clarification=clarification,
        warnings=list(warnings),
    )


class BaseNourishBotCrew:
    def __init__(self, image_data, execution, operation_id, dietary_restrictions=""):
        self.image_data = Path(image_data)
        self.ctx = execution
        self.ref = operation_id
        self.dietary = dietary_restrictions

    def crew(self):
        return self

    def verify(self, inputs, workflow):
        if self.ctx.workflow != workflow or inputs != dict(
            uploaded_image=str(self.image_data),
            dietary_restrictions=self.dietary,
            workflow_type=workflow,
        ):
            raise Failure("protocol")

    def early(self, food):
        if food.decision == "no_food":
            return terminal(self.ctx, self.ref, "NO_FOOD_DETECTED")
        if food.decision == "clarify":
            return terminal(
                self.ctx,
                self.ref,
                "CLARIFICATION_REQUIRED",
                clarification="Can you provide a clearer view of the food and serving?",
            )
        if food.decision == "ambiguous":
            names = [
                name for item in food.items for name in [item.label, *item.candidates]
            ]
            return terminal(self.ctx, self.ref, "LOW_CONFIDENCE", candidates=names[:5])


class NourishBotRecipeCrew(BaseNourishBotCrew):
    def kickoff(self, inputs=None):
        self.verify(inputs, "recipe")
        food = ExtractIngredientsTool.extract_ingredient(self.ctx, self.image_data)
        early = self.early(food)
        if early:
            return early
        items = FilterIngredientsTool.filter_ingredients(food)
        # There is no verified ingredient/allergen database in this milestone.
        if re.search(
            r"\b(?:allerg\w*|anaphyla\w*|celiac|coeliac|intoleran\w*|cross[- ]contamination|traces? of)\b",
            self.dietary,
            re.I,
        ):
            return terminal(
                self.ctx,
                self.ref,
                "CLARIFICATION_REQUIRED",
                clarification="Can you verify ingredient labels and any allergen exclusions before proceeding?",
            )
        if self.dietary.strip():
            decision = DietaryFilterTool.filter_based_on_restrictions(
                self.ctx, items, self.dietary
            )
        else:
            decision = DietaryConstraintResult(
                schema_version=VERSION,
                allowed=list(range(len(items.ingredients))),
                excluded=[],
                unresolved=[],
                warnings=[],
            )
        if (
            decision.unresolved
            or not decision.allowed
            or conflicts(items, decision, self.dietary)
        ):
            return terminal(
                self.ctx,
                self.ref,
                "CLARIFICATION_REQUIRED",
                clarification="Which ingredients can you safely use under your restrictions?",
            )
        result = RecipeResult.model_validate(
            generate(self.ctx, items, decision, self.dietary)
        )
        partial = any(
            r.missing or (r.nutrition and r.nutrition.missing) for r in result.recipes
        )
        return terminal(
            self.ctx,
            self.ref,
            "PARTIAL_SUCCESS" if partial else "SUCCESS",
            result,
            warnings=decision.warnings,
        )


class NourishBotAnalysisCrew(BaseNourishBotCrew):
    def kickoff(self, inputs=None):
        self.verify(inputs, "analysis")
        candidate = NutrientAnalysisTool.analyze_image(self.ctx, self.image_data)
        early = self.early(candidate.recognition)
        if early:
            return early
        result = NutritionAnalysisResult.model_validate(candidate.nutrition)
        return terminal(
            self.ctx,
            self.ref,
            "PARTIAL_SUCCESS" if result.missing else "SUCCESS",
            result,
        )


def validated_output(output):
    """Accept native CrewAI typed output or the direct runner. Never parse raw prose."""
    if isinstance(output, AIResponseEnvelope):
        return AIResponseEnvelope.model_validate(output)
    typed = getattr(output, "pydantic", None)
    if typed is not None:
        return AIResponseEnvelope.model_validate(typed)
    obj = getattr(output, "json_dict", output)
    if not isinstance(obj, dict):
        raise Failure("protocol")
    from src.contracts import decode
    import json

    return AIResponseEnvelope.model_validate_json(
        json.dumps(decode(obj), allow_nan=False)
    )
