# Task 05 | Evidence and prerequisites

Historical pre-integration assessment. See [current status](handoff.md). At planning time local feature/structured-outputs and the locally recorded develop tip are 35db18d. Task 04 is available separately at d018abf on feature/transactional-credits. Paths below refer to that integration snapshot unless explicitly marked HEAD. Inspect with git show d018abf:<path>. No merge or current remote PR status is assumed.

## Why the base matters

- HEAD app.py:21–43 accepts clerk_user_id in analyze_food and calls credits_manager.deduct_credit. That is the legacy JSON path. The current checkout lacks the protected bridge, ledger and evaluation harness. Building here could reintroduce client identity or double charging.
- At d018abf app.py submit_analysis protects POST /api/analyze. analyze_food validates the image, uses a private temporary JPEG, verifies Clerk, calls Credits.reserve, rechecks the session and calls Credits.capture before constructing the workflow. A failed recheck releases the hold. The finally block calls Credits.operate with a narrow outcome. A captured failure stays charged. The UUIDv4 header read by credits_manager.intent is client-provided and scoped to the verified owner and a keyed input digest. Use a separate server-generated trace identifier.
- database/migrations/versions/0002_billing.py restricts reservation outcomes. AI outcomes cannot simply be written into that column. Tests in tests/database/test_billing.py cover competing spends, fence recovery, transaction rollback, independent processes and replay. tests/security/test_bridge.py covers the bridge, HTML escaping, session expiry, image isolation and test_bad_provider_is_charged_once. tests/security/test_browser.cjs is a separate browser check. The earlier 138-test result is Task 04 evidence only.
- Read AGENTS.md, docs/product/PRD.md P4, roadmap M4, docs/architecture/current-architecture.md, migration-strategy.md and the ADR index alongside the actual code. At d018abf ADR 0002 records implementation approval with hosted gates pending. ADRs 0001 and 0003–0008 are marked proposed. In particular 0004 and 0005 guide this draft. Do not represent their status as approved. The older structured-ai-response-spec.md describes eight outcomes, a legacy spend and a recommendation schema. Extend outcomes explicitly, follow the Task 04 spend and defer meal recommendations outside this milestone.

## What actually runs

src/crew.py conditionally imports CrewAI, sets HAS_CREWAI and replaces a cache-breakpoint helper when import succeeds. BaseNourishBotCrew.crew returns the runner. Both kickoff methods run Python calls directly. CrewOutput stores json_dict, a dictionary under pydantic and raw text. A populated property is not proof of model validation. config/agents.yaml and config/tasks.yaml describe ingredient_detection, dietary_filtering, nutrient_analysis and recipe_suggestion agent/task pairs. The active flow does not assemble those YAML definitions into CrewAI Task objects. The effective instructions are inline in src/tools.py and src/crew.py. Preserve V1 text by source reference only.

| Stage | Existing arguments and return path | Reliability risk |
|---|---|---|
| Recipe vision | NourishBotRecipeCrew.kickoff reads uploaded_image and dietary_restrictions. ExtractIngredientsTool.extract_ingredient calls _extract_ingredient_fn(image_input), validate_and_preprocess_image and call_llm_vision. Returns a comma-separated string or sentinel. | is_empty_or_refusal_response collapses distinct cases. URL, path and base64 preprocessing plus permissive **kwargs are unsafe as a model-controlled interface. |
| Cleanup | FilterIngredientsTool.filter_ingredients calls _filter_ingredients_fn(raw_ingredients). Local string cleanup produces joined names. | Splitting or filtering can lose ambiguity or all detected items. |
| Optional diet | DietaryFilterTool.filter_based_on_restrictions calls _filter_based_on_restrictions_fn(ingredients, dietary_restrictions) and call_llm_text when restrictions exist. Returns lowercase text. | A generated list can add ingredients, omit constraints or conflate no match with no food. |
| Generation | Recipe kickoff sends compliant ingredients to call_llm_text, accepts recipes, recipe_suggestions or a single title and can reconstruct prose. Heuristics reject some empty-fridge artifacts. | No typed ingredient provenance. A recipe-shaped fallback can hide a failed response. |
| Analysis | NourishBotAnalysisCrew.kickoff sends uploaded_image via NutrientAnalysisTool.analyze_image and _analyze_image_fn(image_input) to a single vision call. _parse_json returns a candidate for CrewOutput. | No separate recognition call or grounded calculation. Missing quantities, incompatible units and plausible-looking wrong numbers can survive. |

