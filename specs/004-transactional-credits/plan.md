# Task 04 | Proposed implementation and operating plan

Planning only. All commands and configuration below are future procedures. See [schema and permissions](spec.md).

## 1. Database rollout

Use an isolated copy at the approved Task 03 base. Extend database/migrations/versions with an additive 0002 revision following 0001_identity. Review database/migrate.py role checks, inventory, server marker, revision allowlists and bootstrap templates. Extend database/settings.py and database/session.py lifespan for approved role-specific pools, TLS verification, statement/lock timeouts and total capacity. Never route application traffic through DATABASE_DIRECT_URL.

Follow docs/architecture/database-migrations.md. After explicit write approval on disposable PostgreSQL, install requirements-migrations.txt in the isolated environment. Use python -m database.migrate current with --inventory and --target for the approved disposable target, then upgrade and current with identical flags. Check revision, role denials, RLS, constraints, index coverage and restore rehearsal. Test a failed revision rolls back. Keep financial data through forward fixes. Never downgrade populated tables destructively.

## 2. AI lifecycle

1. Keep submit_analysis validation and require_current_session immediately before spending. Resolve server cost from the two allowed workflows. Lock the account and check for an existing operation before testing funds. Return its existing state on identical retry. Persist a declined outcome for insufficient funds, return 409 and require a fresh intent after top-up.
2. Reserve one available credit and commit a short lease using database time. Only the winning worker receives the execution fence. Recheck authorization if admission was delayed. A pre-dispatch cancellation, expiry or validation failure releases a live hold exactly once. Release never credits posted funds.
3. At the existing deduct_credit boundary, atomically change reserved to captured, decrease held and posted by one and append the use entry. Require the matching fence and unexpired lease. Only the caller receiving a fresh committed transition may invoke CrewAI. No open transaction during external calls. Provider retries stay inside this attempt.
4. Record success, timeout, cancellation, exception, empty or malformed output separately. Validate the existing renderer contract and escape output. Preserve the debit on all post-capture failures including a crash before kickoff. This is the existing economic risk. Returning credits for unusable results requires separate product, billing and security approval. A later authorized correction is a new entry.
5. A bounded periodic recovery job and startup sweep select expired holds, then lock account and recheck state, fence and expiry before release. Race losers do nothing. Review stale captured attempts as outcome unknown. Never rerun or release a captured job automatically. Use bounded timeouts, conditional outcome updates and alert on backlog. An ambiguous commit is resolved by key on a fresh connection before any retry.
6. Return in-progress or terminal status for duplicates without starting another job. Preserve the original synchronous result to the winning caller. A lost response may leave only status available. Result persistence needs privacy approval. A disconnected browser cannot establish that provider execution stopped.

## 3. Checkout and webhook

```mermaid
sequenceDiagram
 participant B as Browser
 participant A as FastAPI
 participant D as PostgreSQL
 participant S as Stripe test
 B->>A: Verified POST plan and intent key
 A->>D: Commit owned order and offer snapshot
 A->>S: Create Session with stable order key
 S-->>A: Session ID and URL
 A->>D: Bind unique Session and commit
 A-->>B: Hosted URL
 S->>A: Signed Checkout event
 A->>S: Retrieve canonical Session and lines
 A->>D: Commit event, fulfillment, ledger and balance
 A-->>S: Acknowledge after commit
 B->>A: Owner status lookup on return or later
 A->>D: Read local order
```

