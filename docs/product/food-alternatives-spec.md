# Context-aware food alternatives

**Status** Pending implementation approval

## Repository findings and scope

[app.py](../../app.py) currently invokes nutrition analysis through `NourishBotAnalysisCrew.kickoff` in [src/crew.py](../../src/crew.py) and renders with `format_analysis_output` in [ui/__init__.py](../../ui/__init__.py). The working tree has a [meal-planning specification](meal-planning-spec.md) and no implemented planner. The approved implementation will share the [owner-scoped user context](../architecture/user-context-spec.md), [daily targets and intake](daily-nutrition-tracking-spec.md), and [grounded food catalog and calculator](../architecture/nutrition-knowledge-engine-spec.md) interfaces. These are pending implementations. Preserve the V1 workflow and add alternatives to the V2 nutrition and planning surfaces through one common service.

## Request and response contract

- Accept a verified catalog food revision and validated portion, or a recognized food candidate list. A model label starts a lookup. When preparation, identity or serving weight is ambiguous, require selection or clarification before displaying a numeric comparison. Use the authenticated principal and requested diary date or planner slot to retrieve a bounded context. Reject client-supplied owner IDs, nutrient totals, prices and safety assertions.
- Mark whether the food is a proposed addition, an already logged meal item being considered for replacement, or a current plan component. For a proposed addition, compare each portion against eligible remaining targets. For an owned logged replacement, reverse the original snapshot exactly once in the hypothetical calculation. When the meal was not logged or ownership is unverified, the diary remains unchanged. For a planned replacement, use the rest of the draft plan's known totals. A comparison never writes to the diary or saves a plan.
- Return a bounded ranked list, comparison basis, both food revisions and portions, nutrient and cost values with provenance, evidence coverage, and safe explanatory reason codes. Put unknown alongside the affected value. Distinguish source-reported values, portion-scaled estimates, recipe-derived estimates, and missing data. Round for display only.

| Comparison field | Behavior |
| --- | --- |
| Original food and alternative | Show names, preparation or variant, and source citations. |
| Portion | Show amount and unit for both. Prefer the same edible gram weight when appropriate. Use explicit recorded serving weights for unlike portions and label the basis. |
| Calories, protein, carbohydrates, fat | Scale pinned verified data through the nutrition engine. Compare only compatible definitions and available values. Show an explicit zero only when supported. |
| Estimated cost | Use approved regional prices with a documented currency, effective date and quantity basis. Do not compare a whole-package price with a per-portion cost or infer a missing exchange rate. |

## Retrieval, exclusion and ranking

1. Retrieve a bounded candidate set from verified food records using reviewed food groups, ingredient roles, preparation method and cultural tags. Include substitutions only when the intended role and portion are meaningful. Deduplicate revisions and equivalent aliases, exclude the original identity, and add approved regionally relevant variants where supported.
2. Run the existing deterministic dietary validator before ranking. Reject candidates with declared allergies, ingredient exclusions or required dietary-rule conflicts. Check compound ingredients and aliases through curated data. A missing ingredient declaration cannot establish suitability for a relevant hard exclusion. Likewise, a strict budget or availability requirement needs matching, current evidence. Clarify when evidence is unresolved. Avoid any guarantee about cross-contact or suitability for a medical diet.
3. Score eligible candidates on normalized nutrition fit, preference similarity, budget fit, cultural relevance and ingredient availability. Nutrition fit uses only comparable known values against the confirmed goals and relevant same-day or planning context. Remaining targets are optional signals with coverage, and an already exceeded target must not automatically produce a restrictive recommendation. Use a reviewed, versioned scoring configuration with stable ordering on ties.

| Signal | Proposed scoring basis |
| --- | --- |
| Nutrition | Compare projected intake against relevant estimated target bands when complete totals and supported target values exist. Otherwise show only descriptive comparable differences where available. |
| Preference similarity | Score content tags, culinary role and confirmed liked/disliked ingredients. Explicit restrictions always take precedence over favorites or session instructions. |
| Budget | Compare same-basis portion costs against a confirmed budget for the relevant horizon, or between foods when no cap is present. Mark partial price coverage and omit unsupported claims. |
| Cultural relevance | Use the user's stated cuisines and reviewed recipe/food tags. Avoid inferring culture from name, location or dietary stereotypes. |
| Availability | Use verified catalog evidence or user-confirmed available ingredients. For soft availability, report unknown when data is missing. |

Use a common denominator across candidates for the active scoring dimensions so candidates with missing data cannot improve their rank by omitting weaker signals. Give missing dimensions no positive contribution, carry coverage separately, and apply deterministic tie-breaks using evidence coverage then stable catalog ID. If preferences conflict, keep hard constraints intact and ask the user which soft preference matters more when needed. If too little evidence remains, return a clarification or no verified alternative.

## Explanations and integration

- Generate explanations from validated score components and computed comparisons. Explain why a suggestion may fit this user's goal, spending limit or cuisine for this portion. Avoid labeling foods universally good or bad and avoid treatment claims. Prefer deterministic templates with source citations. An optional LLM may rephrase validated facts through the existing adapter, but it cannot add or modify metrics, compliance claims or ranking.
- Add an authenticated alternatives endpoint such as `POST /api/v2/food-alternatives` for selected or confirmed food inputs. Use one reusable tool and scoring service in the existing runner. Attach alternatives to a resolved nutrition-analysis result and show the side-by-side view in Gradio. In the meal planner, propose a substitution for a specific slot, recalculate the whole draft, and revalidate all plan constraints. Any plan change requires a new save confirmation under the existing plan workflow.
- Read owner context and diary data through shared repositories. Cache versioned public catalog records only. Keep user-specific replies private, cap result and input sizes, escape user-visible explanations, and avoid logging private context. Preserve the original nutrition response if the alternatives service is unavailable.

## Implementation and verification plan

1. Confirm shared catalog tags and food roles, profile/diary interfaces, price and availability sources, and default score weights. Add typed schemas and pure filtering, scoring and explanation logic with deterministic unit tests.
2. Integrate the shared calculator and validator and the proposed authenticated route. Exercise isolated fixture data and owner-scoped repositories, with mocked recognition or explanation providers. Add the analysis comparison and planner replacement views.
3. Test dietary exclusions for synonyms, compound ingredients, unresolved safety evidence and declared allergies conflicting with favorites. Test weighted ranking and stable ties, candidate role matching, daily targets for unlogged and logged replacements, culture and preference conflicts, and soft versus hard budgets and availability.
4. Test null versus zero, estimated versus missing cost, incomplete nutrition and diary coverage, currency/basis mismatches, ambiguous recognition and stale profile revisions. Verify cross-user isolation, no writes from comparison alone, and revalidation before saving a modified plan.

Acceptance requires suitable, explainable ranking from verified records, hard-exclusion compliance for all returned alternatives, honest comparisons across portions and evidence coverage, and end-to-end use from both V2 surfaces. Report tests and open decisions on ranking weights, substitution taxonomy, and cost and availability evidence. Sparse data can yield fewer alternatives or an explicit no-match result.
