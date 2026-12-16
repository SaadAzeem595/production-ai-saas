# Task 02 — Work breakdown

**Status** Approved implementation complete for isolated verification. A1 and A6 still require hosted Clerk and Stripe test-mode browser evidence. A7 documents the rollback procedure for rehearsal. [Verification record](../../docs/security/authentication.md#verification-evidence)

| ID | Work after approval | Dependencies and exit evidence |
| --- | --- | --- |
| A1 | Inventory the resolved Gradio routes and observe Clerk transport in isolated browsers. Select request/queue or authenticated bridge design and document the runtime. | Backend and security reviewers confirm issuer and origins, ownership and expiry at every private ingress and egress, and signed-out public access. |
| A2 | Add shared verifier, principal, origin policy and sanitized errors. Add approved configuration placeholders. | A1. Synthetic signed sessions and mocked JWKS cover claims, rotation, outages and denied requests. |
| A3 | Protect credit initialization, read and spend. Make balance GET read-only, preserve existing IDs and zero balances, and isolate app-state fixtures. | A2. Denied requests touch no state and valid accounts remain isolated. |
| A4 | Secure the Gradio upload and analysis path, queue/file/result access and browser sign-in/expiry behavior. Remove DOM identity sync and use private working files. | A1–A3. Both workflows run through the real public UI entry point under verified identity; no alternate callback path performs work. |
| A5 | Replace legacy Checkout with POST, update all purchase controls and history, and make return GET informational. Implement the isolated test-mode confirmation only within the reviewed gating design. | A2–A3. Strict server catalog, verified owner, preserved URLs, sanitized history, and a documented release block for legacy and live fulfillment. |
| A6 | Add current-app security tests, then run them alongside frozen V1 regression tests. Rehearse the isolated browser journeys and configured rate limits. | A2–A5. Record exact versions, commands, actual outcomes and gaps. |
| A7 | Update implemented security and configuration documentation, capture residual risks and rollback evidence, and submit for review without committing or deploying. | A6. Security owns auth/queue review, billing owns catalog and payment reconciliation, release owns environment and rollback, and product owns journey parity. |

## Test suites

Keep `tests/regression` on the frozen V1 source. Reuse the generated image, temporary storage and mocked transport patterns in a separate current-app suite, proposed at `tests/security`. Ensure both suites run by documented commands or explicit CI collection. The frozen tests intentionally characterize the legacy contracts, including caller IDs, GET Checkout, grants on return and spending before AI execution. Current-app tests assert the secured contracts. No ordinary test contacts external Clerk, Stripe or model services. [Regression testing guide](../../docs/testing/regression-testing.md) · [Acceptance coverage](acceptance-criteria.md)
