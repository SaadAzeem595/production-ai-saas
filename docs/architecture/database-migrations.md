# Proposed database migration and recovery procedure

Use the Alembic revision history in `database/migrations/`. The earlier [persistence draft](supabase-persistence-spec.md) described a Supabase CLI migration workflow. Supabase tooling may provision a disposable PostgreSQL runtime or test project. Alembic is the application schema authority.

## Initial revision and operators

1. Bootstrap a restricted identity login and a separate migration owner on an authorized disposable target. Store secrets externally. Keep reviewed bootstrap role/grant templates versioned without passwords. The migration runner verifies expected roles before applying anything.
2. Establish the private Alembic control schema and its ownership with the migration runner. Keep one revision table there. The initial revision creates the private application schema, `users`, its constraints, policies and explicit runtime grants.
3. Use a dedicated `DATABASE_DIRECT_URL` in the migration process only. Verify target project or isolated instance against an independently maintained nonproduction allowlist before connecting. Use an exact target and authenticated project/runner inventory rather than inferring production status from a hostname suffix, a database name or a flag. Deny missing or contradictory metadata and known production targets. Keep production credentials and egress unavailable to the Task 03 runner. Serialize concurrent upgrade attempts through operator/runner locking or an advisory lock held for the migration.
4. Review [the initial revision](../../database/migrations/versions/0001_identity.py). Use the guarded commands below. The migration-only process reads its DSN from the environment and never loads dotenv. It checks the inventory, current database and roles, and database marker before DDL. An advisory transaction lock serializes upgrades and the version update commits with the schema.

```powershell
python -m pip install -r requirements-migrations.txt
python -m database.migrate current --inventory "<approved-inventory.json>" --target stage-nutrition
python -m database.migrate upgrade --inventory "<approved-inventory.json>" --target stage-nutrition
python -m database.migrate current --inventory "<approved-inventory.json>" --target stage-nutrition
```

At head, the command reports `0001_identity`. Verify the policies and grants as the restricted runtime role. Runtime startup initializes its pool without executing a migration.

## Rehearsal and recovery

| Scenario | Procedure |
| --- | --- |
| Local or CI clean install | Allocate an empty disposable PostgreSQL instance of the staging major version once known. Bootstrap roles, apply head, apply head again, verify effective grants and exercise a deliberately aborted migration within transactional DDL. Destroy the fixture after the job. Keep remote credentials out of the fixture. |
| Isolated staging | Confirm TLS, intended Supabase project and role, schema exposure, DB/storage quotas and selected integration artifact. Take an approved checkpoint for existing staged data and record pre/post version and synthetic totals. Smoke-test with the non-owner runtime role. |
| App rollback | Clear the runtime identity DSN or revert to a tested compatible app revision with the additive schema retained. Use a reviewed forward-fix revision for schema defects. The initial revision has no supported destructive downgrade. Reset only a verified disposable cluster for a clean replay. |
| Data recovery | Validate the selected Supabase plan's backup/PITR and logical export capabilities. Store encrypted backups with controlled access and record retention, ownership, RPO and RTO. Restore to a separate approved target, re-establish roles/grants, verify revision, row counts, unique identity pairs and authorization, and validate deletion requirements before switching. Production write, restore and release approval are separate from Task 03. |

Use the [overall migration strategy](migration-strategy.md) for production readiness and [Supabase backup guidance](https://supabase.com/docs/guides/platform/backups) for plan-specific validation.

## Legacy JSON and Task 04 handoff

[`credits_manager._load_db`](../../credits_manager.py#L13) accepts `{"users": {"<subject>": {"credits": n, "email": "..."}}, "processed_sessions": [...]}` and the historical flat subject-to-record map. A missing file represents an uninitialized store. A balance is a nonnegative integer per Clerk subject, and an existing zero is meaningful. The wrapped processed-session array identifies already-applied test/legacy sessions, with no guaranteed owner, amount, Stripe account or mode. App configuration binds the subject namespace to `CREDIT_STATE_ISSUER`. The state file contents were not inspected. [Credit persistence](../../credits_manager.py)

Atomic file replacement and a process-local lock limit torn updates in the existing single-worker isolated bridge. They do not coordinate replicas or create an audit ledger. Neither the identity migration nor provisioning reads or writes legacy balances, creates credit accounts, imports contact data or enables a second writer.

Task 04 must audit issuer and account provenance, import opening balances and processed-session suppression markers idempotently, preserve zero balances and starter-grant history, and reconcile duplicate or ambiguous sessions with independent Stripe evidence. Recognize that flat records may omit processed-session history. Keep unresolved transactions quarantined. Freeze and drain all legacy credit writers, checkpoint and reconcile, then establish PostgreSQL as the sole financial writer under separate release approval. After activation, keep that authority during rollback and repair by reconciliation and replay. [Task 04 design](../security/credit-ledger-stripe-spec.md)
