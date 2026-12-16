# Personalized conversational onboarding

**Status** Pending implementation approval

## Scope and integration

[app.py](../../app.py) mounts the existing Gradio Home, Nutrition Coach and Payment Dashboard tabs. The repository has no onboarding or PostgreSQL profile implementation. Add an optional Profile entry point in Gradio, backed by authenticated FastAPI endpoints. Keep all existing accounts, tabs and credit behavior. The approved implementation will depend on the [Clerk authorization](../security/server-authentication-spec.md), [PostgreSQL foundation](../architecture/supabase-persistence-spec.md), and [structured output](../architecture/structured-ai-response-spec.md) slices where applicable. Those specifications currently await implementation. Meal planning, automatic meal logging, and clinical diet recommendations are outside this slice.

## Conversation and validation

Use a versioned Pydantic draft and an explicit state machine. The model may propose typed field patches grounded in the user's current answer. The server validates each patch, decides what to ask next, handles skips and transitions, produces the summary, and controls persistence. The model receives only the current question and the minimum context necessary for free-text extraction. Use deterministic inputs for sensitive fields such as age, body measurements and target eligibility. Never infer a missing value from a name, image, prior model output or profile default. Use fixed clarification and optional skip controls if the provider fails, refuses, or produces invalid output.

| Topic | Structured capture and clarification |
| --- | --- |
| Age and profile | Age in years or skipped, optional display name and time zone. Avoid date of birth. Ask when a number is ambiguous. |
| Height and weight | Independent, voluntary measurements with explicit units and validated conversion to cm and kg. Confirm unusual values or mixed units. Either field can be skipped without blocking onboarding. |
| Activity and wellness | Explain the supported activity categories in plain language, with an uncertain option. Store selected general wellness goals, without converting a goal into an automatic calorie deficit or surplus. |
| Dietary preferences and allergies | Store dietary patterns, declared allergies, and ingredient exclusions separately. Distinguish skipped or unknown from explicitly reported none. Confirm ambiguous allergen names, treat declared allergies as hard exclusions, and keep allergies when they conflict with a favorite. |
| Favorite, disliked and cultural foods | Accept an optional list for each. Use bounded labels and deduplication. Collect cuisines the user names and avoid inferring religion or ethnicity. |
| Food budget | Optional amount, currency and period, or a user-selected qualitative range. Clarify missing currency or period before interpreting a numeric budget. |
| Cooking and meal schedule | Optional time, skill, equipment and routine preferences. Store local meal windows and an optional time zone, with clarification when labels or timing are ambiguous. |

The profile summary shows values in familiar units, clearly distinguishes skipped answers, and highlights allergies, target eligibility and unresolved ambiguities. The user can revise any answer before confirming and decline to save.

## State and API design

| State | Transition |
| --- | --- |
| `NOT_STARTED` | Account has no confirmed onboarding profile and the current tab has no active draft. Start on explicit user action. |
| `IN_PROGRESS` | The user answers, skips, clarifies or edits draft fields. A schema-valid draft with no unresolved required safety ambiguity may proceed to review. |
| `AWAITING_CONFIRMATION` | Display the canonical validated summary. Bind a short-lived preview token to the verified subject, schema version, profile revision and deterministic digest of the exact summary fields. An edit requires a new preview. |
| `COMPLETED` | Persist only after explicit confirmation of the exact preview, in one owned transaction. Subsequent editing starts a draft while the last confirmed profile stays readable. |

- `GET /api/profile` returns the caller's confirmed profile or a safe empty state. `POST /api/onboarding/turn` validates a bounded draft and answer, and returns updated draft/state or a clarification. `POST /api/onboarding/preview` computes the canonical summary and confirmation token. `POST /api/onboarding/confirm` verifies the current principal, expiry, matching digest and expected profile revision, then saves atomically. The profile editor uses the same preview and confirmation contract.
- Keep the unconfirmed draft in per-tab memory. Refresh, tab close and sign-out discard it. Save neither raw conversation nor draft values server-side before consent. Revalidate the draft on each turn and on confirmation. A preview token carries binding and expiry data without embedding sensitive answers. Conflicting concurrent confirmations fail with a reload action. Repeated confirmation of an already accepted revision can return the existing saved profile without applying another edit.
- Use the authenticated owner's internal user ID for every query and mutation, with the same origin and CSRF controls as the shared Clerk boundary. Reject caller-supplied owner IDs. Ensure private responses use no-store semantics. Validate untrusted strings and escape UI output. Keep measurements, health disclosures, allergy details and conversations out of application and provider logs.

