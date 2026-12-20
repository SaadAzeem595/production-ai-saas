# Task 05 | Versioned AI results

The [approved follow-up plan](review-plan.md) reviews commit `76ce129`. See the [remediation and merge review](remediation.md) for current evidence and the [prior verification record](follow-up.md) for the earlier offline run.

Approved implementation design. See [verification and differences](handoff.md). See [baseline evidence](assessment.md), [execution plan](plan.md), [tasks](tasks.md) and [acceptance criteria](acceptance-criteria.md). This specification does not change runtime behavior.

## Scope

Keep the Gradio bridge, verified Clerk ownership, both existing CrewAI-shaped workflows, existing transports, Task 04 prices and settlement. Introduce deterministic validation at every boundary. Exclude new agents, model services, paid evaluation, persistent memory, tracking, personalized recommendations, meal planning, PWA work, new billing behavior and Task 08 nutrition grounding.

```mermaid
flowchart TD
 A[Verified POST and input checks] --> B[Task 04 reserve and capture once]
 B --> C[Workflow context and deadline]
 C --> D{Workflow}
 D -->|Recipe| E[Vision extraction]
 E --> F[Local cleanup]
 F --> G[Optional dietary filter]
 G --> H[Recipe generation]
 D -->|Analysis| I[Single vision analysis]
 H --> J[Validated terminal envelope]
 I --> J
 E & F & G -->|Early terminal outcome| J
 J --> K[Record one outcome]
 K --> L[Escaped Gradio adapter or negotiated JSON]
 M[One provider controller] -.-> E & G & H & I
```

## Proposed Pydantic v2 types

Use one dependency already present. Place contracts in src/contracts.py and keep src/models.py available for compatibility. Freeze generated JSON Schema artifacts under docs/architecture/schemas/ai/2.0/ with fixture hashes. Version literal ai.v2.0 is required on the server envelope and each provider candidate. Reject unknown versions, extra keys, duplicate JSON names, invalid UTF-8, trailing data, nonfinite values, booleans used as numbers and implicit string conversion. Strict validation applies recursively. All fields required unless explicitly nullable. A required nullable key must appear even when its value is unknown. No fabricated defaults. Parse one complete object only. Apply response byte, depth and list bounds before expensive processing.

Proposed initial limits are reviewable operational guards, not nutrition reference standards. Limit decoded candidates to 64 KiB, depth 12, names to 120 characters, narrative fields to 1,000, warnings to eight and list items to 40 unless specified. Trim and reject blank required text, control characters and invalid Unicode. Use strict finite real numbers or integers where specified. Define case-sensitive unit enums. Reject incompatible value/unit pairs. No rounding during validation.

| Proposed model | Fields and invariants |
|---|---|
| AIResponseEnvelope | schema_version, workflow (analysis or recipe), operation_id, outcome, data, warnings, clarification and public correlation ID. Discriminate by outcome and workflow. Only success and partial carry a workflow payload. Ambiguity may carry bounded candidate labels separately. All error states have null data. Server owns IDs, outcome selection and public text. |
| AgentExecutionMetadata | Server-generated trace ID, owner-scoped operation reference, workflow, stage, runner, attempt, prompt and schema versions, configured and resolved model/provider if known, monotonic elapsed milliseconds, fallback count, validation code, usage and settlement. Keep private. |
| StageResult[T] | Typed agent or tool result with an allowlisted stage name, state, optional validated value, outcome and private metadata. Terminal failures cannot supply a usable payload. No duplicate agent and tool envelopes. |
| ProviderError | Allowlisted category, nullable HTTP status, retryable flag computed by policy, nullable retry delay and attempt. No raw error string. ProviderReply is a discriminated union of text, structured candidate, tool calls, refusal or error. |
| ServingSize | Positive finite quantity and unit from g, kg, mL, L, piece, serving, cup, tbsp or tsp. Source is user-supplied or model-estimated. Nullable serving when evidence is missing. Never infer grams from an image or convert volume to mass without evidence. |
| Ingredient | Validated name, optional nullable amount as ServingSize and source item reference when known. Quantities in recipes are suggestions. Missing quantity and unit travel together. |
| FoodItem | Server-local item ID, tentative label, up to five candidate names, nullable portion, bounded ingredients, ambiguity code and nullable confidence with provenance. Accept a score in [0,1] only for a documented score source. Never derive it from prose, a token probability or model self-assurance. |
| FoodRecognitionResult | Decision detected, ambiguous, no_food or clarify, items, limitation codes and nullable question. Detected requires at least one item. Explicit no_food requires zero items. Ambiguity blocks definitive estimates. Refusal and blank results cannot select no_food. |
| IngredientExtractionResult | Recognized items and normalized ingredient list with stable source references. Deterministic cleanup may deduplicate names without introducing new ingredients. Empty cleanup after positive recognition requires clarification or invalid output. |
| DietaryConstraintResult | Disjoint allowed, excluded and unresolved ingredient IDs, constraint codes, warnings and decision. IDs must partition the input set. No additions. No match or an unresolved declared exclusion requires clarification. Never certify allergy safety. |
| NutrientValues | Required nullable energy_kcal, protein_g, carbohydrate_g and fat_g. Each known amount is finite and nonnegative. Additional vitamins/minerals use name, amount and unit from g, mg, µg or percent_dv with explicit basis. Enforce unit compatibility, unique names and no invented daily values. Zero is measured or estimated zero. Null means unavailable. |
| NutritionAnalysisResult | Validated food description or item reference, nullable portion, basis (pictured portion, per serving or per 100 g), NutrientValues, estimate flag, source kind, missing fields, warnings and nullable descriptive assessment. Missing fields must agree exactly with nulls. Require a known basis for reported values. No numeric result when the basis is indeterminate. Do not claim verified measurements, diagnoses or precise calorie accuracy. |
| RecipeResult | One to five Recipe objects. Each requires name, nullable description, 1–40 ingredients, 1–30 ordered nonblank steps, nullable positive integer servings, nullable nonnegative integer prep_minutes and cook_minutes, nullable estimates with basis, dietary warnings and missing fields. Validate allowed ingredient references and exclusions again after generation. Reject empty instructions, unsafe substitutions, negative quantities or fabricated claims. |

