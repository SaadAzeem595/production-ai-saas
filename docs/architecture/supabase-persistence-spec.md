# Supabase PostgreSQL persistence foundation

**Status** Pending implementation approval

The approved [Task 03 package](../../specs/003-database-foundation/spec.md) implements only the identity foundation and uses a single Alembic migration history. The broader initial schema and Supabase CLI workflow below are retained as prior design proposals. Use the [implemented migration procedure](database-migrations.md) for the application schema.

## Repository findings and scope

[credits_manager.py](../../credits_manager.py) manages the JSON credit store. [app.py](../../app.py) uses it for the credit balance, analysis charging and payment return. The inspected runtime paths and dependencies contain no PostgreSQL client, ORM, migration directory or existing Supabase integration. [src/models.py](../../src/models.py) defines AI response models and remains the reference for saved recipe payloads. The [database ADR](adr/0001-database-selection.md) on disk is marked Proposed. This specification applies the requested Supabase direction to the persistence foundation.

Add migrations, repository code and isolated integration tests. Keep the existing V1 runtime on its current persistence path until the separately approved [cutover](migration-strategy.md). Clerk verification and web entry-point wiring depend on [ADR 0002](adr/0002-authentication-authorization.md) and the pending authentication implementation. Financial cutover, the JSON import, live Stripe integration, automated achievement rules and end-user features stay outside this slice.

## Schema

Use explicit SQL migrations in `supabase/migrations/`. Use internal UUID identifiers, `timestamptz` for events, calendar dates for meal plans, decimal quantities and nutrition values with defined units, and integer credits. The table names and constraints below are the proposed migration contract.

| Table | Keys, constraints and meaning |
| --- | --- |
| `users` | UUID PK and unique nonempty Clerk `(issuer, subject)`. Store the creation timestamp. Identity mapping is server-managed. |
| `user_profiles` | `user_id` PK and FK to `users`. Store optional display name and time zone. Avoid duplicating Clerk contact details. |
| `dietary_preferences` | PK `(user_id, preference_code)` with a user FK. Use a controlled set of codes. |
| `user_allergies` | PK `(user_id, allergen_code)` with a user FK. Allergen codes represent hard exclusions in consuming services. |
| `excluded_ingredients` | PK `(user_id, ingredient_key)` with a user FK. Use normalized ingredient keys with optional display labels. |
| `nutrition_goals` | PK `(user_id, effective_from)` with a user FK. Store nonnegative daily kcal and gram targets. A dated record applies until superseded. |
| `food_composition` | UUID PK and unique `(source_code, source_record_id, source_revision)`. Store food label and nutrient amounts on an explicit per-100-g basis, with nonnegative values and nullable unreported nutrients. Treat corrections as new source revisions to preserve historical references. |
| `meal_logs` | UUID PK, user FK and unique `(user_id, id)` for owner-safe child references. Store eaten time and confirmation time. Repository creation requires recorded user confirmation. |
| `meal_log_items` | PK `(meal_log_id, position)` and composite FK `(user_id, meal_log_id)` to the owned parent. Store label, optional food composition reference and positive measured mass when known. Store optional historical nutrition values with estimate provenance. |
| `meal_plans` | UUID PK, user FK and unique `(user_id, id)`. Enforce start date on or before end date. |
| `meal_plan_items` | PK `(meal_plan_id, plan_date, position)` and composite FK to the owned plan. Store meal date, label and optional owned saved-recipe reference enforced by composite FK. Validate plan date against the parent range in the transactional repository and consider a DB constraint trigger if other writers are introduced. |
| `saved_recipes` | UUID PK, user FK and unique `(user_id, id)`. Store title and a versioned, validated snapshot of ordered ingredients and instructions. |
| `credit_accounts` | `user_id` PK and FK to `users`. Constrain available balance to nonnegative integer and open accounts at zero. Starter-credit eligibility is a separate operation governed by the charging policy. |
| `credit_ledger_entries` | UUID PK and credit-account FK. Require nonzero signed delta, an allowed reason, and a unique business operation per account and entry type. Use a partial unique index for the one-time starter grant when implemented. Forbid runtime UPDATE/DELETE. Corrections use compensating entries. |
| `payment_events` | UUID PK and unique `(provider, provider_account, live_mode, external_event_id)`. Optional user FK for classified records. Store event type, processing disposition, external object reference and timestamps. Restrict writes to the billing role, and retain minimal normalized event fields. Future fulfillment also needs uniqueness per Checkout Session. |
| `user_achievements` | PK `(user_id, achievement_code)` with a user FK and award time. Keep award writes backend-controlled. |

