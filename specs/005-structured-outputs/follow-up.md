# Task 05 implementation and verification

Historical snapshot. The [remediation review](remediation.md) supersedes this report, including the database verification status.

Branch `feature/structured-outputs`, working tree based on `76ce129`. The [approved assessment](review-plan.md) includes the execution diagram, model defaults, schema inventory, twelve outcomes, HTTP statuses and settlement table. This record supersedes the earlier handoff for the follow-up only. **Offline checks passed. Integration sign-off remains open.**

## Delivered

| Files | Change |
|---|---|
| `src/contracts.py`, `src/tools.py` | Reject non-finite nested arguments, including exponent overflow. Validate restriction types and revalidate vision and text tool returns before consumption. |
| `src/execution.py`, `src/providers.py` | Bind stage to schema before dispatch, reject malformed or mixed tool turns, preserve native enforcement across configured alternates, distinguish explicit unavailable-model codes and check time after validation. |
| `app.py` | Enforce deadline after final envelope validation and classify post-capture INVALID_INPUT as invalid output. Existing session, authorization, payment and ledger logic remains in place. |
| `evaluation/structured.py` | Join ordered, matching execution events using an allowlist and compute reported cache-hit rate and cached input share. |
| `tests/structured/test_contracts.py`, `tests/structured/test_providers.py`, new `tests/structured/test_execution_lifecycle.py` | Add adversarial inputs, fake clocks, Retry-After, fallback, metric coverage and isolated credit-call checks. |
| `tests/security/test_structured.py` | Add trace, attempt-count, terminal accounting and impossible-outcome assertions for the disposable PostgreSQL bridge. These tests still need execution. |
| `spec.md`, new `review-plan.md` and this record | Record approved scope, implementation and remaining gates. Updated [operations](../../docs/operations/llm-error-handling.md) and [prompt research](../../docs/research/prompt-versioning.md). |

### Preserved interfaces

The [ai.v2.0 Pydantic definitions](../../src/contracts.py) and [exported bundle](../../docs/architecture/schemas/ai/2.0/contracts.json) remain wire compatible. Bundle SHA-256 is `bdf32839fe48e9e469ebf15d93c74ea924141d7f065e5dcc9781f0374ef78dd9`. Recognition uses FoodRecognitionResult, analysis uses AnalysisCandidate with nullable NutritionAnalysisResult, dietary decisions use DietaryConstraintResult over IngredientExtractionResult indices, and generation uses RecipeResult. AIResponseEnvelope binds a workflow and operation to an outcome. StageResult, AgentExecutionMetadata and ProviderError remain internal. Null confidence and missing nutrients carry uncertainty. Numeric plausibility cannot establish nutritional accuracy or allergy safety.

The verified bridge reserves, rechecks the session and captures once before the existing direct kickoff. All attempts share the same operation and trace. A failed session recheck releases the hold. Preflight failures cost zero. Executed partial results, refusals, validation failures and timeouts each retain the one capture. No transaction spans model execution. No auto-refund, second orchestrator, new SDK, alternate UI, global cache or prompt rewrite was added.

Keep recognition, diet, recipe and analysis prompts at 2.0 with the stable system/schema digest. Dynamic data remains separate. The runner accepts only its assigned schema, never dispatches provider-suggested tools, and returns escaped cards or negotiated JSON. Preserve one retry owner, at most three attempts per stage, five per recipe or three per analysis, 20 seconds for OpenRouter vision and 30 elsewhere within 90 seconds. Respect jitter and Retry-After. Never route around refusals. Running SDK threads may outlive the caller. One eligible same-provider alternate may be configured. Research mode disables it.

## Verification

Windows baseline environment, synthetic inputs and mocked providers. Commands below are relative to the repository root using `venv\baseline\Scripts\python.exe` for Python.

| Check | Actual result |
|---|---|
| Initial structured suite | 84 passed. Seven added cases failed before fixes and passed after. |
| `python -m pytest tests/structured -q` | 101 passed in 21.22 s. Includes schema export parity, both workflow families, provider normalization, retry and fallback, malicious inputs, redacted metrics and offline lifecycle. |
| `python -m pytest tests -q --disable-warnings --tb=no -rs` | 250 collected, 159 passed, 91 skipped, zero failed in 70.28 s. Includes the structured suite. Skips require the opt-in PostgreSQL cluster. |
| `python -m evaluation.runners.replay --output <temporary-report-path>` | Exit 0 on frozen V1. No live performance or comparative quality claim. |
| `node --test tests/security/test_browser.cjs` | Two simulated DOM tests passed. |
| `node --check ui/secure_browser.js`, Ruff on changed Python files and Git whitespace check | Passed. |

No regression observed in executed tests. The credit spy confirms the call sequence for retries, alternate execution, invalid output and session expiry. It cannot prove ledger isolation. AGENTS.md requires explicit database-write authorization. No database was initialized for this review. After authorization run `python -m pytest tests --postgres-bin=venv/task03-postgres/package/native/bin -q` using only the disposable fixture. Verify auth, payment, ledger contention, recovery, no held transaction during provider waits, duplicate operation fences, one usage entry and matching terminal events. Treat any gap as an open release gate.

## Configuration and manual checks

No new required variables. Retain existing Clerk and database configuration per [authentication](../../docs/security/authentication.md) and [billing](../../docs/operations/task04-billing.md). Select routes via LLM_PROVIDER and VISION_PROVIDER. Remote routes require their respective OPENROUTER_API_KEY, GEMINI_API_KEY, GITHUB_API_KEY, GROQ_API_KEY or IBM_WATSONX_APIKEY. Local Ollama uses OLLAMA_HOST without an API key. Tests supply synthetic settings. Never use real credentials in the fixture.

Optional controls include AI_APPROVED_TEXT_MODELS, AI_APPROVED_VISION_MODELS, AI_NATIVE_SCHEMA_MODELS, AI_TEXT_FALLBACK_MODEL, AI_VISION_FALLBACK_MODEL, AI_RESEARCH_MODE and AI_ALLOW_METERED_RETRIES. Keep metered extras disabled. Allowlisting cannot prove hosted capabilities. No cache savings, latency improvement or cost estimate was established.

1. In an authorized isolated environment, use a mock gateway, synthetic Clerk identities and disposable balances. Check signed-out denial and expired sessions.
2. Upload synthetic fixtures for analysis and recipe with and without restrictions. Check partial data, known zero, estimate labels, ambiguity, no food and unresolved restrictions in both cards and negotiated JSON.
3. Simulate refusal, malformed data, rate limit, timeout and hostile HTML. Confirm safe messages, no active markup and correct charge disclosure. Verify an incompatible native alternate fails before spend.
4. Replay the same operation ID, race duplicate submissions and simulate a lost terminal acknowledgement. Reconcile the ledger, trace and provider count. Confirm no cross-owner access or late result after logout.
5. Record browser evidence and review paired V1/V2 fixtures before M4 sign-off. The next roadmap milestone is M5 staging validation, subject to separate approval. No deployment, paid evaluation, commit or push occurred.
