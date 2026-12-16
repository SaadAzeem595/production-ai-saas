# V1 baseline acceptance criteria

1. The inventory identifies actual source paths and symbols for both workflows, prompts, provider routes, parser/rendering, Clerk, Stripe, credits, runtime and deployment. It marks source observations, executed checks and production unknowns separately.
2. The isolated frozen source can run through documented setup and smoke commands with captured dependency versions, prompt and fixture identities and configured model routes. Evidence shows the tracked application, workflow configuration and deployment inputs match the candidate.
3. The [regression matrix](tasks.md#regression-matrix-after-approval) is covered with the actual V1 callback, workflows, parser and four routes at their intended test boundaries. Default collection excludes the scratch provider probes. The suite runs with synthetic identities, mocked services, blocked outbound traffic and temporary state. Record the exact commands and actual pass/fail/skip results.
4. The versioned dataset covers all required categories and validates unique IDs, case metadata, rights/provenance, permitted inputs and fixture integrity. References are nullable. Numeric nutrition scoring requires measured portions and attributable nutrient values. Synthetic numeric fixtures validate scorer arithmetic only.
5. Replay produces per-case dispositions and aggregate metrics with denominators, eligible subsets and missing coverage. Scorer checks exercise zero denominators, unavailable metadata, expected failures and known arithmetic. Reports label offline replay timing and outputs independently from genuine model performance. Any real-model report requires authorized execution and actual observations.
6. The handoff includes runnable commands, source and run manifests, residual security and research limitations, open decisions and reproduction evidence. Distinguish acceptance of offline deliverables from roadmap M0 sign-off, which also requires reviewer evidence, an approved fixture protocol and recorded provider availability.

## Implementation evidence

| Criterion | Offline verification |
| --- | --- |
| 1. Inventory | Source and runtime observations are recorded in the [baseline specification](../../docs/research/v1-baseline-spec.md). |
| 2. Frozen workflow | Both workflows ran on Python 3.11.15 from the frozen export. The app, prompt, runtime, example, billing and deployment inputs matched the candidate in the tracked-file comparison. |
| 3. Regression | 37 tests passed. The suite exercised synthetic Clerk identity at the callback boundary, mocked Stripe and provider transport, and in-process Gradio and FastAPI routes. |
| 4. Dataset | 13 unique versioned synthetic cases, including one unsupported text-only control. The manifest has no measured nutrition references or personal data. |
| 5. Scores | The independent replay command exited 0. Tests verified case outcomes, arithmetic, missing coverage and rejection of replay data by the model-observation entry point. |
| 6. Handoff | The [reproduction guide](../../docs/research/v1-baseline.md) records exact commands and results. The [limitations](../../docs/research/baseline-limitations.md) identify known defects and unverified boundaries. |

M0 sign-off remains open for reviewer evidence, fixture protocol approval for measured trials and provider availability. Measured nutrition accuracy, live performance and production equivalence are unverified.
