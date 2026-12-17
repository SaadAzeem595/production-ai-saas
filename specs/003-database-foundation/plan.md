# Task 03 — Implementation plan

**Status** Approved. The application and migration implementation has been exercised on disposable PostgreSQL. Hosted and release checks remain pending.

1. Confirm the integration base, ADR status and scope. Use a base containing Task 02, and preserve the frozen V1 source. Confirm local PostgreSQL tooling or an approved disposable nonproduction runner.
2. Trial pinned SQLAlchemy 2.x, psycopg 3 and Alembic with the Python 3.11 container runtime. Review compatibility with CrewAI's dependency graph, the 3.13 development settings and Linux wheels. Record selected versions and update only relevant dependency declarations. Prove Azure-to-Supabase DNS, network and certificate verification separately.
3. Design the initial Alembic revision and role bootstrap. Create the private identity table, runtime privileges and row policies. Place revision metadata in a migration-only control schema. Verify a fresh install, transactional rollback on injected migration failure, rerun at head, and a disposable restore. [Migration plan](../../docs/architecture/database-migrations.md)
4. Implement a small database package for settings, session lifecycle, error translation and identity access. Bind identity before queries inside the transaction. Inject a session factory for tests. Add one per-process lazy engine through FastAPI lifespan and verify Gradio composes that lifespan through startup and teardown. Keep authentication verification in Task 02 and keep database sessions out of AI tool calls.
5. Run unit tests and real PostgreSQL integration tests with distinct migration/runtime roles, separate connections and synthetic Clerk identities. Rerun frozen V1 and Task 02 suites separately. Verify the database-disabled app behaves as before and existing routes only use JSON for credit activity.
6. Validate the packaged runtime with synthetic inputs and reviewed image contents. Then exercise the scoped connection health check, permissions, pool budget and migration rollback in nonproduction. Record reports by test layer and list remaining hosted and release gates.

## Blockers and decision ownership

| Decision or dependency | Owner and gate |
| --- | --- |
| No `develop` ref and no Task 03 branch | Implementation is uncommitted on the existing Task 02 checkout. The repository maintainer selects an integration base containing Task 02 before publication. |
| Earlier migration proposal differs | The approved Task 03 implementation uses one Alembic history. The earlier draft proposed Supabase CLI migrations and a wider initial scope. |
| Disposable PostgreSQL runner | Local verification used portable PostgreSQL 17.12, with the fixture generating credentials and starting a fresh loopback server. CI runner and staging-major alignment remain follow-up work. |
| Task 02 follow-up | Backend and security reviewers resolve account-switch, result-authorization and other applicable Task 02 findings before a public database-backed caller or live user provisioning ships. Task 03's server-only boundary can be verified in isolation. |
| Project region, version, plan, network, TLS, pooling and backups | Database and release owners select isolated projects, validate from the actual Azure runner, and approve connection limits, backup retention, recovery objectives and secret handling. |
| Retention, deletion and identity portability | Product, privacy and billing owners approve lifecycle rules before production identity writes, deletion operations or the Task 04 import. |
| Packaging | Release owner verifies build exclusions and artifact contents before any database-enabled package. Avoid emitting secrets or the tracked legacy state in an image. |

This design assumes a long-lived Python backend and private SQL access from application workers. Local PostgreSQL proves SQL semantics. It cannot attest to hosted Supabase roles, endpoint reachability or Azure ingress and egress. [Threat model](../../docs/security/threat-model.md) · [Supabase setup](../../docs/setup/supabase-setup.md)
