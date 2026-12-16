# V1 research and regression baseline specification

**Status** Approved for offline implementation

The [Task 01 specification](../../specs/001-v1-baseline/spec.md), [plan](../../specs/001-v1-baseline/plan.md), [task breakdown](../../specs/001-v1-baseline/tasks.md) and [acceptance criteria](../../specs/001-v1-baseline/acceptance-criteria.md) expand this initial draft for implementation review.

The [implementation plan](../../specs/001-v1-baseline/plan.md), [task breakdown](../../specs/001-v1-baseline/tasks.md), and [acceptance criteria](../../specs/001-v1-baseline/acceptance-criteria.md) define the approval package for PRD P6 and roadmap M0.

## Scope and provenance

Use source candidate `6e3c0fe0265139cd08e8f02af4ce997c35048b17` from [ADR 0008](../architecture/adr/0008-research-baseline.md). The documentation commit `75aa442` leaves the inspected app, source, UI, prompts and runtime files unchanged from that candidate. The candidate's equivalence to the live artifact remains unverified. Follow the [research methodology](research-methodology.md) and M0 of the [roadmap](../product/roadmap.md).

Inspection on `test/v1-baseline` at `35db18dda7f18ab15eccdda69f97e0f0d1a0bc2f` found documentation-only commits since the candidate and no tracked application or deployment differences in the working copy. This local branch is based on `feature/nutrition-coach-v2` and is outside the checked-in deployment push triggers. An existing untracked note was left untouched.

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

### Workflow details and prompt revisions

- `validate_and_preprocess_image` accepts a local path, image data URI or HTTP(S) reference, and normally verifies, converts and bounds the image before encoding JPEG. Its defaults are 1,024 pixels on the longest side and JPEG quality 85. `_extract_ingredient_fn` calls vision and maps recognized empty/refusal text to the no-food sentinel. `_filter_ingredients_fn` normalizes the ingredient list and drops known nonfood terms. `_filter_based_on_restrictions_fn` delegates dietary judgment to a text model when preferences are present. Ingredient visibility and allergen exclusion remain unverified model judgments. [src/tools.py](../../src/tools.py)
- Recipe generation accepts recipe aliases, single objects and recoverable prose and applies additional empty-fridge heuristics. Nutrition passes model text through the JSON parser and can return raw text when parsing fails. The UI may recover raw output or show placeholders, so rendering and a valid result are separate observations. [src/crew.py](../../src/crew.py) · [ui/__init__.py](../../ui/__init__.py)
- The YAML declares four matching agent/task roles for detection, dietary filtering, nutrition analysis and recipe suggestions. The live prompt sources in the candidate are the three tool functions above for extraction, dietary filtering and analysis (`src/tools.py` blob `1594d1aa7890e983c590f3ac91adc902fde12cd5`) and recipe `kickoff` (`src/crew.py` blob `dccdf5f76db6154ab2a5a6a89257258c939559e4`). The YAML blobs are `02e90dd0ea73b435554240babd0dc9092ac17bf9` for agents and `4d75012bf54291346c386054c8785cacb412ed71` for tasks. `src/tools.py:tool` is a pass-through decorator in this source. [agents.yaml](../../config/agents.yaml) · [tasks.yaml](../../config/tasks.yaml)
- `initClerk` loads Clerk in the browser and synchronizes the signed-in ID to the hidden input and billing requests. `api_payment_history` reads up to 50 recent Stripe sessions, caches the global list for 60 seconds and returns paid sessions matching the submitted ID. `create_checkout_session` offers Pro at USD 5 for five credits and Team at USD 20 for 25. `payment_success` grants from paid-session metadata on browser return. `get_user_credits` initializes one starter credit, `deduct_credit` spends one and `add_credits_for_session` suppresses a repeat session in sequential calls. `_load_db` accepts a legacy flat user map and the wrapped format. [app.py](../../app.py) · [ui/head_auth.html](../../ui/head_auth.html) · [credits_manager.py](../../credits_manager.py)

### Provider configuration observed in source

`LLM_PROVIDER` defaults to OpenRouter and `VISION_PROVIDER` inherits it. Model names below are configuration values or literals. OpenRouter adds its LiteLLM prefix when needed and deduplicates configured and fallback candidates.

| Provider | Text, in attempt order | Vision, in attempt order |
| --- | --- | --- |
| OpenRouter | `OPENROUTER_MODEL` default `google/gemma-4-26b-a4b-it:free`, then `google/gemma-4-31b-it:free`, `openrouter/auto` | `OPENROUTER_VISION_MODEL` default `qwen/qwen-2-vl-72b-instruct`, then `qwen/qwen-2-vl-72b-instruct`, `meta-llama/llama-3.2-11b-vision-instruct`, `anthropic/claude-3-haiku`, `nvidia/nemotron-nano-12b-v2-vl:free`, `openrouter/auto` |
| Ollama | `OLLAMA_MODEL` default `llama3.2` | `OLLAMA_VISION_MODEL` default `llama3.2-vision`, then `llama3.2-vision`, `llama3.2-vision:latest`, `llava` |
| Gemini | `gemini/<GEMINI_MODEL>` with default model `gemini-2.5-flash` | Same |
| GitHub Models | `gpt-4o-mini` | Same |
| watsonx | `watsonx/ibm/granite-4-h-small` | `watsonx/meta-llama/llama-3-2-90b-vision-instruct` |
| Groq | `groq/llama-3.3-70b-versatile` | Routes by available configuration to OpenRouter, Gemini, GitHub Models, watsonx, then configured Ollama outside Vercel. The final default is OpenRouter. |

