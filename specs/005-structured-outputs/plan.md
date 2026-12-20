# Task 05 | Implementation plan for review

Approved plan retained for traceability. See [implementation status](handoff.md). See [assessment](assessment.md) and [contract proposal](spec.md).

## 1. Integrate prerequisites first

Confirm PR #2 status and obtain an approved base containing Tasks 01–04. Synchronize the feature branch only when authorized. Recheck app.py, credits_manager.py, database migrations, evaluation exports, UI tests and dependency versions against that actual base. Preserve unrelated working files. Record source, harness and resolved dependencies. Reproduce the prior isolated test suite before behavior changes. Do not copy selected payment files into the older branch.

## 2. Establish validation boundaries

Keep BaseNourishBotCrew.crew, both kickoff methods, the four tool roles and existing transports. The local baseline CrewAI Task definition in crewai/task.py exposes output_pydantic and output_json. Neither is invoked by the direct runner. Use explicit Pydantic validation in both kickoff paths and tools. Where a real Task is constructed in a supported path, choose one native output mechanism, then revalidate locally. Verify against [CrewAI tasks](https://docs.crewai.com/en/concepts/tasks) and [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/). Never introduce a conversion agent or hidden model repair call.

Propose src/contracts.py, src/providers.py and a small src/execution.py for shared deadline and metadata. Keep provider-specific requests in src/tools.py where they can make one bounded call. Extract only enough to avoid circular imports and duplicate policy. Keep top-level Python modules compatible with the Task 04 Docker allowlist and evaluation/baseline_source.py. Review packaged files before any release.

Tool argument models are closed and stage-specific. Vision accepts a request-bound internal image reference resolved by the server. Never accept a model-supplied URL, path, encoded payload or replacement image. Cleanup consumes validated detections. Filtering consumes allowed IDs and normalized constraints. Recipe generation consumes compliant items only. Unknown names, extra arguments, invalid references and unexpected calls fail before dispatch. No execution authority for generated shell, network, SQL, credential or payment operations. Keep path resolution and image transformation outside model control.

## 3. Normalize provider responses

Validate text and vision configurations independently before reserving. Check required credentials by presence only, explicit provider and model allowlists, approved endpoint, modality, supported output mode, tool support, privacy, region and cost policy. Refuse incomplete or incompatible routes before charge. Do not route by the existence of another provider key. Keep per-model capability evidence with adapter version. No assumption that names ending in free are available or safe.

Check transport and typed errors before content. For both object and dictionary responses inspect finish reason, safety block and explicit refusal before alternatives. Reject truncated output. Accept recognized structured candidates or supported text parts only. Never promote reasoning tokens, stringify an unknown object or execute a function name as content. Parse all call IDs, names and typed arguments with exact bounds. A valid calls-only turn is an intermediate result. Only a declared stage may dispatch it. The current workflows do not request arbitrary tools. An unexpected call yields a protocol violation with no dispatch. Mixed calls and text require an explicitly supported mode. A refusal always wins. Missing message, empty choices, null or whitespace with no valid alternative yield invalid output. Do not infer no-food from provider failures.

Use schema-native generation for a tested compatible provider/model. If references or nested unions are unsupported, request a compact JSON candidate with the same semantics and validate locally. Do not downgrade validation, silently strip fields or send a second model request just to change API formats.

## 4. Reliability policy

Proposed initial test settings, subject to cost and infrastructure review. Measure elapsed time with a monotonic clock. Share one operation context across both transports, stages and any approved fallback. Limit each provider request to the smaller of 30 seconds or remaining time, retaining 20 seconds for OpenRouter vision. Set a 90-second overall deadline including backoff and validation. Reserve time for recording the terminal outcome. Cap analysis at three calls and recipe at five including all steps. Keep a maximum of three attempts per stage including the first, one regeneration and one fallback within those limits. Preserve capacity for required later stages. Disable SDK, proxy and CrewAI nested retries where controllable. Reject configurations whose actual call count cannot be bounded. Enforce a transport deadline and discard late replies. Test blocking transports and worker cleanup because cancelling an await alone may leave a running thread.

| Observation | Category and decision |
|---|---|
| DNS/connect reset, transient timeout, 408, 429, 500/502/503/504 | Retry within budgets. Respect provider delay and stop on exhaustion. Distinguish rate limit, timeout and outage. |
| Missing credentials, 401/403, regional restriction, invalid request, unsupported parameter, missing model, hard quota | Fail closed. No credential switching or fallback. Map to sanitized provider error. |
| Explicit refusal, safety or moderation finish | Terminal refusal even if text or calls coexist. No repair or fallback. |
| Empty answer, malformed or truncated JSON | At most one new candidate on the same approved route if allowed by cost policy. Keep the same request and schema. Never feed raw invalid output back. |
| Unsafe tool call, incompatible unit, contradictory allergy result, unknown version | Reject immediately. Clarify allergy ambiguity without claiming safety. No blind regeneration. |
| Explicit no food, uncertain label or no dietary match | Terminal product outcome. Do not try another model to force success. |

Use full jitter from zero to min(4 seconds, 0.5 seconds × 2^retry_index). Parse Retry-After delta seconds or HTTP date. The valid provider delay is a minimum. If it exceeds remaining time or the proposed 15-second waiting budget, terminate without an early retry. Check budget before every wait and dispatch. Document typed mappings against [LiteLLM exceptions](https://docs.litellm.ai/docs/exception_mapping). No generic catch-and-continue.

Default fallback off. Permit at most one explicitly ordered, distinct, capability-tested alternate for transient failure, only if the user-approved processing boundary, modality, region, cost ceiling, prompt and schema are preserved. Never use auto routing or unapproved paid calls. Reject cycles. Do not forward images to text routes. Unknown cost or privacy eligibility disables additional attempts. Controlled research fixes the route and disables fallback unless the protocol studies it. Record requested and actual route separately when exposed.

## 5. Prompt versioning and caching

Preserve all V1 source by Git object. Catalog inline templates by stage, exact source revision and digest. Version changed V2 instructions independently for recognition, dietary filtering, analysis and recipes. Keep deterministic cleanup prompt-free. Derive output requirements from the canonical schema. Put stable system and schema content first and pass restrictions, labels, images and tool results as separate bounded data. Reject attempts to change tools, price, schema, origin or policy. Do not place raw prompts or private material in logs, specifications or fixtures. Record prompt ID, revision and digest in manifests. Check any new packaging location against .dockerignore.

Provider-native prefix reuse and application response caching have different privacy and correctness properties. Do not add a global answer cache, Redis, explicit cache writes or changes to the CrewAI cache hook in this slice. No measured case for additional storage exists.

| Provider | Evidence and planned decision |
|---|---|
| OpenRouter | [Provider-specific caching](https://openrouter.ai/docs/guides/best-practices/prompt-caching) varies by routed model and upstream. Verify actual route and supported usage fields. No guaranteed hit for configured candidates. |
| Gemini | [Gemini context caching](https://ai.google.dev/gemini-api/docs/caching) documents implicit reuse and model-specific behavior. Check the configured Flash endpoint, minimum size and usage fields. Do not provision stored contexts. |
| Groq | [Groq prompt caching](https://console.groq.com/docs/prompt-caching) describes automatic prefix reuse. Verify the selected deployment and usage breakdown before counting savings. |
| GitHub Models, Watsonx, Ollama | No proven reusable cache contract for the repository adapters. Treat support, retention, token savings and hit status as unknown until independently verified. A local loaded model is not evidence of a prefix hit. |

Before allowing any explicit reuse, verify provider retention, tenant isolation and cost. Only static nonpersonal instructions could be eligible. Partition identifiers by environment, provider, actual model revision, modality, prompt digest and schema. Never include authentication, payments, personal images or preferences. Do not assume implicit caching can be switched off. Require an approved provider for sensitive inputs. Compare cold and warm approved cases with identical prefixes, cached input tokens, eligible input tokens, actual billing and latency. Unknown equals unobserved, not zero.

## 6. API, credit and security integration

Preserve POST /api/analyze, exact existing request fields, Idempotency-Key, origin checks, upload and worker limits, current-session checks and the existing JSON html or error response by default. Propose explicit Accept application/vnd.nutrition-coach.ai.v2+json for the new envelope. Reject unsupported requested versions before spending. Keep no-store and vary by Accept. Test default clients separately. For legacy clients continue 200 with escaped HTML for valid informational results and existing error shape/status for failed execution. Do not send the new error status map silently. No public bypass through Gradio callbacks or schema selection.

Replace the post-capture shape check in analyze_food with the validated result adapter. The orchestrator alone owns terminal state. Pass the same owner-bound intent through retry, fallback and tool execution. Exclude billing methods from provider and model code. Preserve lease, fence, capture-before-execution and final Credits.operate semantics. Never hold SQL transactions during networks or waits. On ambiguous settlement consult recorded state and never start another kickoff. Keep outcomes in the [mapping table](spec.md) separate from the ledger projection.

Map typed results to the existing cards in ui/__init__.py. Show estimates, units, serving basis, unknown fields and safe warnings. Avoid fallback dish names or portions in strict mode. Escape each label, ingredient, instruction and warning for its context. Use textContent for messages and only trusted server templates for HTML. Avoid logging exceptions containing raw parameters, validation inputs or content. Use the threat model T6 and cross-user tests. Keep legacy prose recovery in isolated V1 replay only.

## 7. Evidence and rollout

Use existing Python logging and aggregate counters. Emit opaque trace, pseudonymous operation link, workflow, stage or tool, runner, allowlisted provider and model, prompt and schema IDs, elapsed time, attempts, fallback, validation outcome, error code, available token counts, cost source and settlement. Exclude raw operation headers, account IDs, prompts, payloads, images, paths, stack traces and reasoning. Store no AI result by default.

Extend evaluation/scoring.py and offline runners without changing A. Use paired fixture hashes, fixed declared model settings, dates, sample counts, repeated trials and failure denominators. Record rate of schema-valid candidates and failed validations per candidate, usable results per admitted request, explicit expected empty outcomes separately, recovery per initially transient failure, mean/p50/p95 elapsed time by workflow, retry and fallback incidence per request, tokens and cost per attempted and usable result with coverage. Use null for absent telemetry and empty denominators. Compare nutrition values only with approved reference labels on matching serving bases. Report unit failures and missingness separately. Keep mocked, replay and authorized live observation reports separate. Require independent authorization for provider-backed evaluation.

Roll out first in an isolated copy with mocked transport and disposable PostgreSQL. Roll back to a secured Task 04-compatible revision or pause analysis on failure. Never roll back the ledger or expose the V1 application. No deployment in this task.
