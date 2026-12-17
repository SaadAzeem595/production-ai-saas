# Task 04 | Transactional credits and Stripe

Approved for isolated development. See [implementation evidence](handoff.md). Start with [observed behavior](assessment.md), then review the [implementation plan](plan.md), [work breakdown](tasks.md) and [acceptance gates](acceptance-criteria.md). No authorization for execution is implied.

Scope follows docs/product/PRD.md, roadmap M2/M3, docs/architecture/adr/0001 through 0008, the Task 02 and 03 specifications, docs/security/threat-model.md and docs/architecture/migration-strategy.md. ADR 0003 is proposed. Retain Gradio, Clerk, CrewAI, both workflows, current packs, starter and spend timing. No new payment methods, subscription features, provider changes, live billing or deployment.

## Authority and lifecycle

```mermaid
flowchart LR
 Browser --> ClerkBridge[FastAPI verified Clerk routes]
 ClerkBridge --> IdentityRepository --> CreditService
 CreditService --> PG[(Private PostgreSQL)]
 ClerkBridge --> Runner --> CreditService
 Runner --> CrewAI
 ClerkBridge --> Orders --> PG
 Orders --> Stripe
 Stripe --> SignedWebhook --> Fulfillment --> PG
 Operator --> Reconciliation --> PG
```

- Use the existing SQLAlchemy session factory. Factor a session-scoped identity binding and lookup from IdentityRepository so owner policy is applied on every transaction, including pooled connections. Provision only from verified sessions. Use the internal UUID thereafter. An unknown read returns zero without creating an account. Grant once on initialization, first spend or first fulfilled purchase under the same account lock. Never initialize an imported account again.
- Authenticated service methods expose available balance, initialization, reserve, capture, release and bounded cursor history scoped to the principal. Only trusted execution code settles holds. Separate fulfillment and operator interfaces handle purchase grants and signed-off adjustments. Never accept amounts, owners or settlement commands from a browser. Require exact bounded integers, explicit reasons, typed references and stable keys. Reject conflicting replays with 409. Map dependency failures to sanitized 503 and conceal foreign resources with 404.
- Keep the secured bridge, strict body and origin validation, rate limits, image limits and private temporary paths. Use a required UUID Idempotency-Key header for analysis and Checkout. ui/secure_browser.js generates one per explicit intent, disables double submission and retains the same key through retries and uncertain responses. Scope pending references to session and owner, clear on sign-out and never cache images or dietary text. Bind requests to a versioned keyed digest of normalized inputs or plan. Reject missing keys and changed inputs. A new deliberate request has a new key.
- POST /api/payment-return/confirm becomes an authenticated read-only status lookup with the existing body shape. ui/success.html strips the query, polls with bounded backoff respecting limits and offers manual refresh. Show pending, fulfilled, failed or review without prompting a second payment. Keep GET /api/payment-history owner-filtered from local orders with explicit fulfillment state and pagination. Separate legacy history with verified provenance where available. Refresh both balance badges after payment and all AI outcomes. Render untrusted data as text. Never infer success from a redirect or Stripe listing.

## Private schema proposal

```mermaid
erDiagram
 USERS ||--o| CREDIT_ACCOUNTS : owns
 CREDIT_ACCOUNTS ||--o{ LEDGER : projects
 CREDIT_ACCOUNTS ||--o{ RESERVATIONS : holds
 RESERVATIONS ||--o| LEDGER : captures
 USERS ||--o{ ORDERS : places
 ORDERS ||--o| FULFILLMENTS : settles
 PAYMENT_EVENTS }o--o| ORDERS : references
 FULFILLMENTS ||--|| LEDGER : grants
 IMPORT_RUNS ||--o{ OPENINGS : audits
 CREDIT_ACCOUNTS ||--o| OPENINGS : initializes
 IMPORT_RUNS ||--o{ LEGACY_SESSIONS : suppresses
```

Add a private nutrition_billing schema after 0001_identity. Use UUID primary keys unless a natural key is specified, timestamptz audit fields, restrictive foreign keys, non-null required fields and checked state transitions. No cascading financial deletion.

| Relation | Required constraints and evidence |
|---|---|
| credit_accounts | user_id PK/FK to nutrition_identity.users, initialized origin starter or import, bigint posted and held with 0 ≤ held ≤ posted. Available equals posted minus held. |
| ledger | Unique transaction UUID and unique account, kind and operation key tuple. Signed bigint delta, source, reason, actor or service, reference and timestamp. Starter +1, purchase positive, use −1, opening nonnegative including explicit zero, adjustment nonzero with operator and ticket. Single initialization per account across starter and opening via partial uniqueness. No edits. |
| reservations | Unique owner and request UUID, workflow, digest and key version, cost fixed at one, state, lease expiry, fence, unique capture entry, execution outcome. Index active expiry. Keep terminal keys. |
| orders | Owner, request key unique per owner, immutable plan version, test account/mode, Product, Price, cents, currency, quantity, credits, order UUID, nullable unique scoped session ID, state. Permit only the two approved combinations. |
| payment_events | Unique account/mode/event ID, event type, scoped session reference, optional order, receipt time and outcome code. No raw payload. |
| fulfillments | Unique order, unique account/mode/session and unique ledger reference. Also uniquely constrain scoped PaymentIntent when present. Composite references enforce matching owner, order and entry. |
| import_runs, openings, legacy_sessions | Run digest, issuer, source version, operator, cutoff and totals. One opening per user across all runs linked to entry and source digest. Unique scoped legacy session suppression with evidence status. Preserve unresolved references in restricted review storage. |

## Database security and invariants

Use READ COMMITTED. Insert absent accounts with conflict handling, then lock the winning row in a separate statement. Lock order first for payments, account then reservation for use. Serialize the scoped session claim across suppression and fulfillment using a shared unique session registry with mutually exclusive legacy and fulfilled states. Freeze imports before normal writes. Resolve collisions by comparing immutable fields, never by silently accepting a conflict.

Expose narrowly scoped procedures for mutations. Insert ledger and update projection in the same transaction with a guarded balance check. A hold changes held only. Check posted against sum of ledger deltas and held against active reservations during reconciliation. Block writes on drift. Corrections append compensating entries referencing the original, with no negative result or consumption of held funds.

Revoke PUBLIC, anon, authenticated and direct runtime table DML, TRUNCATE and default function execution. Restrict reads with RLS and transaction-local issuer/subject. Use non-login function owners with minimal grants, fixed safe search_path, qualified names and no dynamic SQL. Test owner-policy bypass explicitly. Keep nutrition_migrator offline. Separate execution privileges and credentials for user operations, signed fulfillment, recovery and operator import/adjustment. No arbitrary grant capability on the identity login. Reuse Database for restricted connections. Isolate webhook credentials from browser-serving workers at release. Transaction-local settings rely on trusted backend code and are not proof against compromised server credentials.