Use owner-and-time indexes for meal logs, meal plans, saved recipes and ledger history. Add an owner/history index for linked payment events, a provider-object lookup for event reconciliation and supporting indexes for foreign keys that primary or unique indexes do not already cover. Use domain constraints for bounds, required text and recipe shape. Restrict user deletion while retained financial history exists. Define deletion and anonymization policy before exposing account removal.

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : has
    USERS ||--o{ DIETARY_PREFERENCES : records
    USERS ||--o{ USER_ALLERGIES : declares
    USERS ||--o{ EXCLUDED_INGREDIENTS : excludes
    USERS ||--o{ NUTRITION_GOALS : sets
    USERS ||--o{ MEAL_LOGS : confirms
    MEAL_LOGS ||--o{ MEAL_LOG_ITEMS : contains
    FOOD_COMPOSITION o|--o{ MEAL_LOG_ITEMS : describes
    USERS ||--o{ MEAL_PLANS : owns
    MEAL_PLANS ||--o{ MEAL_PLAN_ITEMS : contains
    USERS ||--o{ SAVED_RECIPES : saves
    SAVED_RECIPES o|--o{ MEAL_PLAN_ITEMS : supplies
    USERS ||--o| CREDIT_ACCOUNTS : holds
    CREDIT_ACCOUNTS ||--o{ CREDIT_LEDGER_ENTRIES : records
    USERS o|--o{ PAYMENT_EVENTS : may_own
    USERS ||--o{ USER_ACHIEVEMENTS : earns
```

## Ownership and data access

- Keep application and financial tables in a private schema outside the Data API's exposed schemas. Revoke default access from `PUBLIC` and browser roles. Provision separate roles for migrations, identity mapping, user data access and financial operations. Runtime roles must be non-owner and lack `BYPASSRLS`. Keep database credentials on the service and migration runner. The proposed direct SQL path uses no Supabase service-role API key. [Supabase RLS](https://supabase.com/docs/guides/database/postgres/row-level-security)
- Resolve the internal user ID from verified Clerk issuer/subject in an explicit server identity boundary. Tenant repositories take the verified principal and derive owner IDs from it. Use parameterized SQL and a transaction-scoped internal owner context for the user-data role. Use RLS `USING` for reads and ownership checks through `WITH CHECK` for inserts and updates. A missing owner context denies protected access. Always constrain repository queries by owner and use composite foreign keys for owned relations. The database context trusts the backend connection and is defense in depth. [PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html)
- Grant the user role catalog read access and owner-scoped achievement and balance reads where supported. Reserve writes to catalog, awards, balances, ledger entries and payment events for their designated service roles. Expose an internal ledger write primitive that locks the account, checks operation identity and updates the balance and append-only ledger in one transaction. Billing policies and provider calls belong to later integration work.
- Use a supported PostgreSQL driver compatible with the tested runtime, with explicit transactions and small repositories grouped by identity, nutrition, and finance. Select connection and pool configuration through a staging connectivity test. Verify transaction context does not leak between sequential users of a pooled connection. [Supabase connections](https://supabase.com/docs/guides/database/connecting-to-postgres)

## Implementation and acceptance plan

1. Create migrations for keys, constraints, indexes, roles, grants and RLS. Validate from an empty disposable local Supabase database and then repeat the deployment flow against a second disposable instance. Capture the PostgreSQL, driver and migration-tool versions.
2. Implement parameterized repositories and explicit transaction boundaries without changing V1 routes. Use a dedicated test configuration, synthetic Clerk principals and nonproduction data. Add fixtures for the approved nutrient units and owned cross-table relationships.
3. Run real PostgreSQL integration tests for all migration objects, owner-scoped reads and writes, absent owner context, pool reuse, cross-owner foreign keys, forbidden role operations, unique and check constraints, missing nutrient data and historical references. Verify concurrent credit operations and duplicate event recording when those operations are exposed. Exercise transaction rollback and compare projected balances with ledger sums.
4. Document local, staging and production settings, migration and rollback paths, and evidence. The slice is complete when the diagram matches the migration, user-data tests use non-owner roles, all tests target a disposable database, and the application still uses its existing V1 data path.

## Proposed commands and recovery

| Environment | Migration workflow |
| --- | --- |
| Local development | From the repository root, start the disposable stack with `supabase start`. Apply the committed history with `supabase db reset --local` on a new disposable database and run the integration suite using a local test DSN. Local reset recreates the database. |
| Staging | Use a separate staging project and an approved runner. Verify the project ref, run `supabase db push --dry-run` against that target, then apply with `supabase db push` in a separately authorized stage. Rehearse backup and restore with synthetic data. |
| Production | Use a distinct project, credentials, TLS connection settings and explicit release authorization. Use the reviewed staging-tested migration artifact and verify migration history, backup checkpoint and target project before any write. |

Use separate runtime and migration DSNs and a dedicated disposable test DSN. Obtain secret values from environment-specific secret storage. For rollback in a disposable environment, recreate or restore and replay the known migrations. For a release, prefer rolling back to a compatible application revision with the additive schema retained, then use a reviewed forward fix. For data recovery, restore into isolation, verify retained records and coordinate financial replay before reopening writes. [Supabase migration workflow](https://supabase.com/docs/guides/local-development/database-migrations)

## Unresolved decisions

- Supabase project refs, region, PostgreSQL major, plan, TLS and pool mode, credentials provisioning, and recovery targets.
- Approved food-composition source and license, taxonomy for dietary and ingredient data, and provenance for manual estimates.
- Retention, anonymization and deletion rules for nutrition data, profiles and financial records.
- Exact achievement catalog, charging semantics and operational procedures for provider reconciliation. The schema stores records and future business rules require separate review.
- Scope of future migration artifacts for Checkout orders, analysis job records, and legacy JSON provenance under [ADR 0003](adr/0003-credit-and-payment-migration.md).
