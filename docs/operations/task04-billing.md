# Transactional credits | Isolated operations and release gates

This revision supports isolated testing only. Live keys, live sessions and live orders are rejected. No operator command reads dotenv. Keep the signing secret, DSNs, identity mappings, source snapshots and private reports outside the repository. Use [the approved design](../../specs/004-transactional-credits/spec.md) for the ER diagram and [the implementation plan](../../specs/004-transactional-credits/plan.md) for the sequence diagram and release decisions. The implementation details below supersede legacy JSON instructions for this branch.

## Isolated setup

Use an isolated working copy with the approved Python environment. Follow [Task 03 migration setup](../architecture/database-migrations.md) for the reviewed inventory, server-side marker, restricted identity login and direct migration owner. On the disposable target an administrator must additionally provision nutrition_fulfillment and nutrition_operator as distinct LOGIN roles with private, separate secrets, no memberships, no schema or database creation, no elevated attributes and no RLS bypass. Restrict default grants. The migration verifies these prerequisites. Keep operator and migrator credentials outside the web process. Back up and restore-test even staging data before an upgrade.

```powershell
python -m pip install -r requirements-migrations.txt
python -m database.migrate current --inventory "<approved-inventory.json>" --target "<test-target>"
python -m database.migrate upgrade --inventory "<approved-inventory.json>" --target "<test-target>"
python -m database.migrate current --inventory "<approved-inventory.json>" --target "<test-target>"
```

Expected head is 0002_billing. Keep the adjacent billing_ops.sql with the migration. The migration owner owns the guarded functions. Revoke its interactive access when unused. Verify the identity, fulfillment and operator accounts cannot directly write the ledger. Do not run financial downgrades. The SQLAlchemy runtime uses two connections per configured pool per process. Budget for both pools, operator tooling and the migration connection. TLS verify-full with a trusted root is mandatory outside loopback.

| Process | Required configuration |
|---|---|
| Web | APP_ISOLATED_MODE enabled, CLERK_PUBLISHABLE_KEY for test, CLERK_ISSUER, CLERK_AUTHORIZED_ORIGINS, CLERK_AUDIENCE as configured in Task 02, matching CREDIT_STATE_ISSUER, DATABASE_URL for nutrition_identity and a random stable CREDIT_DIGEST_SECRET of at least 32 bytes. Keep existing provider settings for the selected workflow. |
| Checkout and webhook in the test app | APP_PUBLIC_ORIGIN, STRIPE_SECRET_KEY restricted to test, STRIPE_TEST_ACCOUNT_ID, STRIPE_PRICE_PRO_ID, STRIPE_PRICE_TEAM_ID, STRIPE_PRODUCT_PRO_ID, STRIPE_PRODUCT_TEAM_ID, STRIPE_WEBHOOK_SECRET and FULFILLMENT_DATABASE_URL for nutrition_fulfillment on the same host, port and database. |
| Migration runner only | DATABASE_DIRECT_URL for nutrition_migrator. |
| Offline utility | BILLING_OPERATOR_URL for nutrition_operator on disposable IPv4 loopback and CREDIT_STATE_ISSUER for imports. |
| Stripe reconciliation | Same isolated Checkout configuration and loopback FULFILLMENT_DATABASE_URL. |

Do not reuse an existing JSON deployment with the new app. The web process never opens CREDIT_STATE_FILE. The Docker allowlist excludes operator utilities and revisions. Execute them from a reviewed source copy. Keep the historically tracked user_credits.json out of artifacts and have the data owner review its provenance separately.

## Transaction model

The private nutrition_billing schema has credit_accounts, ledger, reservations, orders, payment_events, fulfillments, import_runs, openings and session_claims. The last table unifies legacy suppression and purchased-session uniqueness. reconciliation is an aggregate operator view. RLS scopes application reads to a verified issuer and subject. SECURITY DEFINER routines use fixed search paths, restricted execution grants and the Task 03 identity mapping. Only trusted backend code may set identity context. A stolen backend login remains a security incident.

- One starter entry of +1 or an imported opening, including zero, initializes each account. Each use costs one. Pro adds five for USD 5, Team adds 25 for USD 20. No subscription renewal. The immutable ledger uses bigint deltas. An authorized operator can call database.billing_ops.adjust with an internal owner UUID, stable ticket UUID, signed nonzero delta and reason. Reference the original entry in the ticket. Never edit ledger rows.
- The account lock serializes balance changes. Available equals posted minus held. Reserve and capture commit separately. Capture returns execution authority once. A 60-second expiring lease and random fence prevent abandoned work from executing later. Recovery releases unspent holds only. Exceptions after capture retain the charge. Missing outcomes require human review. No automatic second kickoff after a lost response.
- POST /api/analyze and POST /create-checkout-session require a UUIDv4 Idempotency-Key header. Reuse it for the same intent. Changed inputs conflict. Browser IDs live in memory and clear on sign-out or page exit. After a reload, check status and balance before starting a new intent. Successful model results are not persisted. Keep digest keys stable during retries.
- One order UUID determines the Stripe key and metadata. The app refuses to recreate requests older than 23 hours. For ambiguous sessions, inspect the order in the restricted environment before retrying. The receiver verifies the original bytes, signature and account, then retrieves the Session with expanded lines. Only an exact, paid purchase settles. Event outcome, business claim, ledger and balance commit together. Retry transient 5xx. Duplicate deliveries return success without another grant. Early binding failures return 503 for up to 15 minutes, then enter reconciliation. No redirect or confirmation POST writes credits.

