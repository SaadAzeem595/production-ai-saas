# Proposed nonproduction Supabase setup

The hosted steps require an approved, separate nonproduction project. Task 03 local tests use a disposable PostgreSQL server and generate their own credentials. No hosted resources were configured by this change.

1. Establish a disposable local/CI PostgreSQL instance for integration tests and a separate Supabase staging project for hosted validation. Record the approved project reference, region, engine major, service plan, data classification and owners in the environment inventory. Give development and staging distinct credentials and networks. Use synthetic Clerk subjects and no production data.
2. In the project dashboard confirm direct and pooler endpoints, supported IP families, approved Azure egress, connection limits and the available CA chain. Verify TLS hostname and certificate validation from the chosen runner. Measure connection headroom and latency using synthetic operations under the intended deployment concurrency.
3. Use the approved PostgreSQL administrator to provision the scoped runtime login and migration owner. Review inherited privileges, exposure settings and the private schema grants after the migration. Restrict migration credentials to the authorized runner. Set secret references with the service's secret store and rotation process. Deliver the CA via a trusted file path or trust store.
4. Confirm the application and migration credentials, trusted target inventory, backups and restore procedure. Run the reviewed migration and smoke checks using [the migration procedure](../architecture/database-migrations.md), with no application auto-migration.

## Bootstrap the isolated target

Connect to the approved development or staging database using an authorized PostgreSQL administrator. The examples assume the database is named `postgres`. Substitute only the independently confirmed nonproduction database name. Use separate high-entropy credentials managed by your secret store. With `psql`, use `\password` to avoid putting values in SQL history.

```sql
CREATE ROLE nutrition_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE nutrition_identity LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
GRANT CONNECT, CREATE ON DATABASE postgres TO nutrition_migrator;
GRANT CONNECT ON DATABASE postgres TO nutrition_identity;
REVOKE CREATE ON SCHEMA public FROM PUBLIC, nutrition_identity;
ALTER DATABASE postgres SET nutrition.migration_target = 'task03-ReplaceWithUniqueStagingMarker';
```

Set login passwords in the operator session using `\password nutrition_migrator` and `\password nutrition_identity`. Assign neither role to an administrator group. Ensure the runtime role has no inherited memberships or public schema creation rights. The runner requires the runtime role, rejects an elevated migration login, and checks the database's target marker using a new connection. The marker identifies the approved target and is not a credential. Do not reuse it across environments.

Create an operator-controlled inventory outside version control. Populate it from the approved project settings, independently of the URL presented to the runner. Use the exact host, port, database and URL username. A session pooler username can include the project ref suffix.

```json
{
  "stage-nutrition": {
    "environment": "staging",
    "host": "db.example.invalid",
    "port": 5432,
    "database": "postgres",
    "login": "nutrition_migrator",
    "marker": "task03-ReplaceWithUniqueStagingMarker"
  }
}
```

In the Supabase dashboard keep `nutrition_identity` and `nutrition_migrations` out of the Data API's exposed schemas. Store the runtime URL only in the backend secret store and the migration URL only in the operator process. Include `?sslmode=verify-full&sslrootcert=system` when the certificate chains to the system trust store, or use an absolute path to the approved certificate file. Never paste the resulting URLs into chat, issue descriptions or source control. Keep the runner away from production credentials and networks.

## Proposed environment settings

| Variable | Who receives it | Notes |
| --- | --- | --- |
| `DATABASE_URL` | Backend runtime only | Optional for unchanged legacy journeys, required for identity persistence. Use the restricted identity role and a PostgreSQL/psycopg URL. Cloud settings must enforce `sslmode=verify-full` and configure trust through the URL or approved driver trust store. Non-TLS should be allowed only on the disposable loopback test boundary. |
| `DATABASE_DIRECT_URL` | Migration runner only | Required for migrations and verified against the approved target inventory. Use a separate owner credential and a direct endpoint when reachable. An approved session-mode fallback uses this same runner setting. |

The empty placeholders are in `.env.example`. The managed test fixture generates scoped temporary URLs, so no general remote test DSN variable is needed. Keep each DSN in its owning environment. Neither `SUPABASE_URL` nor `SUPABASE_SERVICE_ROLE_KEY` is required. The Docker context explicitly includes runtime code and approved examples. Provide any existing authorized JSON credit state via `CREDIT_STATE_FILE` on a mounted volume, so it stays out of the image. Review built contents before packaging any database-enabled image. [Supabase connection guidance](https://supabase.com/docs/guides/database/connecting-to-postgres) · [Database security](../security/database-security.md)

## Verification sequence

1. Run database unit tests with fake sessions/engine failures and no network.
2. Run the suite with `python -m pytest tests/database --postgres-bin "<PostgreSQL bin directory>"` in an environment with `requirements-migrations.txt` and pytest installed. The fixture initializes a new loopback server with generated credentials and stops its own process after the tests. Choose the staging PostgreSQL major when the target is confirmed. Omitting `--postgres-bin` skips real PostgreSQL tests.
3. Run the existing offline Python regressions and Task 02 security suite, plus `node --test tests/security/test_browser.cjs`. Use the repo's [regression instructions](../testing/regression-testing.md).
4. Run hosted smoke checks under separate staging authorization. Record schema revision, versions, counts, verified TLS and role behavior, and redacted connection diagnostics. Exercise restore in a second disposable target and report local, mocked and hosted results separately.

For a server-side connection smoke test, run the following in the authorized staging runtime environment with only the restricted `DATABASE_URL` supplied. The output should be `ready`. This probes connectivity and transaction cleanup without making an identity or credit write. Verify the migration revision separately with the migration runner.

```powershell
@'
import asyncio
from types import SimpleNamespace

from database.session import database_health, database_lifespan

async def main():
    app = SimpleNamespace(state=SimpleNamespace())
    async with database_lifespan(app):
        print(await asyncio.to_thread(database_health, app.state.database))

asyncio.run(main())
'@ | python -
```
