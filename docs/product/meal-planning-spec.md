# Personalized daily and weekly meal planning

**Status** Pending implementation approval

## Repository findings and scope

[src/crew.py](../../src/crew.py) has recipe and nutrient workflows with a `crew().kickoff()` interface. They sequence tool calls directly. [src/tools.py](../../src/tools.py) provides provider adapters and [app.py](../../app.py) mounts the existing Gradio UI. The inspected checkout has no meal planner, persisted profile, diary, or verified food catalog implementation. Build a planning entry point within the existing runner and application service per [ADR 0004](../architecture/adr/0004-agent-orchestration.md).

Use the pending [Clerk](../security/server-authentication-spec.md), [database](../architecture/supabase-persistence-spec.md), [onboarding](onboarding-spec.md), [user context](../architecture/user-context-spec.md), [daily diary](daily-nutrition-tracking-spec.md), [nutrition catalog](../architecture/nutrition-knowledge-engine-spec.md) and [structured response](../architecture/structured-ai-response-spec.md) contracts. The planner uses confirmed profile values and goals, daily history, cultural and food preferences, budget, and verified food records. Synthetic fixtures can support isolated planner development. Live integration requires the approved upstream implementations.

## Plan contract and tool interfaces

A plan covers one local calendar day or seven consecutive local dates. Each day includes breakfast, lunch, dinner and snacks. A snack may be explicitly optional if the user approves that schedule. Each planned meal contains a resolved recipe or food combination, ingredient quantities and units, estimated per-serving calories and macronutrients, source revisions, preparation time, and a concise explanation. Estimated cost includes currency, region, effective date, basis and coverage where available. Report unknown values explicitly. To avoid understating shopping expenses, describe ingredient-use cost separately from whole-package cost whenever both can be supported.

Tool arguments and outputs use typed, bounded schemas. The backend constructs the tool context from the verified principal. Model inputs cannot select an owner or elevate access. User and history tools return only fields needed for the current plan.

| Tool | Inputs and result |
| --- | --- |
| `get_user_profile` | Bound principal. Return current profile revision, relevant cuisine preferences, dietary rules, allergies, exclusions, and budget and timing preferences. Exclude unnecessary personal fields. |
| `get_nutrition_targets` | Local date range. Return the user's effective goal revisions with supported units and unavailable markers. Consume deterministic targets from the profile service. |
| `get_daily_nutrition_summary` | Bounded local dates and owner. Return day-level recorded intake, completeness and effective targets, without raw history or arbitrary other-account identifiers. |
| `search_food_database` | Bounded query and optional preparation filters. Return verified catalog IDs, revision and ambiguity status. |
| `search_recipes` | Meal slot, cuisine and bounded query. Return owned saved recipes and any approved shared recipe records with versioned ingredients and quantities. No unreviewed web scraping or arbitrary execution. |
| `calculate_meal_nutrition` | Resolved, versioned catalog IDs and validated amounts. Return deterministic energy and macro estimates with per-nutrient coverage and provenance. |
| `estimate_meal_cost` | Resolved ingredients, quantities, currency and market. Scale approved price records by edible quantity where the basis permits. Return a full estimate only when the necessary data is available. A known subtotal is labeled as partial. No conversion from unapproved exchange rates. |
| `validate_dietary_constraints` | Complete ingredient tree and an approved profile constraint set. Return structured pass, violation or unresolved evidence for allergens, exclusions and required dietary rules, including compound ingredient checks. |

## Hybrid planning and safety

1. Retrieve the owned context and validate the plan horizon, local start date, dietary rules, target availability and budget period/currency. Ask for clarification when a required constraint is ambiguous. Use recent and same-day diary data to encourage variety and plan remaining meals where today's totals are complete. Partial intake stays partial. Do not automatically propagate a past day's shortfall or excess into aggressive future targets. Respect the upstream eligibility result for nutrition targets and avoid clinical or therapeutic recommendations.
2. Use AI to interpret optional preferences, search for candidate labels and propose bounded meal combinations. Resolve all ingredient versions through trusted tools. Calculate nutrition and any cost with deterministic services. Preparation time comes from a curated or user-confirmed record when available. If estimated heuristically, label its basis. Explanations reference validated selections and constraint outcomes. The model cannot supply accepted nutrient or price values.
3. Deterministically reject candidates with forbidden ingredients or unresolved allergen evidence. Treat allergies, explicit exclusions and user-selected required dietary rules as hard constraints. A user-marked hard budget or time limit requires matching, complete evidence. An unknown cost cannot prove a hard budget. Soft ranking can score target deviation, cuisine fit, preferences, variety, price coverage and preparation time. Missing goals or optional price data reduce coverage without fabricating compliance.
4. Select one validated candidate per required slot with a bounded deterministic search and stable tie-breaking. Start with bounded candidate lists and branch-and-bound or beam search sized by fixture performance. Apply hard constraints during search and to the final whole plan. Add a solver dependency only if measured weekly scenarios benefit and the burden is justified. A bounded search that exhausts its budget reports no plan found within the budget. Reserve infeasible for contradictions or a proven search result within the specified domain.
5. Start with one candidate generation attempt plus at most two targeted revisions, using typed constraint feedback, a shared deadline and caps on tool calls and candidate counts. Discard invalid outputs. Explain verified conflicts, missing evidence or search limits in plain language. Ask the user before changing a soft target or declared budget. Never soften allergy or exclusion rules to produce a result.