## Stripe test-mode rehearsal

Use a dedicated direct test account. Configure one-time fixed USD card Prices and verify Product associations. Disable promotions, adjustable quantities and tax changes. Grant the test key only the reads and Checkout creation it needs. Use the same trusted origin for Clerk and Checkout. Register checkout.session.completed at the public HTTPS test origin plus /api/stripe/webhook. For local forwarding use the Stripe CLI listener secret for that listener only. Keep body bytes intact, clocks synchronized, and request bodies and query strings out of logs. See [Stripe webhook setup](https://docs.stripe.com/webhooks) and [Checkout fulfillment](https://docs.stripe.com/checkout/fulfillment).

1. Sign in with two test identities. Confirm each receives one initial credit. Run a synthetic recipe and analysis, check balance refresh, a controlled 409 on exhaustion and no cross-user visibility.
2. Purchase each pack with a Stripe test payment method. Check the hosted session uses the matching price. Cancel one attempt and confirm no credit grant. Close the tab before a paid return and verify fulfillment still occurs.
3. Delay delivery and verify pending status at /payment-success. Deliver and resend the signed event. Verify one purchase, one ledger entry and the exact balance. A different signed-in user must see 404 when requesting the original status.
4. Compare the Checkout dashboard against every local order. Review unresolved links, mode/account mismatch, refunds and disputes manually. Automated refund, dispute and delayed-method processing remain disabled. Do not enable live billing from this revision.

## Recovery and reconciliation commands

Run the following only in approved isolated processes. Start python -m database.billing_ops recover --watch as a supervised operator process for an immediate sweep and a sweep every minute. It releases at most 100 expired holds per call. Repeat while batches fill. There is no embedded scheduler. Alert on nonzero drift, missing outcomes beyond expected runtime, aged pending orders, duplicate anomalies, suppressed or unmatched sessions, repeated 5xx and review backlogs. Stop writes on unexplained drift.

```powershell
python -m database.billing_ops recover
python -m database.billing_ops reconcile
python -m database.reconcile_payments
```

The last command paginates local orders against the configured test account. It cannot discover purchases absent from local orders. Cross-check Stripe's paginated export across the entire cutover window. After investigation and separate test-write authorization, adding --settle rechecks eligible pending orders and uses the same guarded settlement function with a distinct reconciliation reference. Unbound, invalid and review cases require investigation. Preserve the restricted audit trail. No automatic settlement for an unknown historic owner.

## Synthetic opening-balance rehearsal

Require an immutable external snapshot and approved issuer. Provision identity mappings through verified Clerk sessions first. Flat maps and wrapped users with processed_sessions are supported. A processed ID only prevents another grant. Live session IDs block this test utility. Dry-run output contains aggregate counts, a snapshot digest and one-based source positions for exceptions. Compare matched totals with the independently calculated source total. Resolve every invalid or unmatched position before proceeding.

```powershell
python -m database.billing_ops import --snapshot "<synthetic-file>"
python -m database.billing_ops import --snapshot "<synthetic-file>" --apply-digest "<reviewed-digest>"
python -m database.billing_ops reconcile
```

Apply only after separate approval. Claims are suppressed first, then each owner and opening audit commit atomically. Rerun the identical snapshot and issuer after interruption. Compare applied plus replay count to the expected user count. Existing account conflicts require review. No historical purchase rows are inferred. Keep the original snapshot, digest, approval, cutoff, totals and operator evidence in restricted storage.

## Future cutover and recovery

This is a release checklist, not authorization. The current test-only gates and tooling must be independently reviewed before any live implementation.

1. Confirm the deployed revision, all writers, legacy storage replicas, payment accounts, pending Sessions, identity evidence, recovery objectives and responsible release operator. Rehearse restoration. Freeze new Checkout, starter allocation, deduction, adjustment and confirmation. Drain workers. Fence every JSON writer and capture an encrypted final backup and timestamp.
2. Preserve deliveries in an approved durable queue or return retryable failures with a replay plan and complete payment export. Never acknowledge an unrecorded payment. Match every historic marker to provider evidence. Quarantine missing ownership and ambiguous payments. Paid without a marker does not prove the purchase remains uncredited.
3. Compare dry-run and final opening totals, zero-balance accounts, counts, suppression coverage, unresolved events and held amounts. Obtain billing and data sign-off. Start only the PostgreSQL writer. Replay pending payments through verified fulfillment, compare per-account ledger sums and provider totals, then reopen gradually with observation and alerting.
4. Before any new authoritative effect, a rollback requires the new writer fenced, proven snapshot parity and all intervening payments accounted for. Otherwise keep maintenance active, restore PostgreSQL to a reviewed recovery point and reconcile forward from audited operations and Stripe. Never reactivate a stale JSON copy. If post-backup AI spending cannot be recovered, pause and escalate to the data and billing owners.
