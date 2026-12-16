# Versioned structured AI response contracts

**Status** Pending implementation approval

## Current behavior

- [src/crew.py](../../src/crew.py) runs recipe extraction, ingredient cleanup, optional dietary filtering, and recipe generation through `NourishBotRecipeCrew.kickoff`. `NourishBotAnalysisCrew.kickoff` invokes a vision tool. The active runner exposes a CrewAI-shaped interface and executes Python call sequences. [The agent YAML](../../config/agents.yaml) and [task YAML](../../config/tasks.yaml) describe roles without assembling the active workflows.
- `BaseNourishBotCrew._parse_json` recovers fragments from fences or surrounding text. `_extract_recipes_from_text` can create recipe-shaped values from prose. [src/models.py](../../src/models.py) has optional defaults and loosely typed dictionaries. [ui/__init__.py](../../ui/__init__.py) can extract and display raw model text or substitute placeholder nutrition and portion values.
- [src/tools.py](../../src/tools.py) selects vision and text providers via `call_llm_vision` and `call_llm_text`. `_safely_extract_content` can use reasoning, refusal or tool-call content as ordinary text. `is_empty_or_refusal_response` conflates several empty and refusal cases. Some provider routes try multiple models sequentially and log raw exceptions.
- [app.py](../../app.py) `analyze_food` deducts through the legacy JSON manager before calling `kickoff`. Provider retries inside a single submission can stay below this billing boundary. Durable dedupe for independent requests depends on the [pending payment ledger](../security/credit-ledger-stripe-spec.md).

## Contract

Use Pydantic v2 strict, typed models and publish generated JSON Schema for the first structured contract. Use a literal `schema_version` of `1.0` for this contract family. Include a response kind and discriminated outcome. Each outcome constrains what data it can carry. The server assigns request correlation, execution status, version and sanitized provider details. The model supplies only the domain fields and supported domain outcomes. Reject extra fields, duplicate JSON keys, malformed bodies, missing required keys and unknown versions. Bound payload, strings and collection sizes. Validate semantic invariants in addition to shape. [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/)

| Schema | Required semantics |
| --- | --- |
| Food recognition | Confirmed candidates or explicitly tentative candidates with bounded labels and an uncertainty reason. A successful recognition must have at least one edible item. Candidates marked tentative require confirmation before a definitive nutrition estimate or meal logging. |
| Nutrition analysis | Dish identity, explicit serving basis and typed energy/macronutrient fields with units and estimate provenance. Represent unknown supported measurements explicitly as null. Preserve an explicit zero only when provided as a supported value. Optional micronutrients are typed named measurements or daily values. Quantities must be finite and nonnegative. |
| Recipe generation | A bounded list of recipes with title, ingredients, ordered instructions, and serving information where known. Optional kcal per serving stays unknown when unavailable. Recipe ingredients must be grounded in validated inputs, and declared allergies act as hard exclusions. |
| Meal recommendations | A bounded list of suggestions with meal label, relevant grounding, constraints and concise rationale. Optional nutrition estimates use the same measurement types. Define and test the schema without adding a new Gradio workflow during this change. |
| Agent execution status | Server-assigned request and workflow, lifecycle state, attempt count and elapsed time. A terminal state requires a terminal outcome. Intermediate state carries no terminal success payload. |
| Provider errors | Allowlisted error categories, optional provider/model identifier drawn from configuration, optional status code, retryability and attempt count. Retain safe correlation data in internal events and map it to concise user messages. Exclude raw provider bodies, URLs with parameters, credentials, prompts, images and reasoning. |

| Outcome | Contract and UI behavior |
| --- | --- |
| `SUCCESS` | Valid payload for the response kind. Render it with context-safe escaping. Any value labeled estimated stays visibly identified as such. |
| `NO_FOOD_DETECTED` | Explicit non-food evidence or a validated no-food decision. Render an informational empty state without synthetic zeros. |
| `LOW_CONFIDENCE` | Tentative food candidates or identification ambiguity with a reason. Prompt for confirmation before presenting a definitive nutrition result. |
| `CLARIFICATION_REQUIRED` | One concise request for missing input or alternate preferences. A no-dietary-match case maps here even if food is present. |
| `REFUSAL` | Explicit provider refusal or policy block. Show safe copy. Do not retry or fall back around the refusal. |
| `INVALID_OUTPUT` | Blank, `None`, malformed, structurally incomplete or semantically invalid model output after the allowed recovery. Never render raw provider text as a success. |
| `PROVIDER_ERROR` | Permanent provider failure or exhausted non-timeout transient failure. Show safe copy and record the typed error internally. |
| `TIMEOUT` | Request deadline expires or the last exhausted provider attempt fails with a timeout. Return a safe terminal state and ignore late results. |

