# V1 baseline implementation plan

**Status** Approved for offline implementation. The [baseline specification](../../docs/research/v1-baseline-spec.md) is the source inventory and scope.

## Reproduction design

1. Use a disposable checkout or export at `6e3c0fe0265139cd08e8f02af4ce997c35048b17`. Keep harness code in the baseline development branch. Verify source provenance before importing V1. Exclude tracked credit state and review any assets staged for the isolated environment. Supply synthetic JSON and a temporary working directory for V1's relative paths.
2. Try Python 3.11 first to match the deployment declarations. Record the exact interpreter, OS, resolved dependencies and an environment lock or immutable artifact for the demonstrated platform. Keep application requirement floors intact. Document any resolution or platform divergence as experimental reconstruction. Obtain separate authorization for new Git refs or packaging for release.
3. Use targeted pytest collection and an in-process FastAPI client. Install isolation before importing V1, disable dotenv discovery and clear documented service configuration in the test process. Stub LiteLLM, provider HTTP and Stripe SDK methods locally. Supply synthetic Clerk identity at the callback boundary and keep browser Clerk assets offline. Fail closed on unscripted outbound calls, including import or startup activity. Reset shared app caches and use disposable local files for each test. Use the real workflow, parser and formatter where the test targets them.
4. Build an independently versioned case manifest and deterministic replay. Use a fixture generator or references to approved assets with recorded hashes, rights and provenance. Keep restricted inputs outside the repository. Preserve the V1 step order and original prompts through the frozen ref. Future comparisons use the same case IDs and predeclared rubric on A (original V1), B (grounded), C (personalized grounded) and D (personalized multimodal agentic). This task implements the A harness only.
5. Make replay the default and keep actual model trials in an explicitly selected, separate execution mode or entry point. Require approved model destinations, fallback candidates, inputs, run budget and explicit approval before any potentially paid calls. Capture effective attempted and responding models without editing V1. Report upstream metadata as unavailable if the provider or integration does not expose it. A real model run is outside the approval for offline implementation.

## Dataset and scoring

Each case carries a stable ID, split, workflow and category, input or fixture reference, synthetic profile where needed, expected behavior, nullable reference output, criteria, provenance and limitations. Annotate visible foods separately from inferred ingredients and define acceptable aliases ahead of scoring. Pakistani examples can carry documented dish labels without nutrition values. Use measured portions and attributable nutrient references before including a case in nutrition error scoring. Represent natural dietary constraints and uncertainty using a predeclared rubric and distinguish hard allergy exclusions from preferences. Simulated transport failures and malformed outputs are replay-only.

| Measure | Definition |
| --- | --- |
| Completion | Expected dispositions / eligible attempts. Also report usable successes / supported user-task attempts. Show unsupported cases and controls independently. |
| Validity | Parseable successes / success-eligible attempts and rubric-valid successes / the same denominator. Include absent and failed outputs in that denominator. Report legacy rendering separately. |
| Recognition | On the labeled eligible subset, report normalized label precision/recall and exact item-set match per case. Report missing predictions and label coverage. |
| Nutrition error | Absolute error per comparable output, then MAE by nutrient and unit on aligned serving bases. Report measured-reference coverage and paired-value coverage, counting missing predictions in coverage. |
| Dietary violations | Constraint-bearing usable results with at least one violation / assessable constraint-bearing usable results. Report hard-allergy, preference, and indeterminate cases and include abstention and assessable coverage. |
| Latency and reliability | Monotonic end-to-end p50/p95 with sample count by workflow and mode. Count terminal provider failures / model-backed runs and failed attempts / provider attempts separately, with timeout and fallback breakdown. |
| Usage and cost | Aggregate observed tokens and billed cost where available, or explicitly label pricing-derived estimates with currency and pricing date. Report coverage and attempt/result denominators. Empty denominators and unavailable telemetry yield unavailable metrics. |

Run records include UTC execution time, V1 commit and harness commit/dirty status, dataset and fixture hashes, prompt blob IDs, interpreter and resolved packages, sanitized configured and observed providers/models, inference parameters, fallback and attempt outcomes, and mode. Keep raw prompts, image bytes, customer data and raw service responses out of reports.

## Dependencies and decisions

| Open item | Effect and owner |
| --- | --- |
| Implementation approval | The user approved offline implementation. Provider-backed trials require separate approval. |
| Python 3.11 and dependency resolution | The initial launcher did not list 3.11. The [reproduction guide](../../docs/research/v1-baseline.md) records the isolated Python 3.11.15 environment and resolved dependencies. |
| Artifact identity | Release operator and research lead confirm historical/live artifact and settings before claiming production equivalence and closing M0. The Git candidate supports source reconstruction now. |
| Data and evaluation governance | Research lead and supervisor approve rights, retention, held-out split, rubrics, thresholds, sample sizes and references before measured trials. |
| Provider drift and cost | Research lead verifies available model revisions, regions, account scope and candidate pricing before a real run. Historical settings may remain unrecoverable. |

All eight V2 ADRs remain proposed. Clerk/queue verification, database tenancy and recovery, charge/refund rules, catalog and historical ownership, output schema and retention, execution capacity, Azure cutover and PWA parity follow their existing milestone owners and gates. [ADR index](../../docs/architecture/adr/README.md) · [Migration decision register](../../docs/architecture/migration-strategy.md#open-decisions)
