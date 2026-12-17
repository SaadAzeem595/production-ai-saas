# Task 03 — Acceptance criteria

**Status** Local implementation verified. Hosted Supabase and Azure verification remains pending authorized isolated setup.

| Requirement | Required evidence |
| --- | --- |
| Configurable Supabase PostgreSQL | Unit tests reject unsupported schemes, invalid DSNs and cloud TLS misconfiguration without echoing inputs. No-DSN app starts and serves legacy journeys. Nonproduction Supabase smoke test uses a scoped runtime role and verified TLS from the intended runner. |
| Sessions and diagnostics | Test engine creation, disposal and FastAPI lifespan through the mounted app. Prove success returns the connection, failures roll back, and a pool/connection/statement timeout is bounded and categorized. Test diagnostics and logs with synthetic secret and identity markers. |
| Identity idempotency | With real PostgreSQL, signed A/B fixtures map to distinct UUIDs, and same-subject fixtures from distinct configured issuers produce distinct UUIDs. Separate connections race to provision one exact pair and all return one UUID. A duplicate direct insert hits the unique constraint. Forced rollback leaves no row. |
| Authorization and least privilege | Application tests use actual Task 02 verifier with mocked JWKS. A missing/expired session or invalid origin causes no database connection. Request identity cannot steer lookup. Using the real non-owner runtime role, absent context denies access, A cannot read or insert B, and the same physical connection safely serves A then B with no context leakage. Public roles cannot see the private schema. Mutation privileges beyond insert are denied. |
| Migration and recovery | In disposable PostgreSQL, apply the initial migration from empty, rerun at head, verify the revision and effective grants, inject a failing migration and confirm transactional rollback. Restore sanitized data into another isolated database and compare schema version, row counts and identities. Test rejection of unapproved migration destinations. |
| Regression and compatibility | Run frozen V1 and Task 02 Python suites plus the mocked browser tests. Verify balance, starter credit, spend, return and payment history still use their existing paths. Check initialized and zero legacy balances, and demonstrate that provisioning does not alter JSON or call Stripe. |
| Source and release safety | Review ER model, scope, setup, secret delivery, connection budget and retention decisions. Verify only identity schema exists in the initial revision. Report mocked, local PostgreSQL and hosted nonproduction results separately. Production database and cloud resources stay outside Task 03 changes. |

## Verification record

On Windows with Python 3.11.15 and pytest 9.2.0, the combined run collected and passed **121 Python tests in 103.86 seconds**. This included **17 database unit tests**, **9 real PostgreSQL integration tests** against a disposable PostgreSQL 17.12 cluster, **58 current-app security tests**, and **37 frozen V1 regressions**. Both Node browser-script tests passed. The isolated Python environment passed its dependency check.

The real database suite exercised separate authenticated SQL connections, concurrent provisioning, uniqueness, runtime row policies, transaction rollback, migration replay, marker mismatch, timeouts and a same-cluster database recovery copy. The mounted application tests exercised lifespan composition and kept the Clerk, Gradio and JSON paths under the existing offline harness. Test-only HTTP composition used signed synthetic Clerk tokens and mocked JWKS transport.

Pending evidence includes verified Supabase TLS and pooler behavior from the intended Azure network, hosted role/grant validation, a Docker artifact inspection, and a second-target hosted backup or PITR restore. The local database recovery copy does not establish hosted backup capabilities. No production resources were modified.
