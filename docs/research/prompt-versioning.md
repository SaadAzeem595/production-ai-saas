# Prompt provenance and reliability measurement

Preserve variant A at 6e3c0fe0265139cd08e8f02af4ce997c35048b17. The [V1 runbook](v1-baseline.md) and evaluation/baseline_source.py export those original templates, parsers and tools from the recorded object. Never rewrite the historical fixture or treat a strict-output experiment as a grounded nutrition variant.

The V2 controller assigns independent recognition, analysis, diet and recipe versions in src/execution.py. A SHA-256 prefix of the full stable system instructions and sorted stage schema accompanies the readable version in ai_attempt records. Increment the stage version on an intentional semantic change. Cleanup is deterministic and has no model prompt. Keep private inputs, images and dynamic tool data outside prompt manifests and logs. Freeze the model identifiers, runner, dependency versions, fixture hashes, schema digest, prompt versions, time budgets, sampling settings and cost policy per run.

## Evaluation inputs

Use `evaluation.structured.observation(terminal, attempts, mode)` for a single ordered execution. Join events by trace before calling it. Mismatched trace, workflow or schema raises an error. The returned aggregate input drops identifiers and retains only selected metrics. Preserve model and prompt versions in the separate run manifest. The caller is responsible for complete, deduplicated attempt lists.

`cache_hit_rate` counts positive reports among attempts reporting cached tokens. `cached_input_share` divides cached tokens by total input tokens for paired reports with cached counts no greater than input counts. Missing coverage or a zero denominator yields null. Neither metric establishes dollar savings.

evaluation/structured.py summarize accepts redacted observations for one workflow, schema version and run mode at a time. Join events by the server trace, attach ordered attempts and explicitly label the mode mock, replay or observation. Reject mixed groups. Supply terminal outcome, retries, fallback count, duration_ms and attempts. Each attempt includes the normalized outcome and optional input_tokens, output_tokens, cached_tokens and estimated_cost_usd. Add costs only with an approved source and documented rates. No credentials or raw samples belong in observations.

- Validity and failure rates use classified candidates. Empty, malformed and protocol failures are included. Transport errors are separate. A locally valid stage does not prove the terminal result was useful or nutritionally correct.
- Completion counts SUCCESS and PARTIAL_SUCCESS over submissions. Count expected no-food decisions separately. Recovery measures usable completion after an initially transient failure.
- Report mean, median and nearest-rank p95 elapsed time, retry and fallback incidence, available usage totals and coverage. Aggregate per-operation cost only with complete attempt cost coverage. Unknown metrics are null. Report repeated cases and uncertainty according to the [research methodology](research-methodology.md).
- Measure real nutrition accuracy only against reviewed serving-aligned labels. Replay and mock results do not establish real-world latency, reliability or accuracy.

## Cache policy

No global response cache, stored user material, Redis service or explicit paid cache creation was added. The common schema and instructions precede dynamic input. [OpenRouter](https://openrouter.ai/docs/guides/best-practices/prompt-caching), [Gemini](https://ai.google.dev/gemini-api/docs/caching) and [Groq](https://console.groq.com/docs/prompt-caching) describe provider-dependent reuse. Availability for a particular model, SDK and route must be observed. No verified cache contract is assumed for Watsonx, GitHub Models or Ollama.

Set AI_RESEARCH_MODE true and disable optional fallback unless route switching is explicitly studied. This does not disable implicit provider caching. For approved cold and warm trials record provider-reported cached input tokens, eligible tokens, rate coverage, latency, route revision and actual pricing. Keep tenant and retention controls under review. No savings estimate can be inferred from repeated mock requests.