Missing keys are validation failures. A measurement with an explicit unknown value is admissible only where the schema permits it and displays as unavailable. Never derive a serving size or a nutrient amount from absent evidence. Preserve user approval before logging a detected meal and avoid allergen-free guarantees. When ingredient identity or rules are insufficient to exclude an allergy, request clarification.

## Provider policy, retries and credits

- Build structured provider responses alongside the legacy adapters. Reuse existing transport code where the structured path can make exactly one attempt per invocation. Disable overlapping SDK retries where supported and keep legacy nested fallback loops outside this path. Use provider schema enforcement only on supported models. App-side validation is mandatory regardless of provider capability.
- Use a shared per-submission deadline and bounded attempt budgets. An initial proposal is at most three attempts per stage, reserving at most one for regeneration of empty/malformed output, with the whole submission capped by a configured deadline. For transient timeouts, connection failures, rate limits and eligible 5xx errors, use bounded exponential backoff with jitter. Honor a bounded Retry-After within the remaining time. Authentication, authorization, invalid requests and unsupported configuration fail immediately unless a distinct, explicitly supported capability selection applies. [LiteLLM exception mapping](https://docs.litellm.ai/docs/exception_mapping)
- Configure ordered, deduplicated allowlists by vision and text capability. Use fallback only for eligible failures and within the same time and attempt budgets. Require the destination to be approved for the same input type and privacy boundary. Preserve concise sanitized attempt details and make fallback choice observable without raw provider output.
- Enter billing once per accepted Gradio submission, before the retryable work as currently done in V1. Reuse one server-issued execution ID across model retries, fallback and regeneration. Keep billing out of adapters, retry loops and parsers. Within one in-process submission, prove exactly one deduction call even after retries. The legacy store cannot guarantee durable dedupe across independent browser resubmissions or worker restarts. Use a single durable idempotency key for those cases when the transaction ledger lands. Charging for failures remains an independent business policy.

## Compatibility and implementation plan

1. Record V1 parser, prompt and provider provenance using the immutable source candidate from the [baseline specification](../research/v1-baseline-spec.md). Preserve the historical configuration and legacy parser entry points for research. Keep exact prompt text in the original Git objects.
2. Add the structured schema package and versioned schema artifacts, a safe content extractor, and a single retry/fallback controller. Adapt food recognition, nutrition and recipe stages on the existing runner. Keep legacy response parsing available for research. Strict execution must produce an explicit outcome and may recover only through a new candidate response that validates against the exact contract.
3. Add a UI adapter that accepts only validated envelopes for the structured path and maps successful payloads to compatible recipe and nutrition views. Use typed outcome views for non-success states, preserve unknowns and valid zeros, and escape text before inserting it into HTML. Keep legacy compatibility entry points for permitted V1 replay. Stop any strict-path result from entering persistence unless validated for the destination.
4. Add unit and integration tests using mocked vision/text transport. Validate all six schema types and all eight outcomes. Exercise invalid versions, missing fields, blank content, malformed JSON, false no-food classification, unsupported coercions, numeric bounds, unknown versus zero, allergy ambiguity, HTML injection, and sanitized errors. Check bounded exponential backoff, permanent failures, Retry-After, configured fallback order, deadline exhaustion, no fallback on refusal, and a single billing call. Regression-check both Gradio workflows and V1 parser replay independently.
5. Report exact test commands and results, schema versions, tested provider capabilities, effective retry settings, UI compatibility and limitations. Keep provider-backed comparisons separate from ordinary mocked regression tests.

## Acceptance criteria

All six schema types are documented and covered by unit and integration tests. All eight outcomes render safely on the structured path. Failed validation cannot produce a rendered success or a stored result. Measurements preserve units and unknown values. Retries obey configured budgets and never reenter billing for one submission. Existing recipe and analysis journeys render through the compatibility adapter, V1 is reproducible from the preserved parser and ref, and meal recommendation support remains a schema contract in this slice. A new agent framework is unnecessary.