## PostgreSQL and deterministic targets

- Extend the proposed `user_profiles` storage for nullable structured fields and a profile revision. Reuse `dietary_preferences`, `user_allergies`, `excluded_ingredients`, and `nutrition_goals` from the foundation. Add only the fields or owned relations needed for preferences and schedules. Persist the confirmed profile, exclusions, completion metadata and target provenance together. Use additive migrations and verify existing accounts can sign in and start onboarding without any profile backfill.
- Propose a versioned general adult maintenance energy estimate derived from the 2023 *Dietary Reference Intakes for Energy*. Before coding, verify the original equations, population applicability, units and activity mappings, then turn published worked examples into fixtures. Inputs must be voluntarily confirmed. If an equation requires an additional sex-specific input, explain why and allow skipping. Never infer it. Time, currency or metric conversions are deterministic. [Dietary Reference Intakes for Energy](https://doi.org/10.17226/26818)
- Return an unavailable result when required inputs are absent, activity remains ambiguous, or the person is outside the approved method's scope. Support profile completion without a target. For underage or medically complex scenarios, pregnancy/lactation, or requests for therapeutic or disordered-eating-related targets, provide neutral guidance to a qualified professional and suppress personalized numbers. Use a minimal eligibility answer rather than detailed medical history. Compute only supported targets from reviewed deterministic methods, with method version, units and estimate labels. No model-generated calorie or nutrient targets.

## Implementation plan and acceptance

1. Verify the authoritative equation source and approve the eligibility and target contract. Confirm target fields, privacy/retention policy, and dependency readiness for the authenticated PostgreSQL boundary.
2. Add typed input, draft and profile schemas, the deterministic state controller and scoped LLM extraction. Implement explicit skip, clarification, provider-failure fallback, summary binding, transactional confirmation, and optimistic concurrency. Add migrations and repositories over the approved foundation.
3. Add a Profile view to current Gradio with keyboard-operable conversation and form controls. Show the summary and require a separate confirmation action. Exercise existing tabs, sign-out between users, and the completed profile editor.
4. Add unit tests for all transitions and forbidden transitions, skips, ambiguity, unit and activity conversions, conflicts, fabricated fields, prompt injection, out-of-scope target requests and published calculation fixtures. Add API and real isolated PostgreSQL tests for invalid credentials, cross-user requests, preview tampering, stale edits, repeat confirmations, transaction rollback and data isolation. Mock model responses in automated tests.
5. Confirm that all requested fields can be collected or skipped, raw drafts cannot create profile records, summary revisions bind to confirmation, both new and existing accounts keep their identity, and no meal planning flows are introduced.

## Manual verification scenarios

- As an existing test user, open Profile, answer with mixed units, clarify an ambiguous measurement and schedule, verify allergy exclusions and confirm. Reload and confirm the saved view, while the existing nutrition and billing tabs still work.
- As a second test user, skip all optional fields, review the summary, cancel, and verify a fresh session has no saved profile. Complete without a target, then edit and confirm a favorite or excluded food.
- Use an incomplete target input and an out-of-scope eligibility answer. Verify onboarding can finish and no numeric target appears. Use an approved adult fixture and confirm exact deterministic output and method label.
- Open two tabs and confirm one edit. Verify a stale preview in the second tab cannot overwrite it. Sign out before submitting another preview, and make sure a different test account cannot reuse the original token or see the profile.
- Exercise provider refusal, invalid extraction and outage. Confirm structured controls and optional skips still allow progression without invented answers.
