# Task 05 review and proposed implementation plan

Planning baseline, 2026-12-20. Branch `feature/structured-outputs` at `76ce129`. The user subsequently approved implementation. See the [follow-up record](follow-up.md) for actual changes and test results.

## Decision and scope

Keep the existing ai.v2.0 wire format, synchronous private bridge, direct workflow runner, Task 04 charging point and frozen research source. Close the gaps below with tests first. A user should receive a validated result or a safe explanation, understand whether a credit was spent and never cause a second execution by replaying an intent.

The [original assessment](assessment.md) describes the predecessor. The [handoff](handoff.md) records a local run before the implementation commit. Its statement about uncommitted work is historical. The original spec's approval does not authorize this follow-up. The ADR index calls all decisions proposed, while ADR 0002 explicitly approves Task 02 implementation with hosted validation pending. Treat ADRs 0003–0005 and 0008 as design direction pending owner review. Follow the [roadmap](../../docs/product/roadmap.md) and [migration gates](../../docs/architecture/migration-strategy.md) before release. The feature branch contains prerequisite commits absent from develop. Preserve their ordering.

## Current architecture and evidence

```mermaid
flowchart TD
  A[Gradio secure bridge] --> B[Clerk owner and upload checks]
  B --> C[Route preflight and owner-bound reserve]
  C --> D{Session still valid?}
  D -->|No| E[Release fenced hold]
  D -->|Yes| F[Capture once]
  F --> G[Analysis vision candidate]
  F --> H[Recipe vision recognition]
  H --> I[Local extraction and optional diet decision]
  I --> J[Recipe generation and source checks]
  G --> K[Validate envelope and correlation]
  J --> K
  H -->|Uncertain or empty| K
  I -->|Unresolved| K
  K --> L[Record terminal outcome and serve HTML or V2 JSON]
```

All model steps share one execution budget. Failure exits after capture also reach terminal accounting. No model owns the operation ID, ledger or session.

| Boundary | Verified behavior at review |
|---|---|
| Orchestration | `config/agents.yaml` and `config/tasks.yaml` describe ingredient detection, dietary filtering, nutrient analysis and recipe suggestion. The active `src/crew.py` classes expose `crew().kickoff()` and run Python directly. YAML role, goal, backstory, description and expected-output fields do not control this execution. Preserve both configurations. |
| Recipe | `NourishBotRecipeCrew.kickoff` calls `ExtractIngredientsTool.extract_ingredient` with a private image, then `FilterIngredientsTool.filter_ingredients` deduplicates names. `DietaryFilterTool.filter_based_on_restrictions` takes indexed names and restriction text when present. `src/tools.py:generate` sends allowed IDs and names plus restrictions and checks returned references. Unresolved choices, no eligible ingredients and recognized allergy wording stop generation. |
| Analysis | `NourishBotAnalysisCrew.kickoff` calls `NutrientAnalysisTool.analyze_image` once per initial attempt. Recognition and optional nutrition share one vision candidate. `BaseNourishBotCrew.early` handles non-definitive decisions. No extra vision request is proposed. |
| Validation | `src/providers.py:normalize` separates text, structured content, refusal and calls. `src/execution.py:Execution.ask` uses `src/contracts.py:decode`, stage validation and `StageResult`. `src/crew.py:validated_output` accepts a typed envelope, CrewAI-style `.pydantic` or `.json_dict`, or a dictionary. Preserve these seams. Native task output settings would require an active CrewAI task graph. Introducing one would change call counts and research conditions. |
| HTTP and UI | `app.py:submit_analysis` serves POST `/api/analyze`. `ui/secure_browser.js` consumes the default HTML/error response from `ui/structured.py:render` and `MESSAGES`. The older `ui/__init__.py` functions `extract_crew_output_dict`, `format_recipe_output` and `format_analysis_output` are outside this protected result path. Keep prose recovery confined to V1 replay. |

### Routes and historical failures

`src/providers.py:DEFAULTS` supplies these source defaults. Credentials, deployed overrides, model availability and prices were not inspected. `configured` checks provider, modality, approved identifiers, credentials and selected endpoint constraints. `transport` uses local Ollama HTTP or LiteLLM, with optional native schemas and mandatory local validation.

