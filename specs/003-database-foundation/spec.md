# Task 03 — Supabase PostgreSQL database foundation

**Status** Approved and implemented for local verification. Hosted staging validation and production authorization are separate.

## Repository inspection

Inspected `fix/server-side-auth` at `db7cc3c`, tracking its matching remote branch. GitHub did not have the requested `develop` ref at the previous check. The approved implementation was applied to the existing working tree without switching branches, creating `feature/database-foundation` or including the unrelated local notes file.

| Area | Observed implementation and implication |
| --- | --- |
| Identity | [server_auth.py](../../server_auth.py#L32) defines immutable `Principal(issuer, subject, session, expires_at)`. `authenticated_user` verifies the Clerk cookie and checks origin policy. Existing `app.py` routes use that dependency. Only verified issuer and subject should enter the database identity boundary. |
| Data store | No application PostgreSQL driver, ORM, Supabase SDK or migration history was found. [credits_manager.py](../../credits_manager.py#L13) reads both wrapped and legacy flat JSON. `get_user_credits`, `initialize_credits`, `deduct_credit` and `add_credits_for_session` serialize work inside one process. `_save_db` replaces the file after writing a temporary sibling. |
| Runtime | [app.py](../../app.py#L27) loads dotenv and builds the FastAPI app and state at import. `analyze_food` lazily initializes workflow classes and runs in a worker thread. The Task 02 app mounts Gradio at root and has no custom database lifespan. `src/crew.py` owns workflow orchestration. Neither agent tools nor UI scripts need database access. |
| Build and settings | [requirements.txt](../../requirements.txt) mixes pins and minimums. [Dockerfile](../../Dockerfile) uses Python 3.11 and `app.py`. [startup.sh](../../startup.sh) uses single-worker Uvicorn. [.python-version](../../.python-version) and [runtime.txt](../../runtime.txt) say 3.13. [.gitignore](../../.gitignore) excludes `.env` and `*.env.local`; the Dockerfile copies the workspace broadly without a tracked `.dockerignore`. Database secrets require a reviewed build context before any database-enabled image is packaged. |
| Tests | [tests/regression](../../tests/regression) exercises frozen V1 credit/billing, Gradio, both workflows and replay scoring. [evaluation/baseline_source.py](../../evaluation/baseline_source.py#L37) exports the pinned baseline and runs isolated offline fixtures. The Task 02 suite uses real JWT verification and mounted ASGI routes with mocked services. [pytest.ini](../../pytest.ini) discovers frozen regressions by default. Database integration needs separate explicit collection and a disposable PostgreSQL fixture. |

The design follows the Supabase direction in [ADR 0001](../../docs/architecture/adr/0001-database-selection.md), while its repository status still reads Proposed. [ADR 0002](../../docs/architecture/adr/0002-authentication-authorization.md) records Task 02 implementation approval and pending hosted validation. [ADR 0003](../../docs/architecture/adr/0003-credit-and-payment-migration.md) owns the financial transaction design, [ADR 0004](../../docs/architecture/adr/0004-agent-orchestration.md) preserves the workflow runner, and [ADR 0007](../../docs/architecture/adr/0007-azure-deployment.md) governs deployment validation. This slice supplies prerequisites for M2, with no claim of completing M2, M3 or a release. [PRD](../../docs/product/PRD.md) · [Roadmap](../../docs/product/roadmap.md) · [Migration strategy](../../docs/architecture/migration-strategy.md)

## Implemented scope

- Add optional backend PostgreSQL configuration, lifecycle/session management, narrow identity persistence and private dependency diagnostics.
- Add one initial migration for a private schema, identity table, its grants and row policies, plus Alembic revision tracking. Review the proposed [database architecture](../../docs/architecture/database-architecture.md) and [security controls](../../docs/security/database-security.md).
- Map a verified Clerk issuer/subject pair to one immutable internal UUID. Expose server-only lookup and provision operations, composed with the existing FastAPI identity dependency. Keep provisioning explicit and test it through a test-only dependency composition. Task 03 adds no production HTTP endpoint or sign-in hook. Task 03 design covers future profiles and deletion. Their tables, endpoints and workflows belong to later milestones.
- Confirm the [proposed entity model](../../docs/architecture/database-schema.md) and implement only its `users` table. Keep PostgreSQL out of existing JSON credits, Stripe, Gradio and model execution paths.

## Identity contract

| Operation | Intended behavior |
| --- | --- |
| Lookup | Accept a verified `Principal` at the application boundary, bind that issuer and subject to one short transaction and return the matching internal UUID or a typed absent result. No write. |
| Provision | Accept the same trusted principal. Atomically create or reuse the row for the exact issuer and subject and return the UUID after commit. Concurrent requests and retries converge on one UUID. A lost commit response is retryable for this idempotent operation. |
| Authentication or policy denial | Reject at the Task 02 boundary before opening a transaction. Caller IDs, tokens in payloads, email addresses, internal UUIDs and agent output carry no identity authority. |
| Database error | Roll back and return the connection. Translate transport, pool exhaustion and statement timeouts into safe dependency errors. Future identity callers can map dependency unavailability to a generic 503. Existing journeys and the JSON balance path do not call the database. |

Store only issuer, subject, UUID and creation time. The UUID is permanent for the lifetime of the mapping. Use trusted issuer migration and reconciliation procedures when a Clerk tenant changes. Avoid silent account merges. Account deletion and retention rules must be approved before exposing any deletion workflow or importing production identities. [Security and lifecycle policy](../../docs/security/database-security.md)
