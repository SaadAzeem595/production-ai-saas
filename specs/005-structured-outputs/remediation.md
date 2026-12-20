# Task 05 remediation and merge review

## Reviewed snapshot

Working tree on feature/structured-outputs at 76ce1295d110507a2c0147f657ad3c41623ffa39, compared with develop at 35db18dda7f18ab15eccdda69f97e0f0d1a0bc2f. The diff includes Tasks 01 through 05. Compare against d018abf to isolate Task 05. The [prior offline report](follow-up.md) predates this review.

The candidate includes 55 changed implementation and test paths relative to develop. Its SHA-256 fingerprint is 4e582b0f6404401639e45b52a4973432bd54ae5c57a94e6e2760f4554b2c3311. For reproducibility, take the tracked diff paths under app.py, src, tests, evaluation, ui, credits_manager.py, database and requirements.txt, plus tests/structured/test_execution_lifecycle.py. Deduplicate and sort by path. Hash the concatenation of each UTF-8 relative path, a zero byte and the binary SHA-256 of that file with CRLF normalized to LF. This is an implementation fingerprint, not a Git revision or a release artifact.

## Findings and disposition

| Review item | Implemented control | Residual risk |
|---|---|---|
| H-01 and M-01 | Portion and reference-basis checks, conservative energy and mass limits, core nutrient aliases excluded from micronutrients. See [contract rules](../../docs/architecture/ai-output-contracts.md). | Provisional limits need product and nutrition review. Plausible but wrong estimates cannot be detected reliably without grounding. |
| H-02 and M-02 | Reject explicit errors, unknown terminal states and contradictory parsed results. Preserve refusal priority over parsed content. Recognize ID-less direct Ollama calls with local correlation only. | Provider-specific formats require approved fixtures before expanding the allowlist. No stage executes generated tool calls. |
| H-03 | Cross-check explicit dietary exclusions and recognized ingredient families. Reject common undeclared ingredients and conflicting recipe instructions. Clarify unresolved decisions. | Finite English rules cannot certify dietary compliance. Label checks remain required. |
| H-04 | Compare the ledger acknowledgement with the expected terminal status. Return a safe unconfirmed result and log a reconciliation event on mismatch or lost acknowledgement. | Reconciliation remains an operator action. A captured failure retains its debit under Task 04 policy. |
| M-03 | Reserve execution capacity before spending and retain it through any unfinished future. | A blocked SDK worker can still reduce available capacity. |
| M-05 | Count intercepted HTTP sends through real LiteLLM OpenRouter dispatch for synthetic 429, 503 and read timeout. Each adapter invocation makes one send. | Other provider SDKs have adapter-level coverage. No live cost or latency data was collected. |

## Final verification

The complete disposable PostgreSQL run passed all 278 Python tests in 487.29 seconds. Zero failed and zero skipped. Both Node simulated browser tests passed. JavaScript syntax, Ruff on changed Python files and Git whitespace checks passed. The committed-acknowledgement loss case produced one provider invocation and one debit after duplicate submission. These are fixture results. No hosted browser or real-model performance claim follows from them.

**Merge decision** ? the tested working tree passes the automated remediation gates. Do not merge the current remote HEAD as the reviewed fixes and new tests are absent. Recheck the eventual authorized commit against this fingerprint and obtain the remaining domain and browser sign-offs.

## Verification method

The user requested complete PostgreSQL verification. Tests use the repository disposable loopback cluster, temporary databases, synthetic identities and synthetic credits. No production connections, paid calls or deployment. The SDK test uses a mocked tokenizer and intercepts HTTP dispatch with network access blocked. Its first run blocked a tokenizer asset fetch. That run reported 271 passes and one failure. The test now isolates tokenizer initialization without replacing LiteLLM completion or retry logic.

Run from the repository root using the baseline Python environment.

```powershell
venv\baseline\Scripts\python.exe -m pytest -q --disable-warnings --postgres-bin=venv/task03-postgres/package/native/bin -p no:cacheprovider --tb=line --show-capture=no -rs tests/structured tests/security tests/database tests/regression
node --check ui/secure_browser.js
node --test tests/security/test_browser.cjs
git diff --check
```

The bridge tests query reservations and usage ledger rows after retry, fallback, validation failure, refusal, timeout, no-food and duplicate requests. A second test discards a successful terminal acknowledgement after commit and repeats the same operation ID. It checks the HTTP status, provider count and debit independently. The offline worker test holds a timed-out future and verifies that the slot becomes available only on completion.

## Reconciliation and review boundaries

All follow-up edits remain outside HEAD. Include the changes to app.py, src/contracts.py, src/crew.py, src/execution.py, src/providers.py, src/tools.py, evaluation/structured.py, tests/security/test_structured.py, tests/structured/test_contracts.py, tests/structured/test_providers.py and the new tests/structured/test_execution_lifecycle.py in the reviewed candidate. Include the architecture, operations and research documentation and all Task 05 review records. Leave the pre-existing unrelated text file out. No commit, push or branch change is part of this review.

The final review checks both the working tree against develop and the narrower Task 05 delta. The V1 configuration, regression fixtures, source loader and application dependencies are unchanged from Task 04. No new orchestration, storage or billing authority was added. Remaining follow-ups include richer Accept negotiation, full request and settlement time budgets, immutable route snapshots, broader claim detection, complete event-sequence validation, and default test discovery. Hosted browser validation, real model evaluation and domain-owner review remain separate gates. See [manual checks](follow-up.md#configuration-and-manual-checks).
