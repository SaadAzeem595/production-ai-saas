# Task 04 | Isolated implementation handoff

Branch feature/transactional-credits from 9135829. Review the [operating guide](../../docs/operations/task04-billing.md) for migration commands, credentials by process, Stripe setup, manual tests and recovery. The [assessment](assessment.md) records the pre-change application. The [design](spec.md) and [plan](plan.md) preserve the approved decisions. No production configuration, data, cutover or delivery is part of this work.

## Implementation inventory

| Area | Paths and behavior |
|---|---|
| Persistence | database/migrations/versions/0002_billing.py and billing_ops.sql create private financial tables, constraints, role permissions, settlement functions and an operator view. database/session.py owns restricted pools and cleanup. SQL functions are the mutation boundary. There is no second ORM or JSON writer. |
| Application | credits_manager.py implements PostgreSQL-only owner reads, starter, history and fenced use. app.py applies the lifecycle to both workflows, replaces the confirmation grant and routes verified events. checkout.py owns test catalog checks, stable order creation, canonical retrieval and settlement. |
| Browser | ui/secure_browser.js handles operation IDs, retries, balance and order history. ui/success.html polls status with a manual refresh. The existing Clerk shell, payment dashboard and redirects remain. |
| Operations | database/billing_ops.py provides dry-run, resumable opening import, restricted adjustment, reconciliation and expired-hold recovery. database/reconcile_payments.py checks local orders against Stripe test data. .env.example lists configuration names only for new secrets. |
| Tests | tests/database/conftest.py moved to tests/conftest.py to share disposable PostgreSQL with security tests. tests/database/test_postgres.py tracks the new head. tests/database/test_billing.py exercises transactions, processes and imports. tests/security/conftest.py, test_auth.py, test_bridge.py and test_checkout.py exercise the secured application. V1 regression sources are unchanged. |

## Reproduction

Python 3.11.15, SQLAlchemy 2.0.59, psycopg 3.3.4, Alembic 1.20.1, Stripe SDK 17.1.0 and PostgreSQL 17.12. Use the fixture option or PostgreSQL-dependent tests skip. No external PostgreSQL target or Stripe API needed.

```powershell
venv\baseline\Scripts\python.exe -m pytest --postgres-bin=venv/task03-postgres/package/native/bin -q --disable-warnings --tb=short tests
node --check ui/secure_browser.js
git diff --check
```

## Acceptance evidence

Final combined run passed all 138 tests in 264.58 seconds, including clean cluster shutdown. The collection comprised 38 database, 37 regression and 63 security tests. Exit status was zero. Ruff checks on changed application, service and test modules, Git whitespace checks and local documentation links passed. This evidence covers isolated implementation only.

- The independent-process last-credit race yielded exactly one capture. Eight concurrent first-use calls returned one available starter and eight distinct spends produced one winning reservation. Repeated capture, release, expiry and rollback preserved the projected balance and held amount.
- Eight concurrent settlements with two event IDs produced one grant, one duplicate purchase and six duplicate events after rollback injection. Eight signed HTTP Team deliveries, including replay of an early event, produced 26 credits including the starter. Pro produced six including the starter. The Stripe SDK verified signatures using synthetic secrets. Test responses for outbound Stripe calls were mocked.
- The synthetic opening dry run reported two users, seven total credits, one session and zero ledger entries before apply. Missing mappings were reported by position. Interrupted apply left one committed opening. Restart applied one and replayed one. A further replay skipped both. Reconciliation drift was zero and the imported zero account received no starter. Conflicting snapshots and legacy session overlap were blocked.
- Node syntax checks covered both scripts. A simulated DOM and fetch check observed pending then fulfilled, removal of the URL query, request-key reuse after network failure and rotation for the next intent.
- Earlier full runs exposed a test-client lifespan race and a disposable cluster shutdown error. The harness now uses one lifespan and independent request headers, resolves the executable directory before source isolation and allows a longer clean shutdown.

## Remaining gates

1. Verify the full hosted Clerk and Stripe journeys with authorized nonproduction resources, including two owners, cancellation, delayed delivery, resend and provider-side exports. No remote account was used. Browser tests above are simulated.
2. Review the privileged migration owner, function grants, RLS and production process separation. The isolated app hosts the receiver alongside the web API using separate logins. The operator owns recovery and must run it independently. Drift is reported and requires an operational pause. The aggregate view does not automatically disable spending.
3. Preserve early charging. A crash after capture can leave a charge without a delivered result. Review unfinished operations. The browser loses its in-memory retry key on reload and a new key is a new intent. No stored AI response, automatic refund or dispute clawback. Provider timeout handling depends on the existing runner. The UI shows the latest 50 local orders. Legacy transactions cannot be reconstructed from balance snapshots.
4. Rehearse complete cutover and point-in-time recovery with the release owner. Live mode and live imports are intentionally unsupported. Local reconciliation cannot discover unlinked payments outside the local order table. Billing must compare provider exports, outstanding Sessions and legacy markers before enabling any new writer.
5. Before the next product milestone, close the above release gates and review versioned output validation for both AI workflows. Current renderer checks are deliberately limited to existing workflow shapes.
