# ADR 0001 — Supabase PostgreSQL

**Status** Proposed

**Context.** [credits_manager.py](../../../credits_manager.py) stores balances and processed sessions in a JSON file using a process-local lock. Separate reads and writes leave races across threads and replicas.

**Decision.** Use Supabase PostgreSQL as the proposed V2 system of record. Use explicit SQL migrations and server-side transactions for ledger mutations. Separate migration and runtime roles, restrict grants, and keep financial tables private. If any table is exposed through the Supabase Data API, enforce least privilege and reviewed row-level policies. Select the connection mode after testing TLS, connectivity, pool compatibility, connection budget and transaction behavior across replicas. [Supabase connection guidance](https://supabase.com/docs/guides/database/connecting-to-postgres)

**Alternatives.** JSON requires an application-level transaction and durable multi-instance storage scheme. SQLite provides local transactions but would introduce shared-storage and writer coordination requirements on the proposed runtime. Azure Database for PostgreSQL offers a managed PostgreSQL alternative if network, region, or operational requirements make Supabase unsuitable.

**Consequences and validation.** PostgreSQL supports the proposed atomicity and constraints, with an external dependency, pool management and restore obligations. Validate zero integrity mismatches under contention and confirm the selected plan's backups and recovery through an isolated restore drill. Revisit the provider if region, latency, recovery or budget criteria fail.
