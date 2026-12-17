# V1/V2 research methodology

## Research questions

1. On the same images and dietary inputs, do versioned output contracts increase machine-valid results and reduce unsupported content while preserving useful recipe and nutrition responses?
2. Under replay and concurrent billing/analysis workloads, does V2 preserve user isolation and credit conservation?
3. What changes in end-to-end latency, failure rate and provider cost accompany those controls?

## Reproducible baseline and variants

Record the V1 candidate commit from [ADR 0008](../architecture/adr/0008-research-baseline.md). Run it in an isolated environment with test identities, synthetic credits and dedicated provider configuration. Capture the immutable image digest or lockfile, runtime and OS, code and fixture hashes, provider/model settings and observed fallback, effective prompts or safe revision IDs, and relevant configuration names without values. Keep a restricted artifact manifest and record unavailable settings or providers.

Use an unchanged V1 runner, a V2 workflow with comparable provider and settings, and a fixed-response replay comparison to isolate validation changes. If a provider can no longer be matched, report that comparison separately and disclose model drift. Keep parser replay, real-model quality and security/financial verification as distinct experiments.

## Data and procedure

- Use [examples/](../../examples) for smoke checks. Create an independently versioned evaluation set with documented permission to use each image. Include varied meal and fridge photos, empty and non-food scenes, ambiguous portions, dietary conflicts, and image quality variation. Use controlled provider fixtures for refusals, malformed outputs and failures.
- Assign stable case IDs, workflow, expected outcome and severity. For nutrition error estimates, use examples with measured portions and documented reference data. For recipe grading, annotate visible ingredients and dietary constraints and distinguish uncertain ingredients. Use a development split for tuning and a held-out set for final scoring.
- Before measured runs, record sample sizes, repeats, rubric, hypothesis/thresholds, exclusion rules and analysis plan. Use the same input and matched settings across versions, interleave runs to reduce time effects, randomize blinded review order where feasible, and record actual settings and outcomes. Use independent reviewers for subjective labels and document disagreements and adjudication.
- Use synthetic accounts and Stripe test data for financial and authorization trials. Exercise duplicate events, competing spends, stale sessions, and injected failures under fixed concurrency levels. Log sanitized identifiers and invariant outcomes. Obtain academic or institutional approvals if the dataset or evaluation involves people or personal data.

## Measures and reporting

| Measure | Scoring |
| --- | --- |
| Schema success | Canonical-valid outputs divided by eligible runs under an announced mapping for V1 fields. Also report native V1 parse/render success, V2 rejection rate, and coverage. Preserve malformed and failed runs in the denominator. |
| Quality and safety | Report ingredient grounding, dietary compliance, correct empty-case handling and unsupported claims per rubric. Report calorie mean absolute error on the measured-portion subset with coverage and sample size. |
| Reliability and integrity | Report timeout/refusal/error categories, denied cross-user operations, duplicate grants and spends, negative available balances, and ledger/projection mismatches per scenario and trial count. |
| Efficiency | Report p50/p95 latency by workflow and run mode, fallback frequency, and token usage or estimated cost per attempted and per usable result where available. State missing cost coverage. |

Report paired effect sizes and uncertainty intervals where sample size supports them. State the unit of analysis and account for repeats on the same case. Include representative failures, missing data, external-provider variability, labeling uncertainty and limits on generalization. Archive fixture hashes, run manifests, redacted results and scoring instructions. Restrict raw images or outputs and remove them according to the approved retention policy.

## Executable V1 replay protocol

Use the [V1 reproduction guide](v1-baseline.md) and [scoring plan](../../specs/001-v1-baseline/plan.md#dataset-and-scoring). Expected-disposition completion includes scripted negative controls. Usable completion and shape validity use success-eligible cases. Recognition scores exact normalized labels and reports the labeled and observed subsets. The dietary rubric checks case-specific ingredient exclusions and reports abstention coverage. Attempt and terminal provider failures use separate denominators. Latency uses monotonic milliseconds and nearest-rank p95. Nutrition error uses matching units and serving bases, and usage aggregates available observations with coverage. These replay measures characterize local behavior against fixed responses. Provider-backed performance requires a separate authorized trial.
