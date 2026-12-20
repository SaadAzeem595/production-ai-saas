# AI transport and error handling

Use this guide with the [contract reference](../architecture/ai-output-contracts.md) and [Task 04 isolated configuration](task04-billing.md). No paid requests are required for tests.

## Configuration

The authenticated web application still needs the existing test Clerk, PostgreSQL, issuer, isolated-mode and digest settings. Payment tests use the existing Stripe test configuration. No new billing credentials or database privileges are required. Set provider values in a trusted environment. Never log them.

| Variable | Meaning |
|---|---|
| LLM_PROVIDER | Text provider. Defaults to openrouter. |
| VISION_PROVIDER | Explicit vision provider, otherwise inherits LLM_PROVIDER. Set a compatible value for Groq text. |
| OPENROUTER_API_KEY, OPENROUTER_MODEL, OPENROUTER_VISION_MODEL | OpenRouter credentials and routes. Automatic router aliases are rejected. |
| GEMINI_API_KEY, GEMINI_MODEL | Gemini API credential and model. |
| GITHUB_API_KEY, GITHUB_BASE_URL | GitHub Models. Only the approved inference hosts are accepted. |
| IBM_WATSONX_APIKEY, IBM_WATSONX_PROJECT_ID, IBM_WATSONX_URL | Watsonx credentials, project and regional IBM service endpoint. |
| GROQ_API_KEY | Groq text only. No automatic vision provider switch. |
| OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_VISION_MODEL | Local loopback Ollama route. Redirects disabled. Unavailable on Vercel. |
| AI_APPROVED_TEXT_MODELS, AI_APPROVED_VISION_MODELS | Comma-separated provider:model pairs for reviewed custom primary routes, without spaces. A setting is a capability assertion by the operator. Validate region, modality and price before enabling. |
| AI_NATIVE_SCHEMA_MODELS | Comma-separated provider:model pairs explicitly confirmed to support this schema. Off by default. Uses JSON Schema through the adapter. Local validation is unconditional. |
| AI_TEXT_FALLBACK_MODEL, AI_VISION_FALLBACK_MODEL | Optional alternate model name in the same provider. Only the fixed capability list in src/providers.py is eligible. Blank disables switching. |
| AI_RESEARCH_MODE | Set true in controlled experiments to disable fallback. Also unset alternate settings and record retries. |
| AI_ALLOW_METERED_RETRIES | Off by default. Requires explicit cost approval. A primary hosted request can itself incur charges. Never enable paid access solely to run validation tests. |

See [observed defaults](../../specs/005-structured-outputs/assessment.md) for existing model IDs. Those defaults are source identifiers. Availability, price and actual schema support need field verification. Do not assume a configured name proves capabilities. The test transport is injected in tests. Setting Ollama alone does not turn an application request into a mock.

## Execution policy

1. Check route and credentials before spending. The existing workflow creates one execution budget for the entire intent. Maximum elapsed time is 90 seconds from controller construction. Each call gets up to 30 seconds or 20 for OpenRouter vision, clipped to the remaining time.
2. Limit each stage to three attempts including the first. Analysis has three total calls. Recipe has five total and reserves capacity for later required steps. Each request is bounded to 4,096 output tokens at the adapter. The controller requests zero LiteLLM retries and disables its fallback list and OpenRouter upstream fallback. Confirm actual SDK/gateway behavior in staging.
3. Retry connection errors, timeouts, 408, 429 and selected 5xx responses only on eligible routes. Extra requests are disabled by default for metered routes. Local Ollama and explicitly free OpenRouter models allow bounded retries. Apply full jitter with a 0.5 second exponential base capped at four seconds. Honor a valid Retry-After as a minimum. Delays beyond 15 seconds or remaining time stop the operation.
4. Permit one same-stage regeneration for empty or malformed candidates within the same limits. Do not send failed raw output back. A schema violation or unauthorized tool request stops immediately. No auth, region, hard quota, refusal or configuration fallback. At most one eligible alternate per operation. No recursive model routing.
5. A four-slot executor bounds simultaneous transports. A timed-out running thread may continue until the adapter exits. Its response is discarded and its slot remains occupied. No additional attempt is dispatched for that unfinished call. Monitor saturation and review worker cancellation before rollout.

