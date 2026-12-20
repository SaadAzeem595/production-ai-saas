# Task 05 | Implementation and verification

Local feature/structured-outputs fast-forwarded from 35db18d to the existing d018abf prerequisite without a new commit. This does not merge PR #2 into develop. All Task 05 edits remain local. No production, Stripe, schema migration, paid evaluation, push or deployment action was performed for this work. Automated tests ran migrations only on disposable localhost PostgreSQL.

## Changes

- src/contracts.py contains strict response and candidate models. evaluation/runners/export_contracts.py writes [the schema bundle](../../docs/architecture/schemas/ai/2.0/contracts.json). The test compares regenerated and recorded schemas.
- src/crew.py and src/tools.py keep the original direct workflow roles, validate the intermediate steps and remove legacy free-form fallback from active execution. The former optional CrewAI import and its global cache-helper patch are no longer required for the direct runner. Native typed result properties are supported. No native CrewAI agent graph or additional validation model is constructed.
- src/providers.py and src/execution.py handle route configuration, request adapters, normalization, refusal, timeouts, controlled attempts, prompt revisions and redacted events. .env.example adds opt-in settings. evaluation/structured.py aggregates sanitized observations.
- app.py, ui/structured.py and ui/secure_browser.js provide the protected versioned API, default HTML cards, terminal charge messages and known-failure intent handling. Task 04 credit and Stripe code and database schema were not changed.
- tests/structured/test_contracts.py, tests/structured/test_providers.py and tests/security/test_structured.py add coverage. tests/security/conftest.py, test_bridge.py and test_browser.cjs adapt the current bridge harness. Original V1 regression tests and source object were left unchanged.

## Evidence

Final run on the Windows Python 3.11 baseline environment with isolated PostgreSQL 17.12 and synthetic provider responses. Use the explicit tests argument because repository pytest.ini defaults to the regression directory.

```powershell
venv\baseline\Scripts\python.exe -m pytest --postgres-bin=venv/task03-postgres/package/native/bin -q --disable-warnings --tb=short tests
node --test tests/security/test_browser.cjs
node --check ui/secure_browser.js
venv\baseline\Scripts\python.exe -m evaluation.runners.export_contracts
git diff --check
```

| Gate | Result |
|---|---|
| Combined Python run | 232 passed in 268.16 seconds, exit 0. Collection comprised 38 database, 37 V1 regression, 73 security and 84 structured tests. |
| Browser script tests | 2 passed. Node simulated Clerk, fetch and DOM events. These were not hosted browser journeys. |
| Validation | Tested strict wire shapes, missing versus zero, negative and nonfinite values, unknown versions, portions, recipe fields, unsafe content, ambiguity, exclusions and prompt separation. |
| Reliability | Tested typed responses, null/blank, valid tool-only turns, refusal, SDK options, errors, retry limits, alternate route, research mode, late replies, blocked workers and deadline exhaustion. |
| Transactional integration | Authenticated bridge tests exercised actual PostgreSQL with mocked providers. Retry, alternate, timeout, malformed answer, no food and refusal left the original one-credit account at zero. Duplicate submissions returned 409 with unchanged provider call count. Invalid image and route preflight left the starter available. Existing contention and rollback tests passed. |
| Static checks | Ruff checks on new Python modules, runner, adapters, structured tests and app passed. JavaScript syntax and tracked Git whitespace checks passed. |

Before application edits, both Node tests failed against Task 04. The test browser lacked crypto.randomUUID and assumed confirmation began on a click. It now exercises the UUID implementation and automatic read-only status request plus manual retry after sign-in. Two new reliability tests initially used an inconsistent workflow stage and a finite fake-clock iterator. Corrected both and added an explicit stage guard. No failures remain in the executed suites.

## Intentional differences and residual risks

- Strict execution rejects prose, invalid fragments and fabricated defaults even where older output appeared usable. Real-provider success rate is unmeasured. CLI probes in scratch using the old helpers are outside the supported bridge. The YAML and frozen research configurations remain intact.
- The JSON representation is opt-in. Authentication, ingress and financial errors retain the protected bridge format. Trusted server code retains ownership of tools. No model-directed tool dispatch is enabled.
- Allergy-related requests can result in clarification. Ingredient name checks and English phrase guards do not establish clinical correctness, address every language or detect all hidden allergens. No grounded calorie engine is included.
- Deadline enforcement prevents accepting late replies. It cannot force a third-party SDK thread to terminate. Route capability, provider-internal retry suppression, actual costs, cache savings and provider retention need approved staging checks. Missing cost evidence remains null. No paid or hosted model calls were made.
- The prior financial policy is unchanged. A captured failure remains charged. Review stale captures using the existing operator runbook. No raw answer persistence or cross-user cache was added.
- Remaining work is a controlled hosted capability and browser rehearsal under data-owner and cost approval. Verify [operations](../../docs/operations/llm-error-handling.md), [contracts](../../docs/architecture/ai-output-contracts.md) and [research](../../docs/research/prompt-versioning.md) before release. Roll back only to a reviewed secured application and keep the PostgreSQL ledger authoritative.
