# V1 baseline task breakdown

- [x] Inspect the branch, source candidate, app entry points, workflows, prompts, providers, billing, runtime and deployment.
- [x] Prepare the [specification](../../docs/research/v1-baseline-spec.md), [implementation plan](plan.md) and [acceptance criteria](acceptance-criteria.md).
- [x] Obtain user approval to begin implementation.
- [x] Provision an isolated V1 environment, record the baseline manifest and resolved dependencies, and verify import and local smoke checks with outbound access blocked.
- [x] Add `tests/regression/` and use the shared `evaluation/fixtures.py` generator and pytest fixtures. Record the isolation setup and test commands in `docs/testing/regression-testing.md`.
- [x] Add the versioned case manifest under `evaluation/datasets/` and deterministic replay and scoring under `evaluation/runners/`. Cross-check references, split assignment and fixture hashes.
- [x] Run the offline suite and replay using fresh temporary exports. Record counts, environment and unavailable metrics. Document reproduction in `docs/research/v1-baseline.md` and test and research limits in `docs/research/baseline-limitations.md`. Extend the existing research methodology with exact scoring and execution instructions.
- [ ] Capture reviewer evidence and remaining approval dependencies for M0. Track any provider-backed trial separately from the offline handoff.

## Regression matrix after approval

| Surface | Planned checks |
| --- | --- |
| Input and vision | Image preprocessing with generated valid and corrupt images, supported local and data URI forms, single and multiple items, no-food, empty fridge and ambiguous visibility. Assert the scripted provider response drives the expected V1 disposition. |
| Ingredient and dietary tools | List cleanup and nonfood removal, no-preference bypass, vegan or other preference match, no compliant items, and an allergy request. Characterize model-driven dietary behavior and score ambiguous or unsafe output under the evaluation rubric. |
| Recipe and nutrition workflows | Real kickoff ordering, nutrition JSON, recipe JSON, aliases and prose recovery, no-food handling per path, and checks that recipe short circuits skip generation. |
| Response and rendering | Wrapped/fenced JSON, unexpected shapes, malformed JSON, blank/None, missing choices, refusal and formatter defaults. Assert the actual analysis raw/placeholder path if observed. |
| Providers | Stub successful, empty, error and timeout responses. Check fallback order, success after recoverable errors and terminal exhaustion without wall-clock waits. |
| Application callback | Missing image/identity, out of credits, both success paths, invalid workflow and provider failure. Verify V1 spend timing and one deduction per invocation across internal retries. |
| FastAPI routes | In-process coverage for credits initialization and parameter validation, paid-only payment history and cache behavior, both Checkout packs and invalid offer, paid/unpaid return, duplicate return and SDK error handling. |
| Legacy credits | Temporary flat and wrapped JSON, one starter credit, spend and exhaustion, sequential session deduplication and malformed-state recovery. Record concurrency and persistence risks as static findings. |

Static evidence for the security handoff includes trusted client IDs, shared upload path, raw model/error interpolation, return-driven Stripe grants, caller-scoped history backed by a global list, nontransactional JSON updates and broad packaging scope. Use the existing [threat model](../../docs/security/threat-model.md) for ownership and remediation sequencing.
