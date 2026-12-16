# V1 research and regression baseline specification

**Status** Pending implementation approval

## Scope and provenance

Use source candidate `6e3c0fe0265139cd08e8f02af4ce997c35048b17` from [ADR 0008](../architecture/adr/0008-research-baseline.md). The documentation commit `75aa442` leaves the inspected app, source, UI, prompts and runtime files unchanged from that candidate. The candidate's equivalence to the live artifact remains unverified. Follow the [research methodology](research-methodology.md) and M0 of the [roadmap](../product/roadmap.md).

Record prompt provenance with repository paths, containing symbols and Git blob IDs. The original immutable Git objects are the exact template artifacts. Keep prompt text and user payloads out of reports. Preserve the existing dependencies and application source. Any pinned baseline environment belongs to the research harness.

## Inspection findings

| Surface | Observed V1 behavior |
| --- | --- |
| Recipe | [src/crew.py](../../src/crew.py) `NourishBotRecipeCrew.kickoff` runs vision extraction, deterministic ingredient filtering, optional model-based dietary filtering and recipe generation. Empty/refusal and no-match branches short-circuit. Parsing also supports aliases and free-form recipes. |
| Analysis | `NourishBotAnalysisCrew.kickoff` invokes the nutrition vision tool then recovers JSON with `BaseNourishBotCrew._parse_json`. `CrewOutput` exposes parsed and raw representations. [src/models.py](../../src/models.py) defines permissive models. Neither active workflow builds the CrewAI agent graph described by the YAML. |
| Tools and prompt sources | [src/tools.py](../../src/tools.py) defines image preprocessing, provider routing, tool prompts and refusal handling. The vision prompts live in `_extract_ingredient_fn` and `_analyze_image_fn`, the dietary prompt in `_filter_based_on_restrictions_fn`, and recipe generation in `NourishBotRecipeCrew.kickoff`. [agents.yaml](../../config/agents.yaml) and [tasks.yaml](../../config/tasks.yaml) describe roles and tasks. |
| UI | [app.py](../../app.py) mounts Gradio at `/`. `analyze_food` dispatches the two workflows, spends credits before execution and saves a fixed relative upload path. [ui/__init__.py](../../ui/__init__.py) unpacks results and renders HTML. [ui/head_auth.html](../../ui/head_auth.html) integrates Clerk through the hidden Gradio field and billing URLs. |
| API | `/api/credits`, `/api/payment-history`, `/create-checkout-session` and `/payment-success` exist as GET routes. Include route tests with temporary state and mocked external services. These tests characterize the V1 interface. Security acceptance belongs to the V2 requirements. |
| Nutrition questions | V1 has no standalone question entry point. Include text-only nutrition questions in the evaluation dataset as unsupported by V1 and report them outside supported-task denominators. |

The repository defaults to OpenRouter, with vision inheriting the selected text provider unless overridden. The default OpenRouter identifiers are `google/gemma-4-26b-a4b-it:free` and `qwen/qwen-2-vl-72b-instruct`. OpenRouter sets a 1,024-token cap for both, and per-attempt timeouts of 30 seconds for text and 20 seconds for vision. Capture full candidate order and settings for OpenRouter, Ollama, Gemini, Groq, GitHub Models and watsonx in the implementation manifest. Distinguish explicitly set parameters from provider defaults, and source defaults from an observed live model. [src/tools.py](../../src/tools.py)

The Dockerfile and App Service workflow specify Python 3.11, `.python-version` specifies 3.13.11, and `runtime.txt` specifies 3.13. `requirements.txt` uses minimum versions. The inspected host interpreter is Python 3.13.9 on Windows AMD64 and lacks key application packages. Record exact resolved versions from the eventual isolated test run and label them with its platform and Python version. Live dependency versions are unknown.

## Implementation plan

1. Write a baseline manifest for the source ref, prompt Git objects, model identifiers and fallback order, configured inference limits, and installed runtime dependencies. Record the test interpreter and resolved package graph separately from source declarations.
2. Create versioned evaluation data grouped into food image analysis, nutrition questions, recipe generation, ambiguity, no-food, malformed output and provider failure. Use generated image inputs or approved redistributable examples with provenance. Provide stable IDs, expected dispositions, reference provenance when applicable, and fixture hashes. Keep regression inputs separate from any later held-out dataset.
3. Add an isolated regression suite that exercises real V1 orchestration, parser and formatter functions, the Gradio submission handler, and the four FastAPI routes. Mock provider/Stripe transport, prevent unexpected outbound calls, disable local dotenv loading for the harness, and redirect image and credit state to temporary files. Include valid and malformed results, blank/empty/refusal paths, and provider fallback or terminal failure. Assert observed behavior even when it differs from the desired V2 outcome.
4. Add a deterministic replay command and a reproduction guide. Record case outcomes and summary metrics, with elapsed time measured separately per workflow and run mode. Run the suite and replay in an isolated environment, capture exact versions and results, and confirm the V1 application files match the candidate.

## Metrics and acceptance criteria

- **Task completion** reports cases reaching the expected outcome divided by runnable cases, alongside usable successful output per supported user task. Report unsupported questions and expected failure cases separately so they cannot inflate useful completion.
- **Response validity** reports parseable and shape-valid outputs separately for success cases. Tabulate refusals, empty cases, malformed outputs and provider failures without silently dropping attempts. V1 rendering alone does not establish validity.
- **Nutrition accuracy** reports absolute kcal error and mean absolute error on comparable measured-portion references, with reference coverage and unit alignment. A mocked value can test scorer arithmetic. Empirical accuracy remains unavailable until a real run with documented reference data.
- **Latency** reports sample count, median and p95 using a monotonic clock. Mock timing measures local replay overhead. Live provider and end-to-end timing require separately labeled runs.
- **Usage and cost** report tokens and cost only from observed permitted provider metadata or documented pricing, with coverage and effective date when applicable. Offline replay records unavailable provider usage and cost.
- Acceptance requires an offline run with passing regression tests, reportable outcomes for all seven dataset categories, reproducible commands and fixture hashes, and no diff to V1 application implementation. Record any unverified environment or unavailable metric. Save the summary and known limitations with the reproduction guide.

## Security and compatibility risks

V1 can load dotenv, call external providers through LiteLLM or local HTTP, contact Stripe, and write a shared image path and JSON credits. Isolate imports and storage and block external network calls during offline tests. Never load production credits or send repository images to providers for these tests. Synthetic billing stubs exist only in memory and carry no real identifiers or records. Ordinary checks exercise local Python and ASGI. Browser Clerk, production parity and live model quality require distinct validation. Existing lenient parsing and browser identity behavior are documented defects or compatibility observations, not requirements for the V2 security boundary.
