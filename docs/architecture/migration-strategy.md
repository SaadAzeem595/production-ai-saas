# V1 to V2 migration strategy

## Prepare and rehearse

1. Record V1 source, build and approved fixtures using the [research protocol](../research/research-methodology.md). Confirm with the operator the deployed artifact, routes, instance count, persistence location, active Stripe modes/accounts, and current Clerk instance.
2. Build the authenticated Gradio bridge and shared services in isolation, with separate Clerk, Stripe test-mode, and PostgreSQL resources. Run the [roadmap gates](../product/roadmap.md). Retain the current production deployment through staging validation and explicit cutover approval.
3. Rehearse using synthetic legacy flat-map and wrapped `users`/`processed_sessions` files. Reject unreadable, malformed or ambiguous snapshots. Validate identity provenance, amounts, duplicate records and session modes. Record counts, checksums, per-user deltas and exceptions. Repeat with the same snapshot to prove idempotency. Exercise schema changes with the current and rollback-candidate V2 images.

## Approved production cutover

1. In an approved maintenance window, pause V1 credit-affecting traffic, including balance reads that can create grants, analysis submissions and session creation. Drain jobs and disable the legacy return grant path before taking the final snapshot. Allow an informational return page. Capture the authoritative files from all relevant instances and inventory in-flight sessions, with timestamps and protected checksums. Keep event delivery/replay available during the window.
2. Import opening balances once for verified accounts and carry forward processed-session markers that suppress repeat fulfillment. Preserve zero balances and starter-grant history. The JSON processed-session list does not encode owner or grant amount. Join independently verified evidence when available and retain suppression markers for unresolved processed sessions. Quarantine identity, amount, or linkage ambiguities. Use separate history records where they can be substantiated, avoiding a second credit grant for history. Reconcile against Stripe, the snapshot, and any instance discrepancies. Checkout metadata from V1 can reflect caller-supplied IDs, so it is insufficient alone to assign ownership.
3. Classify outstanding legacy sessions as paid and already credited, paid and proven uncredited, pending/unpaid, or unresolved. Give each a tracked disposition. Send independently verified, uncredited purchases through a controlled idempotent reconciliation path. Wait, expire or resolve pending purchases according to the approved policy. Keep an operator-owned queue for unresolved cases; require a documented disposition for every credit-affecting discrepancy before enabling the affected accounts or purchases.
4. Confirm parity and readiness, zero unexplained reconciliation differences, an approved checkpoint, and staffed recovery ownership. Route the authenticated UI and payment status routes, and enable V2 as the sole credit write authority. Replay the documented Stripe overlap window with deduplication. Keep the legacy payment-return route informational. Across revisions, share the V2 ledger and compatible schema.
5. Check both workflows, balance and history, Checkout return, signed-event processing, transaction discrepancies, authorization signals and service health throughout the approved observation window. Record the cutover boundary, active revision, recovery owner and outcome.

## Backward compatibility

Preserve existing user journeys, valid Clerk account mappings, credit packs and reconciled balances. Release new Gradio browser bindings with the server bridge. Replace state-changing legacy GET paths with the authenticated POST flow and remove caller-supplied IDs as an authorization mechanism. Retain safe route aliases for linked pages and user-visible payment status where possible. Legacy AI display snapshots and fixtures may use a version-labeled offline adapter. Public V2 success results require the canonical contract. Apply additive schema changes first and defer destructive cleanup until the rollback window closes and replay is complete.

## Rollback and recovery

| Phase | Trigger and action |
| --- | --- |
| Before V2 writes | At a failed gate, stop the cutover, verify there was a single financial write authority, reconcile Stripe overlap, and have the release operator use the last tested secured revision or an informational maintenance view for affected operations. Keep audit evidence and staging isolated. |
| After V2 writes | For failed health thresholds or any identity breach, duplicate grant, inconsistent balance, or unresolved critical payment event, stop new Checkout and spends, preserve signed-event ingestion or provider retry, and switch to a tested V2 revision that understands the live schema. If unavailable, enter maintenance with read-only status where safe. Keep PostgreSQL authoritative. |
| Data recovery | Preserve evidence, confirm the failure boundary, restore to an isolated target first, compare the ledger to Stripe and durable requests, and replay verified missing operations idempotently. Approve the recovered totals and data-loss window before resuming writes. Financial state never rolls back by overwriting it with the pre-cutover JSON snapshot. |

## Open decisions

Roles are proposed review owners. The project must assign named owners before the relevant gate.

| Decision | Working assumption | Owner and gate |
| --- | --- | --- |
| Baseline identity and environment | Inspected HEAD is the source candidate. Live artifact, interpreter, resolved dependencies, and provider revisions remain unverified. | Release operator and research lead before M0 sign-off |
| Dataset governance and research thresholds | Start with repository examples as smoke cases and use a separately approved evaluation dataset. Confirm rights, consent, retention, scoring and sample size. | Research lead and supervisor before measured trials |
| Clerk integration | Same-origin session bridge for Gradio, with exact SDK, issuer/domain, queue semantics, and revocation tolerance confirmed in a spike. | Backend and security reviewers before M1 |
| Supabase tenancy and recovery | Separate environments. Confirm project tier/region, network and pooler mode, capacity, backup features, RPO and RTO. | Data and operations owners before M2 design freeze, restore evidence at M5 |
| Charging, refunds and disputes | Reserve then settle only usable results. Refund/dispute effects and any compensating-credit rules need approval. | Product, billing and security owners before M2/M3 release |
| Catalog and historical ownership | Preserve current packs provisionally. Confirm Stripe price identifiers, tax/discount policy, purchase ownership evidence and pending session disposition. | Billing and data owners before M3 sign-off and again at cutover |
| Output schema and provider settings | Preserve both workflows; freeze fields, versions, limits and provider capability matrix after fixture review. Confirm upload, result and telemetry retention. | AI, privacy and research owners before M4 |
| Run model and capacity | Confirm bounded request sizes, provider timeout, queue/worker behavior and durable recovery on Azure. | Backend and release operators before M5 |
| Azure release and authority handoff | Confirm subscription, region, registry, ingress, domains, secrets, production topology, approval chain, recovery thresholds and observation window. | Release operator and security owner before M5 go/no-go |
| PWA stack and rollout | Keep Gradio through parity, with PWA framework, device matrix, accessibility target and supported offline scope decided from the pilot. | Frontend and product owners before M6 |

## Task 02 authenticated bridge gate

The [authentication runbook](../security/authentication.md) records the implemented API, Gradio shell allowlist, environment and isolated checks. Keep legacy GET Checkout and return-side credit mutation retired in every secured revision. The Task 02 Checkout and credit mutation gates permit isolated, single-worker, nonproduction tests only. Before live billing or spend, verify the Task 04 transactional controls, reconcile outstanding payments, and capture named-owner approval for the release and rollback checkpoint. If the secured bridge fails, pause the affected operations and use a secured revision or informational maintenance view.
