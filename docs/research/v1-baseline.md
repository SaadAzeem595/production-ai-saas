# Reproduce the V1 research baseline

Variant A uses frozen V1 source `6e3c0fe0265139cd08e8f02af4ce997c35048b17`. The harness exports the application, UI, source and configuration from that Git object into a temporary directory. This lets a newer branch replay A as long as the candidate object is reachable. Preserve that object when archiving the research repository. Keep separate source and harness revisions, fixture hashes and runtime manifests when later comparing B (grounded), C (personalized grounded) and D (personalized multimodal agentic). [Source inventory](v1-baseline-spec.md) · [ADR 0008](../architecture/adr/0008-research-baseline.md)

## Windows reproduction

From the repository root, use `uv` and CPython 3.11.15. The requirements snapshot applies to the recorded Windows x64 run. For another platform, resolve `evaluation/requirements.in` for that platform, capture a new lock and label the run with its own environment.

```powershell
$env:UV_CACHE_DIR = "$PWD\venv\baseline-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\venv\baseline-python"
uv python install 3.11.15
uv venv --python 3.11.15 venv/baseline
uv pip sync --python venv/baseline/Scripts/python.exe evaluation/requirements-win-py311.txt
.\venv\baseline\Scripts\python.exe -m pytest
.\venv\baseline\Scripts\python.exe -m evaluation.runners.replay --output venv/v1-replay-report.json
```

The setup commands fetch Python and packages. The test and replay commands operate on temporary local state with mocked external calls. Replay exits nonzero if a case misses its expected disposition. The generated JSON has case outcomes, fixture SHA-256 hashes, per-attempt model IDs and limits from simulated calls, dependency versions, prompt blob IDs, dataset version and digest, and distinct source and harness provenance. For a comparable replay, compare case dispositions and non-timing metrics. Elapsed milliseconds and timestamps vary between runs.

The dataset contains 13 cases, including generated single- and multi-food scenes, a schematic chana chaat example, ambiguity, empty food, diet and allergy conditions, recipe generation, malformed and empty responses, and provider failures. The dataset uses a single development replay split and has no measured nutrition reference. Ground-truth nutrition remains unavailable. [Replay dataset](../../evaluation/datasets/v1-replay.json) · [Fixture generator](../../evaluation/fixtures.py)

## Model observations

The replay runner performs no live inference. After separate approval, collect provider-backed observations using the frozen source, approved destinations and fallback candidates, a versioned dataset and independent annotation. Record observed provider/model IDs, attempts and usage where available, including effective settings and missing coverage. The scoring-only command accepts separately collected, sanitized observations and has no provider transport.

```powershell
.\venv\baseline\Scripts\python.exe -m evaluation.runners.score_observations venv/authorized-model-observations.json
```

Set `metadata.mode` to `model_observations` and include the required experiment metadata listed in the scorer. Each case row needs a unique run ID, workflow, expected and actual outcomes, parse and validity flags, criterion and label fields, nutrition reference and observation, latency and attempts. A nutrition entry maps a nutrient name to a numeric `value`, `unit` and `basis` (such as `100 g`). The rows carry null when observations or applicable references are missing. Each provider attempt includes the observed provider, model and outcome, with optional input/output tokens, billed USD or estimated USD with a pricing date. Retain the input manifest alongside the summary. The scorer validates the mode and required fields. Recorded provenance and trial authorization remain the responsibility of the evaluator. [Model scoring entry point](../../evaluation/runners/score_observations.py) · [Research methodology](research-methodology.md)

## Verification evidence

The 2026-12-16 verification used Windows x64, CPython 3.11.15 and 184 pinned packages. Key versions were CrewAI 1.15.52, Gradio 6.33.1, FastAPI 0.168.1, LiteLLM 1.113.5 and Stripe 17.1.0. The optional CrewAI imports succeeded with a disposable user profile. Both workflows ran through the frozen Python kickoff sequence. `uv pip check` found no incompatible installed packages and an offline sync dry run found no differences from the snapshot. [Windows requirements snapshot](../../evaluation/requirements-win-py311.txt)

The final `python -m pytest -q --tb=short` run reported **37 passed in 41.64 seconds**. An earlier run reported one CLI smoke failure because the app fixture's environment cleanup leaked into the Git subprocess. The fixture now restores the inherited environment at the end of each test module. The final run also verified the CLI with the disposable profile in place.

The standalone mock replay completed with exit code 0. Dataset `1.0.0` digest was `b63f91b71da0b3354a78bf846f23611d4171e44a744f1ded655596dc73db5678`.

| Measure | Offline result |
| --- | --- |
| Disposition | 12/12 supported cases matched the scripted expected outcomes. The one text-only question was recorded as unsupported. |
| Usable, parseable and rubric-valid output | 6/6 on each measure, among success-eligible cases. |
| Recognized label set | 4/4 exact matches on authored labels, with 4/12 supported cases labeled. The labeled subset includes one empty scene. |
| Constraint violations | 0/1 dietary preference and 1/1 allergy. The allergy violation was deliberately scripted. |
| Provider errors and timeouts | 2/12 terminal failures and 10/30 failed simulated attempts. Five additional attempts returned blank content. |
| Local workflow p50/p95 | Analysis 2.119/17.562 ms across seven runs. Recipe 2.386/3.816 ms across five runs. |
| Nutrition and usage | 0/7 analysis cases had a measured portion reference. Nutrition MAE, observed tokens and cost are unavailable. |

These are offline contract and control-flow results. Production equivalence, provider availability and model quality were outside the run. The tracked V1 application, configuration, examples, runtime declarations, credits and deployment inputs matched the frozen candidate. See the [regression guide](../testing/regression-testing.md) for exercised boundaries and the [limitations](baseline-limitations.md) for remaining verification.

## Manual verification before a measured trial

1. Ask a second evaluator to reproduce the exported source and dependency environment. Compare candidate and prompt identities, dataset and fixture hashes, and all non-timing replay outcomes.
2. Confirm the deployment artifact and historical settings with the release operator if the experiment claims production equivalence. Record any differences from the reconstructed runtime.
3. Review rights, independent labels, measured portions, split design and budget with the research lead. Approve the model destinations and fallback routes before enabling any live transport.
4. In separately configured staging with test-only Clerk and Stripe, check sign-in/out, image upload, example selection, both Gradio journeys, credit display, payment history, Checkout and payment return. Use disposable credits and approved images. Keep payment and browser findings separate from model quality evidence.