| Provider | Text | Vision |
|---|---|---|
| OpenRouter | google/gemma-4-26b-a4b-it:free | qwen/qwen-2-vl-72b-instruct |
| Ollama | llama3.2 | llama3.2-vision |
| GitHub Models | gpt-4o-mini | gpt-4o-mini |
| Gemini | gemini-2.5-flash | gemini-2.5-flash |
| Groq | llama-3.3-70b-versatile | unsupported |
| Watsonx | ibm/granite-4-h-small | meta-llama/llama-3-2-90b-vision-instruct |

History records OpenRouter regional denial in `7fb6c27`, empty-fridge false positives in `cfc6d21` and refusal handling at the V1 baseline. The [V1 report](../../docs/research/v1-baseline.md) records five blank simulated attempts and two terminal failures across twelve supported cases. These are fixture observations. [Regression cases](../../tests/regression/test_workflows.py) cover empty replies, fallback exhaustion and permissive parsing. [Provider tests](../../tests/structured/test_providers.py) and [contract tests](../../tests/structured/test_contracts.py) exercise nulls, tool calls, HTTP failures, malformed wire data, types, units and missing values. These sources establish risks and test coverage, not live incident frequencies or nutritional accuracy.

## Proposed contract and compatibility specification

Reuse [src/contracts.py](../../src/contracts.py) and the [exported JSON Schema](../../docs/architecture/schemas/ai/2.0/contracts.json). Keep strict types, finite quantities, extra-field rejection, instance revalidation and version literals. Reject duplicate JSON keys and unknown versions. A required nullable field must appear. Keep cross-field validators even where a provider accepts JSON Schema.

| Existing models | Required acceptance behavior |
|---|---|
| FoodRecognitionResult, FoodItem, Ingredient, ServingSize | Preserve candidates, ambiguity, nullable ingredients' amounts and estimated image portions. Keep confidence null. No-food has no recognized items. Ambiguity or clarification cannot become a definitive analysis. |
| ImageInput, DietInput in src/tools.py, IngredientExtractionResult, DietaryConstraintResult | Accept trusted private image paths and bounded data. Check that allowed, excluded and unresolved indices partition the source exactly once. Validate again at consumption. |
| AnalysisCandidate, NutritionAnalysisResult, NutrientValues, Micronutrient | Require description, basis, nullable portion, model_estimate provenance, warnings and exact missing indicators. Preserve measured units for kcal, grams and typed micronutrients. Reject negative values, impossible bounds, unsupported units, non-finite values and all-unknown core nutrients. Zero is known. No verified weight or nutrient claims. |
| RecipeResult, Recipe, RecipeIngredient | Require 1–5 recipes, names, 1–40 source-linked ingredients and 1–30 ordered steps. Validate nullable descriptions, quantities, units, positive servings, nonnegative bounded prep and cook times, optional serving nutrition, warnings and consistent missing lists. |
| StageResult, ProviderError, AgentExecutionMetadata, AIResponseEnvelope | Keep typed internal results and sanitized errors separate from public data. Bind stage to expected schema and modality. Validate workflow, operation UUID, trace, outcome, payload, candidates, warnings and clarification. Reject preflight-only outcomes from a captured runner. |

Retain `Accept: application/vnd.nutrition-coach.ai.v2+json`, default cards and existing version rejection. Preserve default technical error HTTP 502 with the terminal header and charged message. Keep authentication, admission, configuration and duplicate errors separate from generated outcomes. Incompatible public changes require a new version, parallel reader tests and consumer approval.

### Outcome policy

HTTP below applies to negotiated responses. Retry means internal eligibility before a terminal reply. Never resubmit a terminal request automatically. All captured rows cost one credit total. The last column names Task 04 execution status.

| Outcome | HTTP | Retry | Display | Accounting |
|---|---:|---|---|---|
| SUCCESS | 200 | No | Validated full result with estimate labels | success |
| PARTIAL_SUCCESS | 200 | No | Validated usable fields and explicit gaps only | success |
| NO_FOOD_DETECTED | 200 | No | Ask for a clearer food image | success |
| LOW_CONFIDENCE | 200 | No | Show possible names as uncertain | success |
| CLARIFICATION_REQUIRED | 200 | No | Ask for the missing detail, withhold result | success |
| REFUSAL | 200 | No | Safe refusal, no alternate | failed |
| INVALID_INPUT | 400/413/422 | No | Correct input before execution | no capture |
| INVALID_OUTPUT | 502 | Empty or malformed once only | Explain unusable response | invalid |
| PROVIDER_ERROR | 503 | Network or selected 5xx only | Temporary failure or unavailable route | failed |
| RATE_LIMITED | 429 | Within delay budget | Ask user to wait | failed |
| TIMEOUT | 504 | Only after finished transient attempt | Explain timeout and charge | timeout |
| INTERNAL_ERROR | 500 | No | Generic safe failure | failed |

