# Daily nutrition tracking

**Status** Pending implementation approval

## Current state and scope

[app.py](../../app.py) mounts Gradio and exposes the existing FastAPI credit and Checkout routes. The inspected branch has no meal tracking routes, verified server-side identity implementation, PostgreSQL migrations, persisted user profiles or deterministic food calculation engine. The new diary depends on the pending [Clerk authorization](../security/server-authentication-spec.md), [Supabase persistence](../architecture/supabase-persistence-spec.md), [onboarding](onboarding-spec.md), and [nutrition engine](../architecture/nutrition-knowledge-engine-spec.md) slices. Implement against those shared interfaces once approved. Keep V1 workflows and billing accessible. This slice includes day-level totals and diary history. Weekly insights remain outside scope.

## Logging and dashboard

- Add a Nutrition Diary entry point to the existing Gradio interface. Show a date selector and the active time zone, daily estimated calories and macros, target and remaining amounts where available, and entries grouped into breakfast, lunch, dinner and snack. Provide accessible controls for search, quantity/unit, edit and delete. Offer separate empty, incomplete, unavailable and error states. A unit or total omitted by the catalog must not appear as zero intake.
- Manual logging uses the shared food search tool, followed by explicit selection of a food revision and a quantity with units or an approved serving. Compute the preview and saved snapshot through the deterministic nutrition engine.
- Natural-language logging uses a model to propose food labels, quantities, units and category. Resolve those labels against the catalog, validate evidence and ask the user to resolve ambiguity, missing quantities or incompatible units. Treat model content as untrusted and discard its nutrient claims. Show resolved items, serving quantities, local meal time and computed estimates. Require a separate confirmation action before creating any AI-originated meal. Editing a preview invalidates the old confirmation.
- Refresh the affected date after successful create, edit or delete. Moving a meal to a different date updates both day views. Make historic dates available through the same diary and a paginated day-level history. Food diary entry remains available to existing authenticated accounts that skipped onboarding. Display missing-target state and ask the user to confirm a time zone before saving if none is configured.

## API contract

Use a versioned FastAPI router under `/api/v2`. The authenticated principal supplies ownership. Reject incoming owner IDs and nutrient totals. Use bounded date ranges, stable pagination and private no-store responses.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/v2/foods` | Reuse the shared food-catalog search interface, with bounded queries and resolved revision IDs. |
| `POST /api/v2/meals/preview` | Return an unsaved manual or natural-language draft with calculated nutrient snapshots or clarifications. For a complete AI draft, issue a short-lived, owner-bound confirmation token over the exact reviewed payload and resolved source revisions. |
| `POST /api/v2/meals` | Create an owned meal from validated items. Require an idempotency key. For an AI-originated draft, verify the confirmation token, owner, expiry and payload digest. Record confirmation in the same transaction as the meal and items. |
| `GET /api/v2/meals` | Return the caller's diary for a local date or bounded date range, with stable date/time/id ordering. |
| `PATCH /api/v2/meals/{id}` | Edit only the caller's meal. Require the current revision. Recalculate snapshots only for changed food or portion inputs. Use confirmed review for any new AI-generated items or estimates. |
| `DELETE /api/v2/meals/{id}` | Delete the caller's meal and items in one transaction, subject to the approved retention policy. Exclude the entry from totals immediately. |
| `GET /api/v2/nutrition/daily` | Return one local day's nutrition totals, coverage, effective targets and remaining amounts. |
| `GET /api/v2/nutrition/history` | Return paginated daily totals and coverage over a bounded range. No weekly aggregation or insight generation. |

Return `401` for missing/invalid authentication, `404` for another account's meal or a missing meal, `409` for an idempotency key reused with a different payload, and a precondition failure for a stale edit. Use the same-origin authentication and CSRF contract. The model and its tools have no persistence credentials or write capability.

## Storage and repeat-safe writes

- Extend the planned `meal_logs` parent and owner-safe `meal_log_items` with constrained meal category, UTC event time, captured IANA time zone and local diary date, confirmation time, entry origin and revision. Index owner/local date and tie-break with event time and ID. Keep version-controlled additive migrations.
- Store on each item the catalog revision ID, display label, user-entered unit and quantity, normalized mass, kcal/protein/carbohydrate/fat snapshot, estimation/unknown status, calculation version and source provenance. Keep an exact snapshot for unchanged inputs even when the food catalog changes. A food or portion edit creates a new calculation for that item against the selected pinned source revision. A category or time edit keeps item snapshots unchanged. Make all writes to a meal and its items atomic.
- Scope idempotency by owner and operation. Normalize the submitted fields before hashing. Identical retries return the prior creation outcome, and a reused key with a different request conflicts. Concurrent requests converge through a database uniqueness constraint. The same AI confirmation can create at most one meal, even through two different POST keys. Allocate the receipt and persist the meal within the same transaction. Use an approved retention window for minimal dedupe receipts after deletion so a late retry cannot recreate the removed meal. Store neither deleted meal content nor raw conversation in the receipt.
- Use existing user mapping and database RLS. Bind item changes to the owned parent through composite foreign keys and owner-scoped queries. Keep raw natural-language drafts out of persistent storage. Avoid sensitive values in logs, and use the existing retention policy for owner-approved diary deletion and backups.

## Time, totals and targets

Use the confirmed IANA zone from the user's profile as the default. Capture the selected zone and derived local date when the user saves or intentionally changes the meal time. Require an explicit offset or user disambiguation for an ambiguous local time, reject nonexistent daylight-saving times, and validate the offset against the selected zone. Calculate local days using calendar dates and time-zone boundaries, without applying a fixed 24-hour duration.

The proposed diary rule keeps food on the local date recorded at logging. Changing the profile zone changes the default for new entries and today's calendar selection. It does not move older meals to another day. Display the captured zone where it matters. Confirm this travel behavior in review.

Aggregate stored snapshots, independently per nutrient, with decimal precision before display rounding. For complete inputs, report exact snapshot sums. If entries are missing data for a nutrient, report the known subtotal and coverage, and leave the full total and remaining value unavailable for that nutrient. A day with no meals has zero recorded intake and should display that distinction. Resolve confirmed estimated targets effective on the requested diary date. Report remaining and over-target values only where both target and total are known. Diary values are estimates, and missing targets do not require an automatic replacement.

## Implementation and test plan

1. Confirm upstream authentication, profile, catalog and PostgreSQL contracts. Write migrations, owner-scoped repositories and snapshot transaction rules. Use an isolated database and synthetic fixture users and foods.
2. Implement deterministic calculations, diary queries, API validation, AI preview/confirmation and idempotent creation. Test retries against a real disposable PostgreSQL instance. Mock the model provider.
3. Add the Gradio diary, progress components, and edit/delete actions. Preserve existing tabs and exercise manual and natural-language flows on desktop and mobile widths.
4. Verify portion conversion, per-nutrient missing values, effective targets, catalog-revision stability, concurrent duplicates, mismatched idempotency keys, AI confirmation reuse and tampering, stale edits, rollback on partial failures, deletion, and cross-user attempts on every route. Check time-zone midnight, DST start and end, travel-zone changes, and moving a meal across a day boundary.

Acceptance requires both logging paths, all four categories, historical snapshots unaffected by source updates, correct local date grouping, complete ownership checks and a responsive diary that accurately reflects saves, edits and deletions. Report automated test results and any open decisions on travel zone behavior, receipt retention and historical targets.
