# Proposed V2 relational model

**Implementation boundary:** Task 03 creates only `users` and schema security/migration metadata. Every other entity is a future design contract subject to the owning task's review. Task 04 owns finance at M2/M3. Other owners below reference the named feature specifications because later task numbers and scheduling can change.

All columns named in the tables are required unless marked optional. Use UUIDs for surrogate keys, `timestamptz` for instants, and `date` for local calendar boundaries. Quantities and nutrients use finite decimals and explicit canonical units. A missing measurement stays unknown. A zero is a known value. PK and unique constraints create their own indexes. Each table lists additional proposed indexes. Add supporting indexes for remaining FK lookups where existing keys do not cover them. Record timezone and method/version when these affect reproducibility.

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : has
    USERS ||--o{ DIETARY_PREFERENCES : sets
    USERS ||--o{ FOOD_ALLERGIES : declares
    USERS ||--o{ EXCLUDED_INGREDIENTS : excludes
    USERS ||--o{ NUTRITION_GOALS : sets
    NUTRITION_GOALS ||--o{ NUTRITION_TARGETS : specifies
    FOOD_DATA_PROVENANCE ||--o{ FOOD_COMPOSITION : supplies
    FOOD_COMPOSITION ||--o{ FOOD_NUTRIENT_VALUES : measures
    FOOD_COMPOSITION ||--o{ SERVING_SIZES : defines
    USERS ||--o{ MEAL_LOGS : owns
    MEAL_LOGS ||--o{ MEAL_LOG_ITEMS : includes
    FOOD_COMPOSITION o|--o{ MEAL_LOG_ITEMS : references
    MEAL_LOG_ITEMS ||--o{ NUTRITION_SNAPSHOTS : preserves
    USERS ||--o{ MEAL_PLANS : owns
    MEAL_PLANS ||--o{ MEAL_PLAN_ITEMS : contains
    USERS ||--o{ SAVED_RECIPES : saves
    SAVED_RECIPES o|--o{ MEAL_PLAN_ITEMS : supplies
    USERS ||--o| CREDIT_ACCOUNTS : holds
    CREDIT_ACCOUNTS ||--o{ CREDIT_LEDGER_ENTRIES : records
    USERS o|--o{ PAYMENT_EVENTS : associates
    USERS ||--o{ IDEMPOTENCY_RECORDS : scopes
    USERS ||--o{ WEEKLY_NUTRITION_REPORTS : receives
    FOOD_DATA_PROVENANCE o|--o{ NUTRITION_FACTS : supports
    USERS ||--o{ USER_ACHIEVEMENTS : earns
    ACHIEVEMENT_DEFINITIONS ||--o{ USER_ACHIEVEMENTS : defines
```

## Identity and personalization

| Entity and purpose | Keys, fields and indexes | Ownership, time and retention | Milestone |
| --- | --- | --- | --- |
| **users** maps verified identities | UUID `id` PK with database default. Nonempty canonical `clerk_issuer` and `clerk_subject`, unique as a pair. No FKs or additional indexes. | Private identity role. Immutable mapping and `created_at` set by database. Keep while account exists, with approved deletion and retention policy before live identity writes. | **Task 03** |
| **user_profiles** stores personal settings | `user_id` PK/FK to users. Optional locale, time zone and display name as explicitly needed. | Owner only. Created/updated times. Purge personal details on approved account removal. | Onboarding/user context |
| **dietary_preferences** stores positive preferences | PK `(user_id, preference_code)`, user FK, controlled code. | Owner only. Created time. Remove on withdrawal or account removal. | Onboarding/user context |
| **food_allergies** stores explicit safety exclusions | PK `(user_id, allergen_code)`, user FK, controlled code. Optional user-confirmed severity code if approved. | Owner and explicitly authorized services. Created/updated times. Sensitive data. Remove on withdrawal or account removal. | Onboarding/user context |
| **excluded_ingredients** stores non-allergy exclusions | PK `(user_id, ingredient_key)`, user FK, normalized key, optional display label. | Owner only. Created time. Remove on withdrawal or account removal. | Onboarding/user context |
| **nutrition_goals** versions goal intent | UUID PK, user FK, unique `(user_id, id)` and `(user_id, effective_from)`. Required goal code and effective date, optional effective end date with ordering check. Avoid overlapping active periods by constraint or serialized updates. | Owner only. Created time. Retain versions needed to explain historical targets, subject to owner deletion policy. | Onboarding / tracking |
| **nutrition_targets** versions numeric targets | PK `(goal_id, nutrient_code)`, composite FK `(user_id, goal_id)` to owned goal. Required finite nonnegative value and canonical unit per code. Index `(user_id, goal_id)`. | Owner only. Calculated time and method/version. Explicit missing targets use absent rows. Retain with associated goal under owner policy. | Onboarding / tracking |

## Nutrition intelligence

| Entity and purpose | Keys, fields and indexes | Ownership, time and retention | Milestone |
| --- | --- | --- | --- |
| **food_data_provenance** records source release and licensing | UUID PK, unique `(source_code, source_revision)`. Required license reference, optional link/content checksum when supplied. | Shared catalog, ingestion writers only. Imported time, optional upstream publication time. Retain attribution and referenced versions per license. | Nutrition knowledge engine |
| **food_composition** identifies food per source version | UUID PK, provenance FK, unique `(provenance_id, source_record_id)`. Required normalized label and positive basis mass, normally 100 g. Index normalized search key according to retrieval needs. | Shared catalog. Created time. Supersede with new source version. Preserve referenced rows and archived provenance as license permits. | Nutrition knowledge engine |
| **food_nutrient_values** stores nutrient amounts on composition basis | PK `(food_id, nutrient_code)`, composition FK. Required canonical nutrient unit and finite nonnegative value. Missing source values have no row. | Shared catalog. Imported time or inherited release timestamp. Keep with composition version. | Nutrition knowledge engine |
| **serving_sizes** converts a portion to mass | UUID PK, composition FK, unique `(food_id, serving_code)`. Required label and positive gram mass. | Shared catalog. Imported time. Preserve referenced composition-level versions. | Nutrition knowledge engine |

## Tracking and meal planning

| Entity and purpose | Keys, fields and indexes | Ownership, time and retention | Milestone |
| --- | --- | --- | --- |
| **meal_logs** stores confirmed meals | UUID PK, user FK, unique `(user_id, id)`. Required local zone and eaten/confirmed times. Index `(user_id, eaten_at)`. | Owner only. Created/updated times. Retain until user deletion or approved aging policy. | Daily nutrition tracking |
| **meal_log_items** stores confirmed food inputs | PK `(meal_log_id, position)`, unique `(user_id, meal_log_id, position)`, composite FK to log. Label required, optional composition FK and positive grams if known. Index optional composition FK. | Owner via composite FK. Created time. Delete with meal under approved policy. | Daily nutrition tracking |
| **nutrition_snapshots** preserves calculated history | PK `(meal_log_id, position, revision)`, composite owner/item FK. Required method/version, immutable versioned nutrient payload and estimate provenance. Index owner/item FK if needed. | Owner only. Calculated time. Corrections add a revision. Retain with log so catalog changes cannot rewrite history. | Daily nutrition tracking after output contract review |
| **meal_plans** stores plan periods | UUID PK, user FK, unique `(user_id, id)`. Required dates with start ≤ end and plan time zone. Index `(user_id, start_date)`. | Owner only. Created/updated times. Retain per plan history and account removal policy. | Meal planning |
| **meal_plan_items** schedules meals and optional recipe | PK `(plan_id, plan_date, position)`, composite owner FK to plan and optional composite owner FK to saved recipe. Required label. Check date within plan in the service transaction. Index `(user_id, recipe_id)`. | Owner only. Created/updated times. Delete with plan. Preserve a usable entry if optional recipe is deleted. | Meal planning |
| **saved_recipes** stores approved recipe copies | UUID PK, user FK, unique `(user_id, id)`. Required title, versioned ingredient and instruction snapshot, optional source reference. Index `(user_id, updated_at)`. | Owner only. Created/updated times. Delete per owner policy. Versions follow output contract. | Meal planning after structured outputs |

## Finance

| Entity and purpose | Keys, fields and indexes | Ownership, time and retention | Milestone |
| --- | --- | --- | --- |
| **credit_accounts** projects available credits | User PK/FK. Required nonnegative integer balance and separately approved reservation fields. No additional index for initial account lookup. | Owner reads through a scoped service. Financial role writes. Created/updated times. Restrict deletion while reconciled financial records are retained. | Task 04 / M2 |
| **credit_ledger_entries** records auditable effects | UUID PK, credit-account FK. Nonzero signed effect and approved reason. Unique `(user_id, operation_key, entry_type)`, one-time partial uniqueness for starter grant, index `(user_id, created_at)`. Optional reversal reference with same-account constraint. | Billing/spend role appends. No runtime update/delete. Created time. Retain per approved financial schedule, with compensating entries for corrections. | Task 04 / M2 |
| **payment_events** records verified receipts/outcomes | UUID PK, optional user FK until ownership is resolved, unique `(provider, account, live_mode, external_event_id)`. Required type/status and optional verified external object reference. Index account/mode/object and linked user+time. | Billing role only. Received and optional processed times. Keep minimal normalized evidence and retention-approved identifiers. Separate Checkout-order and fulfillment uniqueness belongs to Task 04. | Task 04 / M3 |
| **idempotency_records** identifies repeatable operations | PK `(user_id, operation_type, operation_key)`, user FK. Required canonical request digest and state, optional outcome reference. Index expiry for operational cleanup. | Owner-scoped operation service only. Created/expiry and optional completion times. Keep through approved retry/reconciliation window. Permanent grant uniqueness stays in ledger/fulfillment records. | Task 04 / M2–M3 |

## Analytics and engagement

| Entity and purpose | Keys, fields and indexes | Ownership, time and retention | Milestone |
| --- | --- | --- | --- |
| **weekly_nutrition_reports** materializes reproducible summaries | UUID PK, user FK, unique `(user_id, local_week_start, timezone, revision)`. Required calculation version, coverage and versioned aggregate values. No separate index for owner/week lookup. | Owner only, generated by report service. Generated and period times. Purge or rebuild with approved tracking retention. | Tracking / engagement |
| **nutrition_facts** stores curated user-facing facts | UUID PK, optional provenance FK, unique `(fact_code, revision, locale)`. Required text, review state and reviewed citation before publishing. Index locale/publication. | Shared content, editorial writer. Created, optional reviewed/published/retired times. Retain citation and revision record. | Knowledge engine / engagement |
| **achievement_definitions** stores award definitions | PK `(achievement_code, revision)`. Required rule version and display data. Index active definitions by code if needed. | Shared content, controlled writers. Created and optional retirement times. Preserve versions referenced by awards. | Engagement |
| **user_achievements** records awards | PK `(user_id, achievement_code)` for one award per code, user FK and composite FK to approved definition version. Optional minimized evidence reference. Index `(user_id, awarded_at)`. | Owner reads, trusted award service writes. Required award time. Public visibility and repeat awards need separate approval. Remove with owner data under retention policy. | Engagement |

Use owner predicates and owner-aware composite foreign keys for deferred user-owned joins. Review FK deletion behavior individually before enabling dependent features. See the [onboarding](../product/onboarding-spec.md), [tracking](../product/daily-nutrition-tracking-spec.md), [meal planning](../product/meal-planning-spec.md), [knowledge engine](nutrition-knowledge-engine-spec.md) and [financial](../security/credit-ledger-stripe-spec.md) specifications.
