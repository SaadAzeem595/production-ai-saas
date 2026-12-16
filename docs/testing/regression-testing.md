# V1 offline regression testing

Run from the repository root using the Python 3.11 environment described in the [reproduction guide](../research/v1-baseline.md).

```powershell
.\venv\baseline\Scripts\python.exe -m pytest
```

The suite exports the application and prompt files from the frozen V1 commit. It creates temporary credit files and generates replacement images for Gradio's example paths. It disables dotenv loading, limits inherited environment configuration, directs profile storage to the temporary directory, blocks DNS and outbound socket calls, and runs HTTP checks with an in-process FastAPI client. The tests supply synthetic Clerk IDs at the legacy callback boundary and mock Stripe and model transport. A socket/DNS attempt fails the run even if an SDK or V1 function catches the initial exception. Default discovery is limited to `tests/regression/` and automatic plugin loading is disabled. [Isolation harness](../../evaluation/baseline_source.py) · [pytest configuration](../../pytest.ini)

The suite exercises real V1 image preprocessing, workflow orchestration, parsers, formatters, ASGI routes, callback and credit implementation. The [regression matrix](../../specs/001-v1-baseline/tasks.md#regression-matrix-after-approval) lists expected legacy behavior. The callback coverage calls the same Python function Gradio registers. Browser sign-in, live queue transport, Apple/Android layout, provider compatibility, and Stripe delivery require separate verification. The `scratch/` probes include service requests and are outside ordinary test collection.

Run an individual group with `-m pytest tests/regression/test_workflows.py`, `-m pytest tests/regression/test_application.py` or `-m pytest tests/regression/test_evaluation.py` using the same interpreter. The evaluation tests invoke the replay CLI in a child process and check outcome counts and scoring arithmetic. See the [baseline evidence](../research/v1-baseline.md#verification-evidence) for executed results.

## Current application security tests

Run these independently of the frozen V1 expectations or collect both Python suites explicitly.

```powershell
.\venv\baseline\Scripts\python.exe -m pytest tests/security tests/regression
node --test tests/security/test_browser.cjs
```

The current-app suite copies only its source directories, generates substitute image fixtures, denies external socket/DNS operations, disables dotenv loading, and uses ephemeral signing keys and temporary credit storage. Stripe, Clerk key fetching and workflow calls are mocked as appropriate. The Node test exercises the browser script with a mocked Clerk and DOM. Run hosted same-origin cookie and Checkout parity separately using the [isolated browser checklist](../security/authentication.md#manual-verification-in-an-isolated-browser).
