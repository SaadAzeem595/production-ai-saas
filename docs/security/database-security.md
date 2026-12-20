# Proposed database security controls

## Trust and grants

The HTTP trust boundary stays at `server_auth.authenticated_user`. The repository receives issuer and subject from the verified `Principal`, and does not consume a JWT, cookie, request-supplied owner ID or agent output. Use parameterized SQL, schema-qualified object names and a restricted search path. The database trusts the authenticated backend login and the backend's assignment of transaction-scoped identity. It cannot independently attest that a custom session setting came from a valid Clerk token. [Task 02 authentication](authentication.md) · [Threat model](threat-model.md)

| Role or surface | Task 03 authority |
| --- | --- |
| Migration owner | Own the application's private schema and objects, and write the Alembic version table in a separate private control schema. Only the isolated migration runner can assume this authority. Bootstrap roles with a separately approved administrator. |
| Runtime identity login | Connect and use the private identity schema. Read approved identity columns and insert only issuer/subject. UUID and creation time default in PostgreSQL. No ownership, DDL, UPDATE, DELETE, TRUNCATE, admin memberships, `BYPASSRLS` or Alembic metadata access. |
| Browser, Gradio, public API roles | No PostgreSQL secret or privileges on either schema. Keep both schemas off the Supabase Data API exposure list. Revoke broad grants and review effective privileges and default grants. Disable the Data API on dedicated projects if unused. |
| Agents and providers | Model tools receive only authorized task inputs. No DSN, database session, migration access or permission to determine identities. |

Enable RLS on `users` with a `SELECT ... USING` policy matching configured transaction-local Clerk issuer and subject, and `INSERT ... WITH CHECK` enforcing the same pair. Bind both parameters as the first SQL work in the transaction. Missing or empty settings deny access. Repository queries also include the exact pair. Reuse the connection only after rollback or commit clears context. Verify as the actual runtime login and inspect inherited grants. A superuser, a role with `BYPASSRLS` or ordinarily a table owner can bypass RLS, so tests with an administrator cannot establish this boundary. For future user tables, bind the resolved internal owner UUID in the same transaction, use owner predicates and RLS, and enforce owner-aware joins with composite FKs. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html) · [Supabase API security](https://supabase.com/docs/guides/api/securing-your-api)

## Risk and verification

| Risk | Proposed control and verification |
| --- | --- |
| Cross-user access or identity spoofing | Verify at the existing application boundary, scope SQL and policy to the same identity, and race/reuse connections in tests. A compromised runtime credential still represents the trusted backend and requires rotation and incident review. |
| Duplicate identities or unnecessary PII | Exact-pair unique constraint, idempotent insert and no copied profile, email, session claims or tokens. Records for distinct issuers remain distinct. An issuer move requires approved mapping and reconciliation. |
| Privilege escalation or production write | Separate environments, secrets, app and migration roles, approved target validation and a review gate for cloud writes. Verify effective privileges in the real role. Review database, schema and project routing before each hosted trial. |
| Timeouts, stale pools and partial transactions | Bound pool, connect and statement waits. Clear identity context at transaction end. Distinguish safe whole-operation retries for provisioning from other operations with unknown outcomes. Prove rollback and pool recovery in real PostgreSQL. |
| Secrets in logs or artifacts | Configure SQLAlchemy with `echo=False` and `hide_parameters=True`. Log operation, generated correlation ID, category and safe duration only. Avoid raw exception text, SQL, parameters, DSNs, hostnames, JWTs and identity values. Review driver, container and database diagnostic settings and artifact contents with synthetic markers. |

An internal health check may issue a bounded `SELECT 1` and report only disabled, ready or unavailable. Keep liveness independent of PostgreSQL. A future database-dependent readiness probe may expose a generic result through trusted ingress with no DSN, role, provider details or exception text. Distinguish connection failure, pool wait, statement timeout, contention and rollback in restricted logs.

## Retention and deletion

The initial schema contains no profile attributes and exposes no deletion endpoint. Before live identity provisioning, define how verified Clerk deletions and account-access revocation trigger an operator-owned application removal procedure. Suspend new provisioning for a verified deleted identity before purging data so a still-valid session cannot silently recreate the row. Choose a narrowly retained suppression record only if justified by an approved policy.

Later, remove personal profiles, allergy data and meal artifacts according to the approved retention schedule. Restrict removal of identity mappings with required financial records until the billing/privacy owners approve de-linking or pseudonymization. Document backup expiration and replay deletion decisions after an approved restore. No retention duration or legal assumption is established by Task 03.
