# AI contracts and execution | ai.v2.0

Read [the frozen schema bundle](schemas/ai/2.0/contracts.json), [design](../../specs/005-structured-outputs/spec.md), [provider controls](../operations/llm-error-handling.md) and [research guidance](../research/prompt-versioning.md). This describes the feature branch. Hosted operation has not been verified.

## Running code

```mermaid
flowchart TD
 A[Clerk session and POST /api/analyze] --> B[Validate request, image, route and operation ID]
 B --> C[Reserve, verify session again and capture]
 C --> D{Existing direct kickoff}
 D -->|Recipe| E[Recognition and ingredient cleanup]
 E --> F[Optional dietary partition]
 F --> G[Ground recipe ingredient IDs]
 D -->|Analysis| H[Recognition and nutrition in one vision call]
 E & F & G & H --> I[Typed terminal outcome]
 I --> J[Record Task 04 execution outcome]
 J --> K[Safe Gradio HTML or negotiated JSON]
 L[Shared single-attempt transports and retry controller] -.-> E & F & G & H
```

The Python runner in src/crew.py retains both direct crew().kickoff() paths. No new orchestration runtime or validation agent is introduced. The original runner used optional CrewAI imports without constructing native tasks. The V2 runner accepts native CrewAI pydantic and json_dict result properties through validated_output and revalidates them. The YAML role descriptions remain unchanged. Legacy reasoning extraction, prose repair and the original helper signatures are available in the frozen source only. Exploratory scratch clients that call the old tool helpers are not V2 APIs. Do not run those probes with real credentials.

src/contracts.py defines the authoritative strict models. The schema export is a bundle indexed by model name. Resolve each entry as a separate schema root. Rebuild with python -m evaluation.runners.export_contracts. Changes to required fields, units or semantics require explicit version review. JSON Schema alone cannot express all cross-field and workflow invariants. Run the validators on every route.

| Contract | Runtime invariant |
|---|---|
| FoodRecognitionResult and FoodItem | The decision separates detected, ambiguous, clarify and no_food. Only detected items proceed to definitive results. Confidence is null because no integrated route provides calibrated confidence. Image portions are estimates. |
| IngredientExtractionResult and DietaryConstraintResult | Local cleanup deduplicates names and assigns zero-based source positions. Allowed, excluded and unresolved must partition those positions exactly once. Nonmatches and unresolved restrictions stop generation. Recognized allergy wording produces a clarification. |
| AnalysisCandidate and NutritionAnalysisResult | A single vision reply contains recognition and a nullable analysis. Report energy in kcal, macros in grams and typed micronutrients. Basis is pictured portion, serving or 100 g. Known zero stays zero. Missing keys fail even where explicit null is legal. At least one core nutrient must be known. The 100 g mass and energy guards are gross plausibility checks only. |
| RecipeResult | Requires one to five recipes with real source references, exact allowed names, nonempty steps, bounded times, nullable servings and optional serving-based nutrition. Missing fields must match unknowns. Reject substitutions and explicit references to excluded names in instructions. |
| AIResponseEnvelope | Requires version, owner-scoped request UUID, server trace UUID, workflow, outcome, nullable data, candidates, warnings and clarification. No raw provider response is sent. Success data must match workflow and completeness. |
| StageResult, AgentExecutionMetadata and ProviderError | Internal stage values, correlation metadata and sanitized error categories. No identity or financial authority is delegated to generated text. |

## API and settlement

Keep the Task 04 body keys image, workflow and dietary_restrictions. Use the existing session cookie, allowed origin and UUIDv4 Idempotency-Key. The same key and body identify an uncertain retry. Explicit new submissions use fresh keys. The default response has html for presented outcomes or error on failure. ui/structured.py escapes each model-supplied field. UI messages show when a credit was spent. X-AI-Terminal marks a known terminal failure so the browser can distinguish it from a lost response.

Request Accept application/vnd.nutrition-coach.ai.v2+json to receive a structured result. Other explicit vendor versions fail with 406 before reservation. Existing authentication, malformed request, admission, idempotency, insufficient-credit and infrastructure errors keep the bridge error shape. Image validation errors with a valid workflow and intent can return INVALID_INPUT. Do not assume all 4xx responses contain AI data.

| Negotiated outcome | HTTP | Recorded execution result |
|---|---:|---|
| SUCCESS, PARTIAL_SUCCESS, NO_FOOD_DETECTED, LOW_CONFIDENCE, CLARIFICATION_REQUIRED | 200 | success |
| REFUSAL | 200 | failed |
| INVALID_INPUT | 400, 413 or 422 | Preflight, no debit |
| INVALID_OUTPUT | 502 | invalid |
| PROVIDER_ERROR | 503 | failed |
| RATE_LIMITED | 429 | failed for an upstream limit |
| TIMEOUT | 504 | timeout |
| INTERNAL_ERROR | 500 | failed |

Default clients receive 502 for terminal technical AI failures. Duplicate and insufficient-credit responses remain 409. A reservation is released on failed re-verification before dispatch. Successful capture of one credit precedes the first workflow stage. All stages, retries and fallback share that execution, including when a result cannot be displayed. No ledger transaction spans a model request. A crash after capture can leave an unfinished operation. Follow [Task 04 recovery](../operations/task04-billing.md) and never replay the charge to recover a response.

## Security and limitations

Only the protected upload handler supplies the temporary JPEG. No generated URL, arbitrary tool selection or model-controlled path is passed to the file loader. Tool-only messages remain distinct from content. The current stages authorize no model-driven tool execution. Use the direct validated tool sequence. Explicit refusals stop the controller. System instructions and untrusted input are separate messages. No model sees Clerk tokens, database credentials or Stripe data.

Injection defenses constrain privileges and rendering. They cannot guarantee semantic correctness of generated prose. Allergen detection includes conservative English wording and exact references only. It cannot validate ingredient labels, cross-contamination or every language. Warnings and estimates are not clinical advice or measured nutrition. Full grounding belongs to Task 08. Do not enable the workflow for safety-critical allergy decisions.


## Additional application checks for ai.v2.0

The JSON shape is unchanged. After Pydantic type checks, the validator uses 100 g for the reference basis or converts a known g/kg portion to grams for pictured and serving results. It rejects energy over 10 kcal per gram and combined protein, carbohydrate and fat over 101% of known mass. Individual mass-based micronutrients are also bounded by that mass tolerance. It never infers a gram weight from volume or count. A coarse maximum of 20,000 kcal and 5,000 g of combined macros per reported result also applies with unknown weight. These are provisional product limits for rejecting gross errors. They need domain-owner review for unusually large portions and do not validate nutrient accuracy. Core nutrient names and recognized aliases cannot be repeated as micronutrients.

Ingredient source IDs, exact names and the diet partition remain mandatory. Literal exclusions, common food groups and a bounded English vocabulary provide extra checks for contradictory dietary decisions and undeclared ingredients in steps. The runner asks for clarification on recognized unresolved constraints. It rejects contradictory generated recipes. Synonyms, compound foods, non-English terms, negation and preparation verbs can cause missed matches or false positives. The checks do not establish allergy safety. Keep label review and estimate warnings visible.