## Diagnostics

An explicit upstream model_not_found, model_decommissioned or model_not_available code has the internal reason model_unavailable under invalid_request. An unqualified 404 remains invalid_request. Both are permanent for the current request. Verify model availability and regional access before changing configuration. Never retry an authentication or policy denial through an alternate.

When a primary is listed in AI_NATIVE_SCHEMA_MODELS, its fallback must also be listed for the same provider. Configuration fails before reservation on mismatch. Only mark routes after separate capability verification. The allowlist records operator intent and cannot prove remote support. Deadline checks include stage and final envelope validation. A timed-out operation after capture remains charged once.

Use trace to join ai_attempt and ai_terminal structured log records. Retain only allowlisted route metadata, stage, agent/tool, prompt and schema revisions, outcome, timing and known usage counts. Treat unknown resolved models, cost and cached tokens as missing. The terminal event reports the Task 04 execution result, not a refund decision. Compare unresolved operations with the restricted billing reconciliation view. Do not enable verbose SDK logging or retain HTTP bodies.

| Category | Operator response |
|---|---|
| configuration, authentication, permission, invalid_request, quota | Inspect the selected deployment, scoped credential, capability and regional access. No automatic route switch. |
| timeout, network, rate, unavailable, budget | Check latency, concurrent slots, remaining deadline, retry delay and upstream availability. Never automatically resubmit with a new credit key. |
| empty, malformed, protocol | Compare schema and prompt digests with approved synthetic fixtures. Inspect type and stage only. A tool-only reply is a recognized turn, but no free-form dispatch is authorized. |
| refusal | Stop execution. Never route around a safety decision. |
| internal failure or missing terminal record | Trace the server event and settlement. Pause the affected route if there is unexplained drift, leaked data or repeated unknown outcomes. |

## Manual checks before release

Verify on an isolated deployment with approved synthetic fixtures and a mock gateway. Test a valid analysis, a recipe with and without filtering, no food, uncertainty, missing nutrition, incompatible constraints, timeout and a duplicated operation key. Check both formats, HTML escaping, badges, no stale result after logout, owner isolation and one committed debit per captured intent. Confirm invalid inputs do not charge. Exercise a compatible fallback only on an authorized route. Inspect redacted metadata and compare network call counts with configured limits.

Obtain separate approval for hosted or paid trials. Test real model schema support and cost controls before opting in. If a route fails, disable it or return to the secured Task 04-compatible application after review. Keep PostgreSQL authoritative. Never restore JSON billing or expose V1 as an application fallback.


## Admission and settlement recovery

The application leases provider capacity before reservation. Busy admission returns HTTP 503 without charge. A lease covers successive workflow attempts and is released only once the last submitted future has completed. Requests with an expired execution deadline before capture release the hold. Capture remains the start of billable execution.

The terminal status returned by the ledger must match the intended status. A conflict or lost acknowledgement after capture returns a safe 503 and emits ai_reconciliation with a trace and expected outcome. The response deliberately omits X-AI-Terminal so the browser retains the same intent. Inspect the owner-scoped reservation and ledger using authorized reconciliation procedures. A duplicate request with the same intent must not re-run the workflow. Never mint a replacement operation ID or issue a compensating debit to resolve ambiguity. A missing acknowledgement can follow a successful commit.

Provider reply normalization rejects explicit errors and incomplete states, unknown finish reasons, and contradictory parsed and raw payloads. Refusal signals take precedence over parsed data. Ollama tool turns without IDs receive turn-local identifiers for normalization only. No workflow grants model-directed execution.
