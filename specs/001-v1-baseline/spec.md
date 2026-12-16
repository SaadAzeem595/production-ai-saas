# Task 01 — V1 research baseline and regression testing

**Status** Inspection complete. Offline implementation approved.

## Scope and source

Establish variant A for [PRD P6](../../docs/product/PRD.md#requirements-and-acceptance) and [roadmap M0](../../docs/product/roadmap.md#v2-roadmap). The checked-out branch is `test/v1-baseline` at `35db18dda7f18ab15eccdda69f97e0f0d1a0bc2f`, the same commit as the local V2 feature branch and its remote-tracking ref. The branch is outside the checked-in deployment push triggers. The committed diff from source candidate `6e3c0fe0265139cd08e8f02af4ce997c35048b17` contains documentation only. Use that full candidate hash for V1 application provenance. Record the harness commit separately in each run. See the [research baseline inventory](../../docs/research/v1-baseline-spec.md) for the detailed source and runtime evidence.

This task covers the V1 audit, isolated regression suite, versioned evaluation dataset, scoring runner and reproduction instructions. Leave the app, workflows, prompts, dependencies as declared by V1, production resources, and deployment workflows unchanged. The grounded, personalized grounded and personalized multimodal variants B–D are future comparison arms. [ADR 0008](../../docs/architecture/adr/0008-research-baseline.md) · [Migration strategy](../../docs/architecture/migration-strategy.md)

## Verified source findings

These observations come from source inspection. Runtime behavior and deployed equivalence still require evidence.

| Surface | Source and behavior |
| --- | --- |
| Entry point and upload | [app.py](../../app.py) creates FastAPI, mounts Gradio at `/`, and preloads workflow classes in `lifespan`. `analyze_food` checks image, identity field and balance, deducts a credit before model execution, saves a fixed relative JPEG, then dispatches a workflow and formatter. |
| Crew and task configuration | [src/crew.py](../../src/crew.py) conditionally imports CrewAI. `BaseNourishBotCrew.crew()` returns the runner itself. The active `kickoff` methods sequence Python calls. The four roles and tasks in [agents.yaml](../../config/agents.yaml) and [tasks.yaml](../../config/tasks.yaml) describe the domain and are not assembled into a native CrewAI `Crew` on this path. |
| Recipe | `NourishBotRecipeCrew.kickoff` calls `ExtractIngredientsTool.extract_ingredient`, `FilterIngredientsTool.filter_ingredients`, optional `DietaryFilterTool.filter_based_on_restrictions` and text generation. It has early exits for empty/refused extraction and no dietary match. [src/tools.py](../../src/tools.py) contains those tools. |
| Nutrition | `NourishBotAnalysisCrew.kickoff` calls `NutrientAnalysisTool.analyze_image`. `validate_and_preprocess_image` normalizes image input and defaults to a 1,024-pixel bound and JPEG quality 85 on its normal path. The vision prompt supplies estimated portions, calories and macros, without a verified composition lookup. |
| Parsing and rendering | `BaseNourishBotCrew._parse_json` recovers JSON from several text shapes. `_extract_recipes_from_text` can parse prose. `CrewOutput` carries parsed and raw data. [src/models.py](../../src/models.py) has permissive defaults. [ui/__init__.py](../../ui/__init__.py) provides `extract_crew_output_dict` and both HTML formatters, with raw-text and value fallbacks. |
| Clerk | [ui/head_auth.html](../../ui/head_auth.html) `initClerk` manages browser sign-in and injects a Clerk user ID into a hidden Gradio field. Billing requests carry that ID as a query value. The callback and inspected API routes lack server-side Clerk verification. |
| Stripe and credits | `api_get_credits`, `api_payment_history`, `create_checkout_session` and `payment_success` are GET routes in [app.py](../../app.py). History filters a cached recent Stripe session list. Checkout uses an inline, one-time pack catalog and request-derived return URLs. The return route checks paid status and grants via [credits_manager.py](../../credits_manager.py). `get_user_credits`, `deduct_credit` and `add_credits_for_session` operate on a flat or wrapped JSON store. |
| Runtime and delivery | [requirements.txt](../../requirements.txt) declares lower bounds. [Dockerfile](../../Dockerfile) uses Python 3.11 and runs `app.py`. [startup.sh](../../startup.sh) starts one Uvicorn worker on port 8000. [.python-version](../../.python-version) specifies 3.13.11, [runtime.txt](../../runtime.txt) specifies 3.13, and [App Service CI](../../.github/workflows/master_saad-ai-nutrition.yml) builds with 3.11 and can deploy from `master`. [The registry workflow](../../.github/workflows/deploy.yml) builds on `main` or `master`. |
| Existing testing | [scratch/](../../scratch) contains exploratory provider probes, some with live calls. [test_clerk.html](../../test_clerk.html) is a manual probe. The tracked tree has no ordinary automated suite, test discovery config or dependency lock. |

### Prompt provenance

Preserve exact source using the candidate Git objects. The audit and experiment manifests should store paths, symbols and immutable IDs. Do not duplicate prompt text. Use a reference to the prompt-bearing source plus a fixture-controlled digest if effective prompt verification is needed.

| Path and symbols | Candidate blob |
| --- | --- |
| [src/tools.py](../../src/tools.py) `_extract_ingredient_fn`, `_filter_based_on_restrictions_fn`, `_analyze_image_fn` | `1594d1aa7890e983c590f3ac91adc902fde12cd5` |
| [src/crew.py](../../src/crew.py) `NourishBotRecipeCrew.kickoff` | `dccdf5f76db6154ab2a5a6a89257258c939559e4` |
| [config/agents.yaml](../../config/agents.yaml) | `02e90dd0ea73b435554240babd0dc9092ac17bf9` |
| [config/tasks.yaml](../../config/tasks.yaml) | `4d75012bf54291346c386054c8785cacb412ed71` |

### Provider defaults observed in source

`LLM_PROVIDER` defaults to OpenRouter. `VISION_PROVIDER` inherits it unless overridden. [src/tools.py](../../src/tools.py) `call_llm_vision`, `call_llm_text` and `_safely_extract_content` are the relevant routing and extraction functions. Timeouts below are per attempt, not end-to-end bounds. The code does not explicitly set temperature, top-p or seed on these paths.

| Provider | Text and vision model selection |
| --- | --- |
| OpenRouter | Text defaults to `google/gemma-4-26b-a4b-it:free`, then tries `google/gemma-4-31b-it:free` and `openrouter/auto`. Vision defaults to `qwen/qwen-2-vl-72b-instruct`, then tries that ID if distinct from the configured primary, `meta-llama/llama-3.2-11b-vision-instruct`, `anthropic/claude-3-haiku`, `nvidia/nemotron-nano-12b-v2-vl:free` and `openrouter/auto`, deduplicating candidates. Both calls cap output at 1,024 tokens. Text timeout is 30 seconds and vision timeout is 20 seconds. |
| Ollama | Text defaults to `llama3.2`. Vision starts with the configured/default `llama3.2-vision` and lists `llama3.2-vision`, `llama3.2-vision:latest` and `llava` as further attempts. Requests specify nonstreaming and a 30-second timeout. |
| Gemini | Both use the configured model or `gemini-2.5-flash`, with the `gemini/` prefix and a 30-second timeout. |
| GitHub Models | Uses `gpt-4o-mini` for text and vision with a configured or default endpoint and a 30-second timeout. |
| IBM watsonx | Uses `watsonx/ibm/granite-4-h-small` for text and `watsonx/meta-llama/llama-3-2-90b-vision-instruct` for vision, with 30-second timeouts. |
| Groq | Text uses `groq/llama-3.3-70b-versatile` with a 30-second timeout. Vision routes to OpenRouter, Gemini, GitHub Models, watsonx, eligible Ollama or default OpenRouter based on configuration. It has no direct Groq vision call. |

## Dataset and evaluation requirements

Version a case manifest with case ID, input/fixture references, task category, expected behavior, optional reference output, criteria, provenance, and known limitations. Include single and multiple foods, ambiguous text or image cases, no food, dietary preferences, allergy-related constraints, recipe requests, malformed replies, and provider failures/timeouts. Include Pakistani examples only with documented image rights and defensible labels or references. A labeled local dish may support food recognition without supplying nutritional ground truth. Treat standalone text-only nutrition questions as unsupported by the observed V1 interface. Use synthetic user and billing records.

Report task completion, output validity, food recognition accuracy on labeled cases, empirical nutrition error on comparable measured portions, dietary constraint violation rate, response latency, provider failure rate, and available token/cost data. Separate fixed-response replay from an independently approved provider-backed run. Record source and harness commit, provider/model and actual fallback, prompt version, inference settings, dataset version and hash, UTC execution timestamp, runtime and resolved dependency versions.

## Existing security limitations

Record the caller-supplied identity, return-triggered fulfillment without a webhook, nontransactional JSON credit updates, shared upload path and untrusted HTML/raw-error handling as V1 defects. Characterize ordinary behavior with synthetic fixtures in isolation. The planned suite is evidence of the observed baseline and provides no production security attestation. [Threat model](../../docs/security/threat-model.md)

## Open decisions and dependencies

- All eight [ADRs](../../docs/architecture/adr/README.md) remain marked Proposed. Baseline sign-off and artifact equivalence in ADR 0008, runtime selection in ADR 0007 and CrewAI path provenance in ADR 0004 matter for this task. Proposed V2 identity, ledger, output and frontend choices do not gate isolated V1 testing.
- Local inspection found Python 3.13.9 on Windows AMD64. The active interpreter lacks Gradio, FastAPI, Stripe, Pillow, LiteLLM and CrewAI. A compatible isolated interpreter and exact dependency resolution are prerequisites. Production source, runtime, resolved dependencies and provider/model revisions remain unverified.
- Dataset rights and measured nutrition references remain open, including for Pakistani dishes. Start with generated images and approved references. Publish uncovered metrics with `unavailable` and a denominator rather than filling gaps.
- Provider-backed evaluation requires separate authorization for provider/model, eligible inputs, limits and spend. The first implementation phase can complete with the mocked evidence and an unexecuted live protocol. See the [plan](plan.md), [tasks](tasks.md) and [acceptance criteria](acceptance-criteria.md).
