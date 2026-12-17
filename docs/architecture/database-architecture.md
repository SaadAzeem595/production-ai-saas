# Task 03 database architecture

Task 03 introduces a private PostgreSQL identity foundation for V2. Supabase hosts PostgreSQL. Clerk continues to authenticate users, FastAPI derives application identity, and the existing Gradio journeys remain on their current contracts. Financial data remains under the existing JSON authority through Task 03. [Task 03 specification](../../specs/003-database-foundation/spec.md)

```mermaid
flowchart LR
    UI[Gradio browser] -->|Same-origin Clerk cookie| API[FastAPI]
    API --> Auth[Task 02 Clerk verifier]
    Auth -->|Verified issuer and subject| Identity[Server-only identity service]
    Identity -->|Short transaction with scoped identity| Pool[SQLAlchemy engine and pool]
    Pool -->|Verified TLS and restricted role| DB[(Supabase PostgreSQL private schema)]
    Runner[Approved migration runner] -->|Separate owner credential and Alembic| DB
    API --> Credits[Existing credits_manager]
    Credits --> JSON[(Legacy JSON credit state)]
    API --> AI[CrewAI workflows]
```

The identity service is available for future protected callers. Task 03 exercises that composition in tests and installs no new public route or automatic write on sign-in.

## Technology selection

| Candidate | Transactions and pooling | Migrations and testing | Security, deployment and maintenance |
| --- | --- | --- | --- |
| **SQLAlchemy 2.x Core + psycopg 3** | One explicit transaction or session per operation. Bounded SQLAlchemy pool per process. Parameter-bound PostgreSQL inserts and reads. | Alembic for one version history. Inject a session factory in unit tests and exercise actual PostgreSQL semantics and privileges with the same driver. | Restricted native SQL logins, verified TLS, and supported synchronous integration with FastAPI worker threads. One extra framework, with a small Core table definition and no generic repository framework. |
| Supabase Python SDK / Data API | Server controls HTTP connection reuse. Independent HTTP calls do not share one SQL transaction. Multi-step atomic workflows would need a database-side RPC. | Requires separate schema tooling plus testing of PostgREST, RPC and grants. | Adds an HTTP data boundary and token/RLS integration choices for Clerk. Service-role credentials are inappropriate for ordinary owner-scoped requests. Useful if a future approved feature explicitly needs the Data API. |
| psycopg 3 directly with psycopg_pool | Native transactions and explicit pool controls. | Requires separate migration integration and more manual row mapping and test fixtures. | Good fit for a small SQL-only service. Expected future relational models and Alembic integration favor SQLAlchemy Core here. |
| Current libraries / persistence | JSON credit helpers are process-local. Existing HTTP/provider clients and Pydantic models do not supply PostgreSQL transactions or reusable SQL sessions. | The existing offline harness is useful for regression checks, with a separate real PostgreSQL layer required. | Reusing the current store for identity would couple the new trust boundary to legacy data and would not provide cross-replica uniqueness or database grants. |

The implementation uses one synchronous SQLAlchemy 2.0.59 engine per process with the explicit `postgresql+psycopg` dialect and psycopg 3.3.4. Core statements run through short-lived sessions. Alembic 1.20.1 owns the migration history and the initial revision contains the PostgreSQL DDL for grants, policies and constraints. The runtime does not need the Supabase SDK or a service-role key. [SQLAlchemy PostgreSQL dialect](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html) · [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html) · [Supabase Python client](https://supabase.com/docs/reference/python/initializing)

## Lifecycle and concurrency

- Read database settings during application lifespan after dotenv configuration. With no `DATABASE_URL`, mark the optional identity store disabled and preserve existing behavior. Reject invalid supplied configuration with a sanitized startup error. Create a lazy engine per serving process and dispose it on shutdown. An unreachable database reports unavailable through identity operations or the internal diagnostic, while SQL-independent journeys continue.
- On async handlers, offload the entire synchronous unit of work to a worker thread. Verify the Clerk request first. Open one session, start a transaction, bind verified identity, execute, commit on success or roll back on failure, and close. Return only immutable results once committed. Keep sessions out of global state and out of provider calls, model memory and agent tools.
- Use PostgreSQL `READ COMMITTED` and the unique `(clerk_issuer, clerk_subject)` constraint. Provision by attempting an insert targeted at that constraint with `ON CONFLICT DO NOTHING RETURNING id`. If another transaction wins, select the row in a **separate statement** in the same transaction so it can see the committed winner. A missing row after conflict is an unexpected controlled failure. Task 03 grants no runtime deletion. Never use a dummy update to return the UUID. [PostgreSQL transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html)
- Initial pool trial per worker: two connections, zero overflow, two-second checkout timeout, three-second connect timeout, checkout pre-ping, and transaction-local identity-operation thresholds of three seconds for a statement and one second for lock waits. These are proposed starting values. Set the final budget after contention and network tests. Also set an idle-in-transaction limit for the identity role. Pre-ping handles stale pooled connections, and a connection loss mid-transaction still fails the unit of work. [SQLAlchemy pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html)

## Deployment connection modes

| Mode | Proposed use |
| --- | --- |
| Direct | Prefer for migrations, PostgreSQL-native backups and persistent workers when the approved runner can reach the project’s direct endpoint. Direct connectivity generally uses IPv6 unless the project has an IPv4 option. Prove reachability from the actual Azure Container Apps staging network. |
| Shared pooler, session mode | Prefer for a long-lived app on an IPv4-only network when direct access is unavailable. Session pooling supports prepared statements, but each client session can occupy a backend connection. A migration session-mode fallback requires a successful DDL, lock and recovery rehearsal with the migration role. |
| Shared pooler, transaction mode | Defer unless a measured replica or connection budget requires it. It has transaction rather than session affinity and does not support prepared statements. Trial psycopg automatic-preparation disablement, no session-persistent context, and one deliberate client pool strategy. |

Use `sslmode=verify-full` on cloud connections with a trusted CA and correct hostname. Verify certificate failure behavior. Budget maximum replicas × workers × per-worker pool maximum plus migration, admin, overlapping revisions and provider headroom. Preserve one migrated schema across revisions. The Azure region, egress, IP family, project plan and hosted quotas are unverified. [Supabase connection modes](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Supabase SSL enforcement](https://supabase.com/docs/guides/platform/ssl-enforcement) · [Azure target ADR](adr/0007-azure-deployment.md)
