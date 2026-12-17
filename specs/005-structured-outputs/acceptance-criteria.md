# Task 05 | Proposed acceptance gates

See [actual verification evidence and remaining manual gates](handoff.md). This is the approved test matrix. Earlier Task 04 results and V1 replay are not Task 05 test results.

| Gate | Required evidence |
|---|---|
| Base and schema | Verify Task 04 symbols and original Git object. Freeze schemas and reject unknown versions, extra/missing fields, duplicate keys, malformed JSON, coercions, excessive lengths, depth or counts and unsupported unions. Exercise each of the twelve outcomes and inconsistent payload/outcome combinations. |
| Recognition and diet | Validate multiple foods, candidate labels, uncertain portion, genuinely unavailable confidence, explicit no food, non-food, empty fridge, no dietary match and ambiguous allergies. Prevent unrecognized ingredients, excluded substitutions, invalid source IDs and false no-food from refusal or null content. Confirm early exits skip generation. |
| Nutrition | Test known zero versus explicit unknown, negatives, NaN/infinity, booleans, invalid units, mixed serving bases, missing portion, vitamins/minerals, contradictory missing lists, invalid provenance and partial results. Require estimate labels. Review accuracy separately against approved references. |
| Recipe | Reject empty ingredients, missing or unordered steps, invalid time/serving counts, invented ingredients and unsupported estimates. Preserve compliant recipes and unknown optional amounts. |
| Provider protocol | Mock each supported adapter and object/dictionary shape. Cover null response, empty choices, missing message, blank text, null with valid calls, multiple calls, mixed content, refusal plus calls, reasoning-only, truncation, malformed arrays, invalid arguments and wrong modality. Assert no unauthorized tool execution. |
| Reliability | Fake monotonic time, sleep and jitter. Cover transient connection failure, 408, 429, Retry-After date and seconds, 5xx, timeout, invalid key, 403 region, model unavailable, hard quota, successful recovery, exhausted budgets, slow or late reply, cancellation and nested client retries. Assert exact network counts and deadline. No fallback around refusals or authorization failures. |
| Fallback and caching | Exercise enabled compatible fallback, disabled research fallback, text-only rejection for image input, loops and disallowed destinations. Check identical intent, preserved privacy, actual route metadata, unsupported cache metrics left null and no global response reuse. |
| Security | Synthetic instruction injection in restrictions, image-derived text and tool results cannot change authority, billing or tools. Reject model URLs and filesystem paths. Escape HTML, attribute and script payloads. Confirm no raw sensitive values in errors, logs or metadata. Retest authentication, ownership and private Gradio route denial. |
| Settlement | On real disposable PostgreSQL prove one capture and one use entry across retries, regeneration, fallback, partial results, refusal, timeout, invalid output and duplicate requests. Check no debit on invalid preflight, one pre-capture release, no post-capture release, expiry fencing, two workers, ambiguous commits and zero ledger drift. Confirm no database session held while a mock blocks. |
| UI and compatibility | Verify protected default POST shape and opt-in media type separately, unsupported versions before spend, no raw recovery in strict mode, safe cards, 409 insufficiency, retry guidance and both balances. Exercise existing browser, recipe, analysis, auth and payment regressions. |
| Research | Reproduce frozen A separately. Test metrics for empty datasets, mixed errors, timing percentiles, retries, missing usage, cached tokens and absent costs. Archive redacted manifests with fixture hashes and separate mocked versus provider-backed evidence. |

## Future isolated verification

After the implementation base is integrated, run the commands in the Task 01, Task 02 and Task 04 runbooks with synthetic configuration. Proposed new tests live under tests/structured/. The full command must include the PostgreSQL option or important checks can skip.

```powershell
python -m pytest tests/structured -q
python -m pytest tests --postgres-bin "<disposable-postgres-bin>" -q
python -m evaluation.runners.replay --help
node --check ui/secure_browser.js
git diff --check
```

Use the confirmed replay arguments in docs/research/v1-baseline.md and the browser setup in docs/security/authentication.md. Run tests/security/test_browser.cjs with its documented prerequisites. Capture collected, passed, failed and skipped counts, dependency lock, runner, schema hash, retry settings and actual route capabilities. Stop on missing critical coverage, cross-user leakage, duplicate charges, safety bypass, invalid success rendering or V1 drift. No live provider access is necessary for the automated gates.