## Implementation sequence after approval

1. **Lock the baseline.** Record dependency versions, schema digest, fixture hashes and starting revision. Review the existing [tasks](tasks.md) and [criteria](acceptance-criteria.md) against the test matrix below. Reproduce each suspected gap offline before editing. Preserve the schema bundle unless a separately approved version is required.
2. **Enforce workflow boundaries.** In `Execution.ask` bind each stage to its exact schema, modality and workflow. The current guard checks workflow and image presence but accepts a caller-supplied schema. Check malformed intermediate outputs before consumption. In `app.py:analyze_food` reject a correlated but impossible post-capture INVALID_INPUT as INVALID_OUTPUT. Today `SETTLEMENT.get(..., "success")` could record it as success. Test with injected runners. Preserve valid tool-only normalization as a recognized turn. Current stages authorize no dynamic tool dispatch, so stop with a protocol outcome without retry or execution.
3. **Harden provider handling.** In `translate` distinguish explicit unknown-model codes from ambiguous HTTP 404 and temporary outages. Keep permanent model errors nonretryable and map them to existing public PROVIDER_ERROR. Avoid raw exception matching. Test refusal precedence, mixed blocks, null content, malformed arguments, unexpected response objects, 401/403, quota, rate limits, network interruption and late replies.
4. **Constrain fallback and timing.** Require any configured alternate to preserve primary native-schema requirements before reservation. Currently `transport` decides native mode afresh per model. An alternate can drop to prompt-only JSON even though local validation remains. Reject mismatches, auto-routing and incompatible modalities. Verify that no route switches provider or adds metered execution without approval. Keep research fallback disabled. Check elapsed time after validation as well as after transport. The current deadline begins at Execution creation, excludes upload processing and cannot terminate running SDK threads.
5. **Verify accounting and browser behavior.** Exercise the real protected bridge with mocked transport and authorized disposable PostgreSQL only. Confirm one capture on all executed outcomes, matching terminal status, escaped output, visible charging and safe duplicate handling. Change UI only for reproduced gaps.
6. **Close diagnostics and research gaps.** Test a redacted join of attempt and terminal records in `evaluation/structured.py`. Preserve attempt timing, agent/tool, selected and known resolved model, provider, stage, prompt/schema, usage, errors and terminal retries/fallbacks. Use trace as public-log correlation. Keep the operation ref in the owner-scoped envelope and ledger. If reconciliation requires a durable trace-to-ref link, obtain security approval for a restricted mapping. Separate provider validation from later business-rule rejection. Record unknown usage and costs as null.
7. **Document and review.** Update the existing [contract and lifecycle documentation](../../docs/architecture/ai-output-contracts.md), [runbook](../../docs/operations/llm-error-handling.md) and handoff with verified differences, exact commands, failures, skips, limitations and rollback decision. No release actions.

### Retry, security and settlement invariants

Keep `Execution.ask` as sole retry owner. LiteLLM receives zero retries and no fallback list. Preserve at most three attempts per stage and five calls per recipe or three per analysis, reserving capacity for later steps. Limit OpenRouter vision to 20 seconds and others to 30 within 90 seconds overall. Use full jitter from a 0.5-second exponential base capped at four seconds. Honor Retry-After as a minimum and stop if over 15 seconds or outside remaining time. Never change request content. Limit existing empty/malformed regeneration to one on eligible routes. No schema repair, auth retry, refusal bypass or quota retry. One same-provider alternate per operation only for completed transient failures. Keep metered extras off. Unfinished workers retain one of four slots until exit. Defer circuit breakers until saturation data justifies them.

`credits_manager.py:Credits.reserve` binds owner, ref, workflow and digest. Recheck Clerk before capture, release the fenced hold on session failure and let existing recovery handle expired holds. `Credits.capture` precedes kickoff. Each database operation has its own transaction. Keep provider calls outside them. Reuse ref and trace across every attempt. Record terminal state through `Credits.operate`. A lost settlement acknowledgement requires reconciliation of captured unfinished records, never another execution. Verify duplicate, changed-input and insufficient-credit 409 responses with no new provider call. Keep Stripe and entitlements unchanged.

