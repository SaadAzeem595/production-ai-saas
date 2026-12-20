# Task 05 | Work breakdown

Approved work breakdown. See [implementation status](handoff.md). See [plan](plan.md) and [gates](acceptance-criteria.md).

1. **Maintainer** confirm an integrated base containing d018abf or equivalent reviewed changes, resolve ADR 0004/0005 status and verify the CI runtime. Recheck symbol locations and preserve V1 reachability. No direct merge implied.
2. **Backend and AI** agree on ai.v2.0 field limits, unknown semantics, exclusion rules, declared tool modes, partial display and status negotiation. Freeze Pydantic schema artifacts and golden synthetic examples before prompt changes.
3. **Provider engineering** inventory effective route capabilities without exposing secrets. Build the normalized single-attempt transport and classify typed failures. Add deterministic budget, jitter, deadline and fallback tests before enabling retries. Verify nested SDK settings.
4. **Workflow engineering** add input and output validators to each stage. Version only prompts that need a changed output shape or trust boundary. Preserve tool order and skip optional diet when absent. Ensure no second recognition pass.
5. **Security and billing** connect the protected controller below the existing capture boundary. Check operation identity, terminal-state mapping, cancellation, ambiguous commit, egress and log redaction. Review origin, ownership and callback denial tests.
6. **Frontend** add safe structured adapters to existing Gradio cards and test current and negotiated responses. Confirm empty, partial, ambiguous, unavailable and already-charged failure messages.
7. **Research** extend evaluation metrics with null coverage and recovery denominators. Freeze the controlled comparison manifest. Keep fallback and explicit cache creation off. Require separate approvals for real trials, paid routes and data retention.
8. **QA and release owner** run [the acceptance matrix](acceptance-criteria.md), record exact versions, commands, failure cases and residual risks. Review packaging and the secured rollback path. No automatic deployment or Git publication.

## Open decisions

- Product and security must confirm the distinction between partial, clarification and rejected output, plus the public media type and safe charge messaging. Existing charging rules remain fixed.
- Backend and operations must confirm deadline, retry and body limits against worker capacity, ingress timeouts and infrastructure cancellation behavior.
- AI and privacy owners must approve provider/model allowlists, acceptable fallback destinations, cache retention and the handling of sensitive images. Disabled is the default for unapproved routes.
- Research lead must approve the comparison label, sample size, supported reference basis, quality thresholds, repeat protocol and cost attribution. No threshold or improvement is claimed here.
