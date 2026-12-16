# Proposed V2 architecture

Keep FastAPI as the authority at the application boundary. Gradio remains the initial client through a server-verified bridge. An eventual PWA uses the same authenticated application services. Proposed routes and entities below describe contracts to implement and test.

```mermaid
flowchart LR
    Browser["Gradio or later PWA"] --> Clerk["Clerk sign-in"]
    Browser --> API["FastAPI and verified Gradio bridge"]
    API --> Clerk
    API --> Ledger["Supabase PostgreSQL"]
    API --> Stripe["Stripe Checkout"]
    Stripe --> Webhook["FastAPI signed webhook"]
    Webhook --> Ledger
    API --> Runner["Existing workflow runner"]
    Runner --> Model["Approved vision and text providers"]
    Runner --> Validation["Versioned output validation"]
    Validation --> API
```

## Identity and API contracts

- Verify Clerk session credentials at the HTTP or Gradio boundary. Use the verified Clerk issuer and subject as the account identity. Scope reads and writes to that identity. Use same-origin session transport for the initial UI, with origin/CSRF safeguards on cookie-authenticated mutations. Cross-origin bearer transport requires an approved origin and a separate integration check. See [ADR 0002](adr/0002-authentication-authorization.md).
- Keep authenticated credits and history reads for the adapted UI, with a versioned API contract for new clients. Use POST for Checkout and analysis creation, with caller-generated idempotency keys scoped to the account and action. Reuse of a key with a different request returns a conflict. Any analysis status/result read uses the same ownership rule. Decide synchronous versus durable background execution through the runtime spike.
- Keep public sign-in and minimal health routes. The payment return route can land a signed-out customer on a generic status page, then require a verified owner for session-specific information. The webhook has an independent signature-based trust boundary.

## Data and transaction design

| Proposed entity | Purpose and invariants |
| --- | --- |
| Accounts and balances | Unique verified identity mapping. Lock or atomically update the account's balance projection on mutations. Available balance cannot be negative and must match the ledger. A unique grant marker protects starter credits and records eligibility for imported users. |
| Credit ledger | Append-only, integer credit deltas with reason, operation reference and timestamps. Unique action/reference constraints cover opening, grant, reserve and release. Corrections append compensating entries. Persist the entry and any balance projection update in the same transaction. |
| Analysis requests | Unique account and request key, request fingerprint, workflow and version, owned status, and completion evidence. Persist validated result or a durable result reference with settlement, subject to approved retention. |
| Orders and Stripe events | Store the trusted account and offer snapshot before contacting Stripe, then link the external Checkout Session. Uniqueness covers order fulfillment and Stripe event and session identifiers scoped to the configured Stripe account and mode. Keep minimal auditable fields and quarantine conflicts. |
| Legacy import audit | Source snapshot digest, import version, opening-balance evidence and migrated processed-session markers, with exception records. Reconcile by account and total. |

Reserve a credit in the transaction that creates an eligible analysis request. Run the model outside that transaction. Under the proposed charging policy, a usable, schema-valid result finalizes the reservation, and failure or no-result releases it once. Use a lease or equivalent claim to prevent duplicate workers from publishing results. Recovery uses the durable terminal state to settle or release expired reservations and rejects writes from superseded workers. Retries after an ambiguous response read the existing operation and never start a second spend for that key.

## Billing and AI integration

- The server maps the selected pack to an approved catalog and builds redirect URLs from configured trusted origins. Link Checkout to the previously persisted order and use a stable Stripe idempotency key while retrying creation. Reconcile uncertain creation before opening another session.
- Verify the webhook signature before decoding for business logic and check Stripe mode/account, order/session linkage, paid state, currency, offer, quantities and amount against the order. If delivery precedes local session linkage, recover through verified order/session evidence or retry. Commit the event outcome, fulfillment record, account projection and grant together before acknowledging a successful grant. The return view reads local status. See [ADR 0003](adr/0003-credit-and-payment-migration.md).
- Adapt the existing `crew().kickoff()` sequence behind an application service. Use private per-request upload storage, route only approved inputs to provider calls, and separate provider-specific structured output transport from the canonical server-validated contract. See [ADR 0004](adr/0004-agent-orchestration.md) and [ADR 0005](adr/0005-structured-ai-outputs.md).

## Runtime

Use a pinned image and explicit entry point. Isolate staging identities, secrets, database and payments. Monitor sanitized request IDs, latency, schema outcomes, credit discrepancies, stuck reservations, and webhook age. Use readiness and revision recovery as described in [ADR 0007](adr/0007-azure-deployment.md), with one write authority during migration and rollback.