Apply [threat model](../../docs/security/threat-model.md) controls to uploaded bytes, restrictions, labels, generated text and future retrieval. Bound private image handling, escape every browser field and never grant generated text file, network, billing or identity authority. Source matching and substring checks cannot establish allergen safety or catch every paraphrase. Include adversarial instructions in names, warnings and recipe steps. Abstain on unresolved constraints. Plausible wrong estimates remain possible until separately grounded and evaluated in Task 08.

### Prompt and evaluation policy

Preserve V1 `6e3c0fe0265139cd08e8f02af4ce997c35048b17` via `evaluation/baseline_source.py`. Keep `src/execution.py:VERSIONS`, `RULES` and `instructions` for recognition, analysis, diet and recipe at their individual 2.0 versions unless behavior changes. Hash the stable instructions and sorted schema. Keep untrusted JSON and images separate. Never log prompts, dietary text, uploads, auth material, provider bodies or payment records.

Retain passive cached-token reporting only. [Gemini](https://ai.google.dev/gemini-api/docs/caching), [OpenRouter](https://openrouter.ai/docs/guides/best-practices/prompt-caching) and [Groq](https://console.groq.com/docs/prompt-caching) document route-dependent caching. No active route hit rate or retention guarantee was established. Treat GitHub, Watsonx and Ollama cache support as unverified here. No explicit cache creation, global response sharing, Redis, new SDK or tracing service. For authorized trials group by provider, model, prompt digest and schema. Report cache hit incidence among reported requests, cached input share and paired cold/warm latency. Require verified tariffs for savings.

Use a distinct contract-only variant outside A/B/C/D. Freeze dataset, sampling, route, runtime and budgets. Separate replay, mocks and observations. Use `evaluation/structured.py:summarize` for candidate validity/failure, usable completion, transient recovery, retry/fallback incidence, mean and nearest-rank p95 latency, tokens, costs and coverage. Report expected abstentions separately. Compare nutrition only with reviewed labels on matching serving bases. Follow the [methodology](../../docs/research/research-methodology.md) for paired comparisons and uncertainty.

## Acceptance gates and verification instructions

| Suite | Required evidence |
|---|---|
| `tests/structured/test_contracts.py` | Frozen export matches. Valid recognition, analysis, recipes and partial results pass. Missing keys, unknown versions, wrong types, duplicate keys, invalid quantities, steps, units, times and mismatched missing lists fail safely. |
| `tests/structured/test_providers.py` | Mock all six routes. Assert classification, exact transport counts, Retry-After dates and seconds, deadline exhaustion, uncancellable calls, compatible fallback, native-mode mismatch, research isolation and no retry on permanent errors. |
| `tests/security/test_structured.py`, `test_bridge.py`, `test_auth.py` | Inject malicious user and tool data, malformed intermediates, invalid terminal outcomes and wrong correlation. Assert zero unauthorized calls, no sensitive logs, correct statuses, no unescaped HTML and owner isolation. |
| `tests/database/test_billing.py` plus protected bridge | Extend existing single-debit retry/fallback tests with ledger and terminal assertions, concurrency, timeout recovery, lost acknowledgement, partial results and duplicate releases. Independent checks of balance and provider count must agree. |
| `tests/regression`, `tests/security/test_browser.cjs` | Frozen V1 dispositions unchanged. Check upload, both workflows, optional diet, estimate and missing labels, clarification, errors, insufficient credits and logout. Distinguish simulated DOM checks from real Gradio smoke tests. |

After approval use an isolated checkout and fixture-only credentials. Run `python -m pytest tests/structured -q` first. With separately authorized disposable database writes and repository test prerequisites, run `python -m pytest tests -q` and `node --test tests/security/test_browser.cjs`. Explicitly target tests because pytest.ini defaults to regression. Record commits, suite counts, skips, timings and failures. Require a separate isolated Gradio smoke check with mock transport. Do not infer hosted or paid performance.

The prior handoff reports 232 Python passes and two simulated browser passes. **No tests were run for this planning review.** Current acceptance is unverified. Block implementation on explicit approval, database writes on authorization, and hosted trials or rollout on separate decisions. Keep controlled research, metered retries and fallback experiments off by default. Roll back changes only to the secured prior application with PostgreSQL authoritative.
