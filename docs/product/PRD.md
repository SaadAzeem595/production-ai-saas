# AI Nutrition Coach 2.0 product requirements

V2 is a Final Year Project upgrade of the existing image-based nutrition coach. Signed-in users upload a meal or fridge photo, get recipe suggestions or nutrition estimates, and buy analysis credits. Researchers need a reproducible V1 comparison and evidence linking measured changes to specific interventions. Operators need an auditable payment and credit trail and a rehearsed recovery path.

## Requirements and acceptance

| ID | Requirement | Acceptance criteria |
| --- | --- | --- |
| P1 | Retain Clerk and verify identity on the server. | Signed-out or invalid sessions cannot access protected functions. Two test users cannot read or spend each other's credits, see each other's payment history or results, or attribute a purchase to each other. Direct and queued Gradio submissions enforce the same rule. |
| P2 | Store credit activity in PostgreSQL. | Each account receives at most one eligible starter grant. One remaining credit permits at most one concurrent billable request. Retries of the same logical request converge on the same outcome. Ledger and balance reconcile, including interrupted requests and approved reversals. |
| P3 | Fulfill verified Stripe purchases exactly once per paid Checkout Session. | The server chooses the offer and binds it to the verified user. Signed valid payment events grant the expected amount without a browser return. Duplicate, concurrent, and reordered deliveries produce one grant. Unpaid, unrelated, or mismatched events produce zero grants. Account history reflects reconciled purchases. |
| P4 | Return a versioned output for both workflows. | Valid results satisfy the declared schema and domain rules. Empty or non-food images, no dietary match, provider refusals, and malformed responses reach defined outcomes. Invalid payloads cannot reach the UI as successful results. Estimates use explicit units and avoid clinical certainty or allergen guarantees. |
| P5 | Preserve Gradio journeys during migration. | Users can sign in and out, select an example or upload a photo, choose either workflow, enter dietary preferences, see results, check balance/history, purchase credits, and return from Checkout. Browser checks cover mobile and desktop widths. The authenticated replacements for insecure interfaces ship with their callers. |
| P6 | Preserve the V1 baseline and measure V2. | A second evaluator can reproduce fixture selection, run configuration and scoring against the frozen source. The report includes denominators, failure counts, uncertainty, and versions for both systems. |
| P7 | Validate V2 for a separate Azure Container Apps release. | Isolated staging passes the release gates, state reconciliation and rollback drills. Live traffic moves only after explicit sign-off. |
| P8 | Plan a responsive PWA as a later milestone. | Before adoption, the PWA passes journey parity, responsive and accessibility checks, session handling, and tests that prevent caching sensitive data. Gradio remains available through the parity gate. |

## Commercial and compatibility scope

- Preserve the current one-time pack behavior while the catalog is confirmed. `app.py:create_checkout_session` lists Pro at USD 5 for five credits and Team at USD 20 for 25. The current starter grant is one credit and a submission costs one credit. Imported accounts carry forward their opening balance without receiving another starter grant.
- Proposed charging policy is one credit per successful, usable result with no net charge for technical failure or no-result states. The roadmap and ledger design use this proposal pending approval. Existing V1 deducted before execution, so communicate the behavior change and validate it with users.
- Preserve verified legacy balances and purchase history to the extent supported by reconciled records. Show a controlled pending or support state for unresolved transactions. Keep existing public links usable where safe, including a read-only payment return path.
- Subscriptions, organization billing, clinical advice, and orchestration replacement are outside the core V2 scope. The current Team SKU represents a credit pack.

The [roadmap](roadmap.md) owns validation and dependency sequencing. The [decision register](../architecture/migration-strategy.md#open-decisions) owns unsettled business and release details.
