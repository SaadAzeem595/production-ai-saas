# V2 roadmap

Milestones are dependency ordered. Work on the ledger and output contracts can proceed in parallel after the baseline is recorded. Contracts can also be developed independently of the authorization integration.

| Milestone | Dependencies | Exit evidence |
| --- | --- | --- |
| M0. Freeze V1 and design evaluation | Repository audit | Candidate commit and artifact inventory, approved fixture protocol, isolated V1 smoke run and recorded dependency/provider availability. |
| M1. Verify identity and bridge Gradio | M0 | Protected routes and callbacks share the verifier; cross-user and session-expiry checks pass. Browser parity is recorded for the bridge. |
| M2. Build ledger and import rehearsal | M0; M1 for user-facing integration | Disposable PostgreSQL integration proves transaction invariants, starter grant uniqueness, and exact synthetic opening-balance and processed-session reconciliation on repeat import. |
| M3. Integrate Stripe | M1, M2 | Test mode verifies Checkout creation, signed fulfillment, safe return and history, delayed or duplicate delivery, and replay/reconciliation drill. |
| M4. Enforce versioned AI outputs | M0; M1 and M2 for billable integration | Both workflow contracts pass offline and browser tests. Build and provider settings are recorded and paired V1/V2 evaluation results are reviewed. |
| M5. Stage and validate release | M1–M4 | Azure staging evidence includes reproducible image, readiness, multi-replica trials, data rehearsal, observability, and signed rollback and go/no-go review. Production release has separate authorization. |
| M6. Pilot PWA | Stable API contracts from M1–M4 and M5 validation | Approved device and accessibility matrix passes, auth and billing parity holds, private data stays out of caches, and Gradio fallback is exercised. |

## Testing strategy

| Layer | Cases and pass conditions |
| --- | --- |
| Unit and contract | Fake Clerk verifier/JWKS and fixture tokens exercise expiry, time skew, claims, algorithm and key rotation. Verify catalog and output rules for required/unknown fields, non-finite or invalid numbers, units, enums, incompatible versions, and sanitized error responses. |
| PostgreSQL integration | Use real isolated PostgreSQL, separate connections and multiple workers. Race concurrent first-use grants, distinct and repeated spends of the final credit, payment grants, and settlement. Inject failure around commits and recovery. Verify idempotency, nonnegative available balances, and matching account and ledger totals. Test old and new JSON shapes with repeatable imports and redacted discrepancy reports. |
| Stripe test mode | Verify signed events over the original body, invalid signatures, wrong mode/account/catalog/owner linkage, unpaid events, duplicates by event and session, delayed success, database outage, retry after commit, redirect without prior delivery, and matching owner-scoped paginated history. |
| Browser and auth | Exercise sign-in/out, session expiry and queued work, direct Gradio callbacks/uploads, both image workflows and examples, hostile rendered text, two users submitting different images concurrently, balance, history, Checkout and return. Cover mobile widths and keyboard navigation. |
| Research | Run offline parser fixtures first. Compare paired real-model trials with approved inputs under controlled configurations. Report correctness and failure modes separately from parseability, latency and cost. |
| Release and recovery | Smoke test immutable images and readiness in staging. Exercise replica restarts, provider and database failure, callback/polling through ingress, migrations, backup restore, payment replay and revision rollback. Record thresholds and evidence before sign-off. |

## Definition of Done

- Requirement acceptance and named milestone gates pass, and review records link to test, compatibility and rollback evidence.
- Threat model and ADRs reflect the implemented boundaries. Secrets, user records and private research inputs stay out of fixtures, logs, and release artifacts. Blocking risks have an owner and resolution before release.
- Financial invariants and migration reconciliation have zero unexplained discrepancies. Operators can pause writes, recover, and replay safely.
- The V1 artifact manifest, fixtures and paired evaluation results are reproducible or explicitly report limitations. Open decisions with release impact are resolved and approved.
- For release, obtain product, security and operations sign-off on staging results, data checkpoint, service thresholds, smoke tests, and recovery drill. Planned implementation work remains subject to these gates.