OpenRouter asks for 1,024 max tokens and uses per-attempt timeouts of 30 seconds for text and 20 for vision. The other direct model paths set 30 seconds. Ollama disables streaming and is blocked in the Vercel branch. Temperature and seed are unspecified in these calls. SDK retries and provider defaults require recording where observable. Provider availability, actual upstream revisions and effective production settings remain unverified. [src/tools.py](../../src/tools.py)

The Dockerfile and App Service workflow specify Python 3.11, `.python-version` specifies 3.13.11, and `runtime.txt` specifies 3.13. Requirements declare floors including CrewAI 0.75.0, CrewAI Tools 0.17.0, Gradio 5.0.0, LiteLLM 1.91.4, Stripe 8.0.0, Pydantic 2.0.0 and Pillow 10.0.0. FastAPI has no direct requirement entry. The inspected Python is 3.13.9 on Windows and its environment lacks key packages including Gradio, CrewAI, FastAPI, Stripe and LiteLLM. The launcher did not list 3.11. Record the exact resolved test versions and platform after provisioning. Historical and live dependency versions remain unknown. [requirements.txt](../../requirements.txt)

The App Service workflow targets a Production slot on `master` pushes and the ACR workflow builds on `main` or `master` pushes. Both support manual dispatch. Docker starts `python -u app.py` with `PORT=8000`. The checked-in startup script launches Uvicorn with one worker on 8000. Direct `app.py` execution defaults to port 5000 without a port override. `.deployment` enables build during deployment. Broad Docker context copying and the absence of a tracked `.dockerignore` leave packaging risks. [App Service workflow](../../.github/workflows/master_saad-ai-nutrition.yml) · [Registry workflow](../../.github/workflows/deploy.yml) · [Dockerfile](../../Dockerfile) · [startup.sh](../../startup.sh) · [.deployment](../../.deployment)

## Implementation plan

1. Write a baseline manifest for the source ref, prompt Git objects, model identifiers and fallback order, configured inference limits, and installed runtime dependencies. Record the test interpreter and resolved package graph separately from source declarations.
2. Create versioned evaluation data covering single and multiple foods, Pakistani dishes, ambiguity, non-food, dietary preferences, allergies, recipe requests, malformed output and provider failures. Include text-only questions as a capability boundary. Use synthetic image fixtures for offline checks and approved referenced assets for measured trials. Provide stable IDs, expected dispositions, reference provenance when applicable, and fixture hashes. Keep regression inputs separate from any later held-out dataset.
3. Add an isolated regression suite that exercises real V1 orchestration, parser and formatter functions, the Gradio submission handler, and the four FastAPI routes. Mock provider/Stripe transport, prevent unexpected outbound calls, disable local dotenv loading for the harness, and redirect image and credit state to temporary files. Include valid and malformed results, blank/empty/refusal paths, and provider fallback or terminal failure. Assert observed behavior even when it differs from the desired V2 outcome.
4. Add a deterministic replay command and a reproduction guide. Record case outcomes and summary metrics, with elapsed time measured separately per workflow and run mode. Run the suite and replay in an isolated environment, capture exact versions and results, and confirm the V1 application files match the candidate.

## Metrics and acceptance criteria

- **Task completion** reports cases reaching the expected outcome divided by runnable cases, alongside usable successful output per supported user task. Report unsupported questions and expected failure cases separately so they cannot inflate useful completion.
- **Response validity** reports parseable and shape-valid outputs separately for success cases. Tabulate refusals, empty cases, malformed outputs and provider failures without silently dropping attempts. V1 rendering alone does not establish validity.
- **Nutrition accuracy** reports absolute kcal error and mean absolute error on comparable measured-portion references, with reference coverage and unit alignment. A mocked value can test scorer arithmetic. Empirical accuracy remains unavailable until a real run with documented reference data.
- **Latency** reports sample count, median and p95 using a monotonic clock. Mock timing measures local replay overhead. Live provider and end-to-end timing require separately labeled runs.
- **Usage and cost** report tokens and cost only from observed permitted provider metadata or documented pricing, with coverage and effective date when applicable. Offline replay records unavailable provider usage and cost.
- Acceptance requires an offline run with passing regression tests, reportable outcomes across the planned dataset categories, reproducible commands and fixture hashes, and byte-for-byte preservation of V1 application implementation. Record any unverified environment or unavailable metric. Save the summary and known limitations with the reproduction guide.

## Security and compatibility risks

V1 can load dotenv, call external providers through LiteLLM or local HTTP, contact Stripe, and write a shared image path and JSON credits. Isolate imports and storage and block external network calls during offline tests. Never load production credits or send repository images to providers for these tests. Synthetic billing stubs exist only in memory and carry no real identifiers or records. Ordinary checks exercise local Python and ASGI. Browser Clerk, production parity and live model quality require distinct validation. Existing lenient parsing and browser identity behavior are documented defects or compatibility observations, not requirements for the V2 security boundary.
