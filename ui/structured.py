"""Render only validated V2 payloads. The legacy extraction path is never used."""

from html import escape

MESSAGES = {
    "NO_FOOD_DETECTED": "No food was identified. Try a clearer photo.",
    "LOW_CONFIDENCE": "Identification is uncertain. Please confirm the food before relying on an estimate.",
    "REFUSAL": "The model declined this request.",
    "PARTIAL_SUCCESS": "Some information is unavailable. Only the available estimates are shown.",
    "INVALID_INPUT": "Check your image and preferences.",
    "INVALID_OUTPUT": "The response could not be validated.",
    "PROVIDER_ERROR": "The analysis service is temporarily unavailable.",
    "RATE_LIMITED": "The provider is busy. Wait before making another request.",
    "TIMEOUT": "Analysis timed out.",
    "INTERNAL_ERROR": "The nutrition workflow could not finish.",
}


def amount(value):
    if value is None:
        return "Unavailable"
    return f"{value.quantity:g} {escape(value.unit)}"


def warnings(items):
    return "".join(f"<p>{escape(item)}</p>" for item in items)


def nutrition(item):
    body = [
        f"<h3>{escape(item.description)}</h3>",
        f"<p>Model estimates per {escape(item.basis.replace('_', ' '))}. Portion: {amount(item.portion)}</p>",
    ]
    nutrients = item.nutrients
    rows = [
        ("Energy", nutrients.energy_kcal, "kcal"),
        ("Protein", nutrients.protein_g, "g"),
        ("Carbohydrates", nutrients.carbohydrate_g, "g"),
        ("Fat", nutrients.fat_g, "g"),
    ]
    rows.extend((m.name, m.amount, m.unit) for m in nutrients.micronutrients)
    body.append("<table><tbody>")
    for name, value, unit in rows:
        label = "Unavailable" if value is None else f"{value:g} {escape(unit)}"
        body.append(f"<tr><th>{escape(name)}</th><td>{label}</td></tr>")
    body.append("</tbody></table>")
    return "".join(body) + warnings(item.warnings)


def render(result):
    body = ["<div class='results-container'>"]
    if result.outcome in MESSAGES:
        body.append(f"<p>{escape(MESSAGES[result.outcome])}</p>")
    if result.clarification:
        body.append(f"<p>{escape(result.clarification)}</p>")
    if result.candidates:
        body.append(
            "<p>Possible matches: " + escape(", ".join(result.candidates)) + "</p>"
        )
    body.append(warnings(result.warnings))
    if result.data and result.workflow == "analysis":
        body.append(nutrition(result.data))
    elif result.data:
        body.append(
            "<p>Check all ingredients and labels against your dietary restrictions.</p>"
        )
        for recipe in result.data.recipes:
            body.append(f"<article class='recipe-card'><h3>{escape(recipe.name)}</h3>")
            if recipe.description:
                body.append(f"<p>{escape(recipe.description)}</p>")
            for key, label in (
                ("servings", "Servings"),
                ("prep_minutes", "Prep (min)"),
                ("cook_minutes", "Cooking (min)"),
            ):
                value = getattr(recipe, key)
                body.append(
                    f"<span>{label}: {value if value is not None else 'Unavailable'} </span>"
                )
            body.append("<ul>")
            for ingredient in recipe.ingredients:
                body.append(
                    f"<li>{escape(ingredient.name)} — {amount(ingredient.amount)}</li>"
                )
            body.append("</ul><ol>")
            body.extend(f"<li>{escape(step)}</li>" for step in recipe.steps)
            body.append("</ol>" + warnings(recipe.warnings))
            body.append(
                nutrition(recipe.nutrition)
                if recipe.nutrition
                else "<p>Nutrition unavailable.</p>"
            )
            body.append("</article>")
    body.append("<p>One credit used. A new submission uses another credit.</p></div>")
    return "".join(body)
