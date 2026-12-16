# ADR 0008 — Preserve a reproducible V1 research baseline

**Status** Proposed

**Context.** [README.md](../../../README.md) describes an earlier academic predecessor and the current application. V2 needs a clearly identified source baseline for the repository's current workflows. The inspected source candidate is `6e3c0fe0265139cd08e8f02af4ce997c35048b17`. Production equivalence requires release evidence.

**Decision.** Preserve the candidate commit and pair it with a reproducible runtime manifest, dependency and provider settings, approved fixtures, and recorded outputs. Evaluate V1 in isolation using synthetic accounts and credit state. Record a reviewed baseline tag or reference and immutable artifact when approved. Treat production verification and experimental reconstruction as separate provenance records.

**Alternatives.** A moving branch makes runs hard to reproduce. Using live production as the research control risks accessing customer data and confounds results with provider changes and deployment drift. Exact historical reconstruction may be limited by unavailable dependency or provider artifacts.

**Consequences and validation.** Keep a protected, access-controlled artifact index and evidence of a rerun by a second evaluator. Record differences between reconstructed and historic settings and use fixed-response replay where providers drift. Apply the [methodology](../../research/research-methodology.md) before accepting the baseline.
