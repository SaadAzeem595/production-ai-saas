# Task 03 — Work breakdown

**Status** D1–D5 implemented and exercised offline or against local PostgreSQL. D6's hosted Supabase/Azure verification remains pending nonproduction operator setup.

| ID | Work after approval | Dependencies and exit evidence |
| --- | --- | --- |
| D1 | Confirm branch base and validate driver, ORM and migration tooling in the target runtime. | Approved design, selected versions, isolated test runner. |
| D2 | Prepare nonproduction owner/runtime roles, controlled target validation and the single Alembic identity revision. | D1. Empty-to-head, repeatability, failed-revision rollback and privilege tests. |
| D3 | Implement settings, pooled engine, explicit transaction/session cleanup and sanitized dependency diagnostics. | D1. Lifecycle, configuration and fault-injection tests. |
| D4 | Implement verified-principal lookup and provisioning with PostgreSQL uniqueness and scoped row policies. | D2 and D3. Separate-connection race, rollback, and isolation evidence. |
| D5 | Run baseline, current-app security, database and browser-script suites. Rehearse migration and recovery with synthetic data. | D4. Test counts, versions, redacted evidence and unchanged JSON ownership. |
| D6 | Rehearse isolated Supabase/Azure connectivity and document rollout, residual risks and open decisions. | Approved nonproduction resources, reviewed artifact and D5. No production action. |