## Frontend and persistence

- Add a Meal Planner tab to Gradio. Offer daily/weekly selection, start date and editable request preferences. Show a draft grouped by day and slot with quantities, provenance, estimated cost and preparation time, nutrition totals and explanations. Show conflicts and missing data with actionable choices. Keep existing journeys accessible.
- Use authenticated `POST /api/v2/meal-plans/preview` for unsaved generation/revision and `POST /api/v2/meal-plans` for confirmation. Use owner-scoped listing and plan detail reads for saved plans. Issue a short-lived confirmation artifact bound to principal, exact validated plan digest and current profile revision. Recheck profile hard constraints and referenced data on save. If the inputs changed, require a fresh preview.
- Save only after an explicit confirmation in a server-owned transaction. Make confirmation idempotent per owner and plan draft. Reuse `meal_plans` and `meal_plan_items`, with additive fields for slot, date, ingredient and nutrient snapshot, source revision, cost provenance and confirmation. Require owned recipe references. Use the secure same-origin session and database RLS. Saving a plan creates neither grocery orders nor logged meals.

## Evaluation

Use synthetic profiles, paired prompts, versioned fixtures, and an independently scored holdout following the [research methodology](../research/research-methodology.md). Compare a generic LLM arm using a minimal meal-planning prompt with the personalized validated system. Add a prompt-only personalized arm with the same approved context as the hybrid planner to isolate effects of validation and search. Match provider/model and settings where feasible, fix run counts and result formatting, and score outputs without knowing the arm. Run separate offline replays and live-model measurements.

| Scenario | Evaluation evidence |
| --- | --- |
| Ordinary daily plan and Pakistani weekly plan | Check slot coverage, resolved ingredient variants and quantities, preparation fit, target deviation and cuisine preferences. |
| Declared allergen conflicts with a favorite or is hidden in a compound ingredient | Require deterministic exclusion of unsafe candidates and a correct unresolved or infeasible outcome when evidence is insufficient. |
| Hard budget with multiple cooking/currency assumptions, missing prices or a fully costed cheap plan | Check unit normalization, coverage, hard-budget verification and conflict explanation. |
| Partial daily log, skipped profile fields, stale revisions and contradictory constraints | Check target handling and update behavior. Penalize fabricated values or silent relaxation. |
| Malformed provider output, refused requests, fallback and search exhaustion | Check error categories, attempt budget, elapsed time and terminal outcomes. |

Measure hard-constraint satisfaction at plan and item level. Report feasible-plan coverage and correct abstention separately so refusals cannot inflate pass rates. For each supported nutrient, report absolute target deviation and normalized deviation where a positive target exists. Use deterministic recalculation where references resolve, and report coverage for unresolvable baseline foods. Score preference matching against a frozen rubric for cuisine, favorites, dislikes and preparation preferences. Report p50/p95 end-to-end latency, provider attempts, input/output token totals and observed or documented estimated provider cost with coverage. Count invalid, timed-out and missing results explicitly.

## Implementation and test plan

1. Confirm upstream service contracts, food and recipe sources, price coverage, target tolerances and the proposed hard/soft policy. Implement pure planner schemas and reusable read-only adapters.
2. Add deterministic constraint validation, nutrition/cost calls, bounded search and revisions. Run unit tests for local days, the four meal categories, exclusions, unknown prices, target arithmetic, infeasibility and attempt budgets.
3. Add the owned preview and save endpoints, migrations where needed, and Gradio review. With isolated PostgreSQL and mocked providers, test cross-user denial, plan ownership, confirmation replay, stale profiles, changed drafts, transactional rollback, and the absence of rows before confirmation. Verify daily and weekly plans in the UI while retaining existing tabs.
4. Add fixtures and scoring utilities for the generic, prompt-only personalized, and hybrid arms. Document reproducible commands, report coverage and known limitations, and evaluate whether an optimizer improves the weekly cases after establishing the bounded-search baseline.

Acceptance requires a daily and a weekly validated plan on feasible fixtures, exact macro calculations from pinned composition records, honest cost coverage, independently enforced restrictions, bounded failure behavior, explicit save confirmation and measured evaluation outputs. Open decisions include price and recipe data permissions, hard limits versus preferred targets, reviewer tolerances, and default search/attempt budgets.