For image-only analysis keep the existing single vision request. Its candidate includes recognition and nutrition together. The server validates recognition first and stops before showing uncertain nutrition. Recipe vision can return recognized items and ingredients together. Generate local IDs before filtering and validate downstream references. No extra inference call for validation.

Partial success requires an independently useful, validated result. For analysis require a recognized food, explicit basis and at least one valid core nutrient. Unknown portion or a missing core nutrient requires visible limitations. If all core values are unavailable, request clarification when physical context is missing, otherwise return invalid output. A complete recipe with explicitly unknown optional estimates may render with unavailable labels. Never salvage invalid types, invalid supplied nutrients, broken required structure or exclusion ambiguity by silently dropping fields or recipes. Flag contradictions for review using independently approved fixture bounds. Plausibility checks cannot establish factual accuracy.

## Outcome and settlement contract

HTTP codes below apply to the proposed opt-in JSON representation. Legacy HTML clients retain existing transport conventions through the adapter. Retry means internal permission within the original operation. No UI response initiates automatic resubmission. Every outcome reached after capture retains exactly one debit. Before capture, reject without spend or release a live hold once. A late response never changes settlement.

| Outcome | HTTP | Retry | Display | Existing captured reservation outcome |
|---|---:|---|---|---|
| SUCCESS | 200 | No | Validated result with estimate labels | success |
| PARTIAL_SUCCESS | 200 | No | Valid subset with unavailable labels and warnings | success |
| NO_FOOD_DETECTED | 200 | No | No food identified, suggest a clearer image | success |
| LOW_CONFIDENCE | 200 | No | Tentative candidates only, request confirmation | success |
| CLARIFICATION_REQUIRED | 200 | No | Ask one safe question about portion, visibility or restrictions | success |
| REFUSAL | 200 | Never | Safe refusal message without model text | failed |
| INVALID_INPUT | 400/413/422 | No | Explain supported input or limit | Preflight only |
| INVALID_OUTPUT | 502 | One budgeted regeneration for eligible empty or malformed candidates | Explain unusable response, no raw content | invalid |
| PROVIDER_ERROR | 503 | Transient only | Service unavailable, omit credentials and provider details | failed |
| RATE_LIMITED | 429 | Only within budget and delay | Show safe retry timing and charge state | failed if upstream, no debit for ingress |
| TIMEOUT | 504 | Only before deadline and exhaustion | Explain timeout and recorded charge | timeout |
| INTERNAL_ERROR | 500 | No | Safe error and correlation reference | failed when recordable |

Keep auth 401/403, duplicate/conflict and insufficient credits 409, busy 429 and database outage 503 distinct from AI outcomes. Preserve cancelled for known post-capture cancellations. If database acknowledgment is uncertain, read status using the original owner and key before any action. Surface unknown settlement for reconciliation. No new ledger enum, adjustment, grant or automatic refund. A new clarified submission is a new chargeable intent and needs explicit user action.
