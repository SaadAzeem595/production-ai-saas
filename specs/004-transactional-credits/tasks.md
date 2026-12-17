# Task 04 | Work breakdown

See [implementation evidence](handoff.md) for current status. This file retains the original sequence. Follow [the plan](plan.md) in order. Work only in an isolated copy after approval.

1. **Maintainer and product** confirm the base commit, ADR 0003 scope, pre-execution charging, duplicate response behavior and legacy history presentation. Preserve the recorded V1 baseline and fixtures. Resolve missing local dependencies in a pinned isolated environment.
2. **Database and security** approve role separation, pool budget and restricted function grants. Add the revision, table metadata, guards and rollback tests using tests/database/conftest.py. Obtain explicit authorization before any database write.
3. **Backend** add session-scoped binding in database/identity.py, repositories and a shared credit service. Implement initialization, history, opening, settlement, adjustment, projection reconciliation and transaction failure handling. Exercise contention before route integration.
4. **Workflow and frontend** wire app.py and ui/secure_browser.js to the new service, add intent tracking, recovery and sanitized failure states. Keep the Task 02 access checks. Update evaluation/baseline_source.py current-copy dependencies only as needed.
5. **Billing and security** extend checkout.py, add order and signed fulfillment handlers, remove the confirmation grant and integrate ui/success.html status polling. Check Gradio routing and ingress. Obtain separate authorization before manual Stripe configuration.
6. **Data and operations** build the offline importer, suppression registry, review queue, reconciliation reports and recovery drill. Retire all current app calls to JSON mutations together. Keep the V1 evaluation copy separate.
7. **QA and release owner** collect [acceptance evidence](acceptance-criteria.md), update architecture, security, setup and operations runbooks, record exceptions and obtain release sign-off separately. No automatic commit, push, deployment or cutover.

## Decisions and release blockers

| Owner | Required decision |
|---|---|
| Maintainer | develop was unavailable. Recommend branching feature/transactional-credits from local 9135829 after approval. |
| Product, billing, security | Preserve early spend by default. Approve any change to failure refunds, reservations, adjustments, disputes or delayed methods separately. |
| Billing and data | Confirm Product/Price mapping, legacy issuer and account scope, evidence standard, outstanding purchases and historical display. |
| Backend and privacy | Define request-key retention, digest secret rotation, provider deadline, lease and recovery cadence, and whether lost results may be stored. |
| Data and release | Approve isolated database writes, private role provisioning, actual deployment inventory, maintenance ownership, backup/restore objectives and rollback checkpoint. |
| QA | Previous environment lacked FastAPI and failed database fixture imports. Rebuild dependencies and verify PostgreSQL availability before reporting any green gate. |
