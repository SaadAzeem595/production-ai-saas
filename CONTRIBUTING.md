# Contributing

Open a scoped change against the V2 development branch or a branch based on it. Link the relevant requirement, milestone, or ADR. The checked-in workflows include a production App Service deployment on pushes to `master` and a registry build on pushes to `main` or `master`. Coordinate those branches with the release owner. See [current architecture](docs/architecture/current-architecture.md).

## Local development

Work in an isolated copy with a virtual environment. Record the interpreter and resolved dependencies when validating runtime behavior. The Dockerfile and App Service workflow use Python 3.11 while `.python-version` and `runtime.txt` specify 3.13 variants. Follow the [runtime decision](docs/architecture/adr/0007-azure-deployment.md).

From the repository root on Windows, after provisioning isolated test configuration, install the dependencies and start the existing development app.

```powershell
py -3.11 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Use a local ignore rule for `.venv/` and keep configuration in an ignored local file populated through approved channels. Use test-only Clerk and Stripe settings and a disposable ledger or synthetic legacy JSON file. Existing scripts under `scratch/` are exploratory and may call external providers. Inspect each script before running it.

## Review and verification

- Include the expected user-visible behavior, security and data impact, compatibility changes, verification results, and rollback implications.
- Cover the affected entries in the [test matrix](docs/product/roadmap.md#testing-strategy). Exercise public routes, queued callbacks, and browser journeys where relevant.
- Treat financial changes as integration work. Use isolated PostgreSQL and Stripe test mode, verify retries and concurrency, and attach redacted reconciliation evidence.
- Review migration and release changes with the maintainer, security reviewer, and release operator. Ask the research lead or supervisor to review changes to the baseline or evaluation protocol.
- Use the [Definition of Done](docs/product/roadmap.md#definition-of-done) and preserve open decisions in the [decision register](docs/architecture/migration-strategy.md#open-decisions).
