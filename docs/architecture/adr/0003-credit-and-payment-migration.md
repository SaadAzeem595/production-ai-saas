# ADR 0003 — Transactional ledger and verified Stripe fulfillment

**Status** Proposed

**Context.** [app.py](../../../app.py) creates Checkout via GET and fulfills on `payment_success`. [credits_manager.py](../../../credits_manager.py) deduplicates sessions in JSON and spends before workflow completion.

**Decision.** Use a server-approved offer catalog and owner-bound local order for authenticated POST Checkout. Use a signed Stripe webhook for fulfillment and a read-only return view for status. Verify the unmodified request body and event signature, then evaluate session/account/mode, order, paid state, and offer details. Handle `checkout.session.completed` when paid and delayed success if delayed methods are enabled. Record a durable outcome for verified unmatched or invalid business events for reconciliation without granting. Retry transient processing failures. Deduplicate delivery by event and the business effect by order/session inside the grant transaction. [Stripe Checkout fulfillment](https://docs.stripe.com/checkout/fulfillment) · [Stripe webhooks](https://docs.stripe.com/webhooks)

**Alternatives.** Redirect-triggered fulfillment misses customers who never return and ties mutation to a navigation request. Polling Stripe as the primary processor adds API load and can delay or miss settlement. Direct balance updates would obscure the origin and reversal of credit changes.

**Consequences and validation.** Maintain an append-only ledger, use credit reservation and settlement under the proposed charging policy, and migrate opening balances and processed-session markers through a rehearsed single-writer cutover. Tax, refunds, disputes, uncertain legacy ownership and delayed payment policy require approval. Pass [payment and concurrency gates](../../product/roadmap.md#testing-strategy).