- Adapt Checkout.create to verify test account and fixed Price plus configured Product before snapshotting. Persist server-selected metadata including opaque order reference, source version and plan. Bind the verified owner via the order. Keep existing redirects, one card line and quantity one. No promotions, adjustable quantity, tax changes or client-defined redirects. Validate returned URL by exact HTTPS origin.
- Persist the Stripe creation key and exact request parameters before the network call. Concurrent callers reuse one order. Retry uncertain creation with identical parameters inside Stripe's key retention window. Beyond the safe window or after a cached failure, reconcile by order reference before issuing another session. Never blindly replace an ambiguous purchase. See [Stripe idempotency](https://docs.stripe.com/api/idempotent_requests).
- Register POST /api/stripe/webhook before the Gradio mount. Review app.py security_headers and public_gradio_shell routing. Exempt only this endpoint from Clerk/browser-origin checks. Use api_security.limited_body on original bytes before any JSON parsing, reject oversized requests, missing or invalid signatures and stale timestamps using stripe.Webhook.construct_event with the endpoint secret and normal tolerance. Keep clocks synchronized. No body or signature logging. See [Stripe webhooks](https://docs.stripe.com/webhooks).
- Accept checkout.session.completed for current card payments. Require test mode, expected direct-account endpoint and verified API account, reject unexpected Connect context. Fetch canonical session and complete line set outside the transaction. Check the bound session, owner reference, order metadata, source, mode payment, complete and paid, exact Product, Price, USD totals, quantity and entitlement against the immutable order. Do not depend on today's active catalog for older orders.
- Under one transaction insert event key, lock order, check scoped suppression and business uniqueness, lock/init account, append purchase, update balance, insert fulfillment and finalize event and order. Only acknowledge after commit. On event conflict inspect the committed outcome. A different event for a settled order records duplicate without grant. Never downgrade a settled order. Rollback leaves no successful event marker. A concurrent loser must reread the winner.
- Invalid signatures return 400, oversized bodies 413. Ignore unrelated verified types with 2xx. Persist verified unpaid, unmatched or mismatched outcomes for review before 2xx. Return 5xx for transient Stripe/database failures or linkage still in progress. Bound automatic linkage retries and escalate unresolved orders to durable review. Workers reconcile pending orders independently of browser returns through the same guarded settlement routine with distinct audit references. Never fabricate Stripe event IDs.
- Delayed methods remain disabled. Before enabling them add async_payment_succeeded through the same paid checks and async_payment_failed as non-granting status only. Reconcile missed or reordered changes against Stripe. No invoice.paid, renewals or automatic refund/dispute clawbacks. Billing reviews exceptions manually under a future approved policy. A disputed spent balance must never go negative. See [Stripe Checkout fulfillment](https://docs.stripe.com/checkout/fulfillment).

## 4. Manual Stripe setup after approval

1. Billing owner confirms a dedicated test account, a test Clerk instance, the two one-time USD Prices and their Products, exact pack values and no unapproved discounts or taxes. Verify the test key can read the account, Prices, Sessions and lines and create Sessions. No live keys.
2. Configure existing STRIPE_SECRET_KEY, STRIPE_TEST_ACCOUNT_ID, STRIPE_PRICE_PRO_ID, STRIPE_PRICE_TEAM_ID and APP_PUBLIC_ORIGIN externally. Propose STRIPE_PRODUCT_PRO_ID, STRIPE_PRODUCT_TEAM_ID and STRIPE_WEBHOOK_SECRET placeholders in .env.example. Keep signing and API credentials separate. Replace the isolated JSON filename prerequisite with an explicit isolated PostgreSQL readiness gate while retaining test issuer, key and account checks.
3. Register an HTTPS test event destination for the exact webhook path and completed event, pin a compatible event API version and store its signing secret only in the receiver. For local tests use Stripe CLI forwarding with its own signing secret. Verify raw-body preservation, redacted ingress logs including query strings and secret rotation before enabling.
4. Complete a real test-mode Checkout for each pack, close the browser before return, verify one grant, resend delivery and compare order, ledger and balance. Exercise cancellation, pending status and another owner's denial. Synthetic generic CLI events cannot prove order binding.

## 5. Legacy import, cutover and recovery

- Build an offline utility with default dry-run, explicit apply authorization and no dotenv fallback. Require an explicit immutable snapshot, verified issuer, account/mode inventory and approved mapping. Do not read the repository's tracked user_credits.json as a fixture. Review exclusion from build artifacts and separately resolve tracked-data exposure.
- Strictly parse UTF-8, reject duplicate keys, mixed or ambiguous shapes, missing fields, booleans, fractions, negatives, overflow, malformed sessions and duplicate mappings. Accept flat or wrapped records as documented in [assessment](assessment.md). Never default missing input to empty. Match by verified issuer and subject, never email. Quarantine unknown issuers, unmatched users and uncertain owners. Report counts, sums, suppressed IDs by count, duplicates, discrepancies and pseudonymous review references. Keep raw evidence restricted.
- Dry-run uses read-only access and writes no rows. Apply only a reviewed manifest with unchanged digest. Record operator, cutoff and source fingerprint. Commit each opening, initialization marker and audit row together, including zero. Restart by unique user marker, compare original evidence and skip identical effects. Reject changed snapshots for initialized accounts. Resume marker batches independently. No fabricated purchase history.
- Suppress every legacy processed session before enabling grants. A marker is evidence of possible prior credit only. Match all pages of Stripe Sessions and payments across the cutoff window, including open, expired, paid, refunded and disputed cases. Compare verified owner, account, mode, amount, lines and settlement against markers and orders. Quarantine unresolved overlaps. Paid without marker is not proof of missing credit. Require documented billing review of prior grant and ownership before an audited manual resolution under the same unique session claim.
- Prefer a maintenance window. Inventory all instances, scheduled jobs, direct file writers and outstanding sessions. Rehearse backup and restore. Disable Checkout, initialization, spend and confirmation across old replicas, drain workers, fence old storage writes and take the final encrypted snapshot with digest and cutoff. Preserve signed deliveries through a durable restricted inbox or retryable failure plus Stripe delivery replay and full API reconciliation. Do not acknowledge unpersisted work. Track sessions created before freeze that settle later.
- Compare dry-run and applied user counts and sums, zero accounts, suppression coverage, unmatched records, per-account projections and pending payment queues. Require zero unexplained differences and signed disposition of exceptions. Activate only PostgreSQL writers, replay pending events, verify balances and history, then reopen traffic gradually. No dual writes or automatic JSON fallback on outage.
- Before any new authoritative effect, rollback only after proving snapshot parity, fencing PostgreSQL and accounting for intervening payments with a secured writer. Otherwise stay in maintenance and recover forward from PostgreSQL backup/PITR plus replay and ledger reconciliation. Never restore a stale JSON file. Require data and operations owners to establish restore targets, alert thresholds and observation period before cutover.