src/models.py defines Recipe, RecipeSuggestionOutput, VitaminInfo, MineralInfo, NutrientBreakdown and NutrientAnalysisOutput. Flattened dictionaries and loose strings accommodate provider schema limitations. Imports alone do not enforce them. BaseNourishBotCrew._parse_json searches fences, wrappers and fragments. _extract_recipes_from_text interprets prose. ui/__init__.py extract_crew_output_dict accepts multiple representations, format_recipe_output and format_analysis_output include raw or default paths. Task 04 improves escaping and shape checks but ui/secure_browser.js still inserts server HTML. Validate before rendering and preserve escaping.

## Adapter inventory

src/tools.py reads LLM_PROVIDER (default openrouter) and VISION_PROVIDER (inherits text selection). These are source defaults, not an assertion about configured secrets, deployed models, region, capability, availability or price. Ollama uses requests against /api/chat. Other paths use litellm.completion. The Task 01 Windows lock records crewai 1.15.52, litellm 1.113.5 and pydantic 2.12.5. requirements.txt specifies ranges. Verify the actual runtime before implementation.

| Route | Text | Vision and routing |
|---|---|---|
| OpenRouter | OPENROUTER_MODEL defaults to google/gemma-4-26b-a4b-it:free, then google/gemma-4-31b-it:free and openrouter/auto | OPENROUTER_VISION_MODEL defaults to qwen/qwen-2-vl-72b-instruct. Candidates include that model, meta-llama/llama-3.2-11b-vision-instruct, anthropic/claude-3-haiku, nvidia/nemotron-nano-12b-v2-vl:free and openrouter/auto. |
| Gemini | GEMINI_MODEL defaults to gemini-2.5-flash | Same setting for vision |
| GitHub Models | gpt-4o-mini | gpt-4o-mini via configured endpoint |
| Groq | groq/llama-3.3-70b-versatile | Existing code reroutes by credential presence to OpenRouter, Gemini, GitHub, Watsonx or local Ollama. |
| Watsonx | watsonx/ibm/granite-4-h-small | watsonx/meta-llama/llama-3-2-90b-vision-instruct |
| Ollama | OLLAMA_MODEL defaults to llama3.2 | OLLAMA_VISION_MODEL defaults to llama3.2-vision, with repeated/default candidates including llama3.2-vision:latest and llava. Local path guarded on Vercel. |

OpenRouter vision sets 20 seconds per candidate. Most other requests set 30 seconds. Legacy URL image fetching uses 15 seconds. Candidate loops and broad exception handling have no shared operation budget. Some routing infers errors from exception strings and may log details. _safely_extract_content can promote reasoning, refusal text or the first tool arguments/name to ordinary text. Ollama accesses message content directly. No evidence establishes an explicit end-to-end timeout, uniform Retry-After handling or one retry owner.

## Failure evidence and research limits

- Git history 7fb6c27 addresses regional OpenRouter 403 errors, cfc6d21 addresses shelves and empty fridges, and 6e3c0fe addresses conversational refusals and fabricated empty-fridge recipes. These are historical fixes, not measured incident rates.
- tests/regression/test_workflows.py exercises empty payloads, absent choices, whitespace, fallback, timeout exhaustion, parser recovery, ingredient cleanup, optional diet and rendering. Additional cases needed include actual message.content=None with valid calls, refusal plus content, malformed nested values, 401/429, endpoint incompatibility and invalid generated arguments. Incorrect nutrient estimates are a quality risk. No measured error rate or verified provider incident count was established.
- docs/research/research-methodology.md, v1-baseline.md and baseline-limitations.md distinguish replay from observations. Variant A is 6e3c0fe0265139cd08e8f02af4ce997c35048b17. evaluation/baseline_source.py exports it in isolation. evaluation/runners/replay.py uses run_case, assess and metadata for a 13-case replay dataset. evaluation/scoring.py includes recognition, nutrition_errors, dietary, latency, usage and summarize. Preserve A and the existing B/C/D research definitions. A contract-only experiment needs its own label.
- docs/security/threat-model.md applies across Clerk, upload processing, provider egress, browser rendering and diagnostics. Treat images, embedded instructions, restrictions, model responses, metadata and future retrieved content as untrusted. No raw prompts, user records, environment values or images were needed for this report.
