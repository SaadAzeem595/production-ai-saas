# Task 02 — Authentication and secured Gradio bridge

**Status** Implemented on `fix/server-side-auth` for isolated verification. Clerk and Stripe test-mode browser checks remain pending. Live Checkout, test return confirmation, starter-credit creation and billable AI execution are intentionally disabled by default.

## Architecture

```mermaid
flowchart LR
    C[Clerk browser SDK] -->|Same-origin session cookie| B[Gradio pages and browser controls]
    B -->|Same-origin request| F[FastAPI routes]
    F --> V[Shared Clerk verifier and origin policy]
    V -->|Fixed HTTPS issuer endpoint| K[Clerk public JWKS]
    V -->|Verified issuer, subject and session| F
    F -->|Owned balance and isolated writes| J[Single-process JSON store]
    F -->|Bounded upload and authorized spend| A[Private CrewAI workflow]
    F -->|Trusted catalog and verified owner| S[Stripe test-mode Checkout]
    A -->|Escaped result on the same response| B
    S -->|Public read-only return URL| R[Payment status page]
    R -->|Optional authenticated test confirmation| F
```

The browser SDK manages sign-in, sign-out and its own cookie. The application sends same-origin credentials and creates no additional session cookie or token storage. `server_auth.py` derives the identity only after PyJWT verifies RS256, the fixed Clerk issuer, token validity and session claims. Authorized parties are exact configured origins. Audience validation is required when configured. The verifier caches public keys for five minutes, allows a bounded refresh every ten seconds and fails closed when a needed key is unavailable. A key already in a valid cache can still verify sessions during a refresh outage. Cookie-authenticated writes require an allowed Origin. Private read and write requests deny foreign origins and browser cross-site metadata. There is no credentialed cross-origin API.

The pinned Gradio version exposes separately routed queue, file and event state, with no owner-bound work in the pinned default mount. The mounted application here serves the public shell and static assets only. The Gradio Coach tab submits image bytes, workflow and dietary preferences to FastAPI. No Gradio AI event is registered. Direct, upload, queue, streaming, generic file and result routes are outside the shell allowlist. The server revalidates the session before spending, bounds the upload and uses a private temporary image. The accepted operation can finish if the short-lived cookie expires during inference. Its result returns only on the accepted connection, and the browser discards pending UI responses when Clerk switches sessions or signs out. There is no private result listing or retrieval endpoint.

## API contracts

| Method and route | Contract |
| --- | --- |
| `GET /api/credits` | Verified owner, no query arguments. Returns `{"credits": n}`. Read-only. An absent balance reads as zero until isolated initialization. |
| `POST /api/credits/initialize` | Same-origin authenticated JSON `{}`. Isolated mode only. Initializes one starter credit if absent, preserving zero balances. |
| `GET /api/payment-history` | Verified owner, no query arguments. Returns `{"history": [...]}` with amount, currency, status, creation time and credits for eligible paid sessions in the 50 most recent Stripe test sessions. Outside isolated Stripe configuration returns an empty list. No raw session ID or unverified legacy purchase is displayed. |
| `GET /create-checkout-session` | Retired with `405` and `Allow: POST`. No Stripe call. |
| `POST /create-checkout-session` | Same-origin authenticated JSON `{"plan":"pro"}` or `{"plan":"team"}`. Isolated Stripe test mode only. Returns `{"url": "..."}` for navigation to Stripe. The server verifies the configured account and price, using quantity one and the existing Pro and Team amounts. |
| `GET /payment-success?session_id=…` | Public, informational and read-only. Success destination and root cancel destination remain unchanged under the configured public origin. The page strips the query from browser history and sends no referrer. |
| `POST /api/payment-return/confirm` | Same-origin authenticated JSON `{"session_id":"cs_test_…"}`. Isolated mode only. Verifies session provenance, owner, account, test mode, paid state and catalog line item, then returns `{"status":"confirmed"}`. Sequential and concurrent test replays use the single-process session guard. |
| `POST /api/analyze` | Same-origin authenticated JSON with `image` (base64 bytes), `workflow` (`recipe` or `analysis`), and `dietary_restrictions` (up to 500 characters). Isolated mode only. Returns `{"html":"..."}` rendered with escaped provider text. No URL, file path or owner fields are accepted. |

Protected responses use `no-store` and `no-referrer`. Error bodies use `{"error":"..."}`. Invalid or expired sessions return `401`, forbidden origins return `403`, and unowned or ineligible payment references return `404`. Out of credits returns `409`. Invalid requests use `400`, `413`, `415` or `422` as applicable. Limits return `429` with `Retry-After`. Stripe and workflow failures use sanitized responses. Server failure logs include the response's generated `X-Request-ID` and status code. The browser requires explicit action to resubmit Checkout or analysis.

The image limit is 5 MiB decoded, with a 7,000,000-byte JSON cap, a 15-second body read deadline, and maximum edge and pixel count of 4,096 and 12 million. JPEG, PNG and nonanimated WebP are accepted. Limits per minute are 240 protected requests per immediate peer, and 8 analyses, 4 Checkout creates, 8 confirmations and 12 history requests per verified subject. The process admits two analyses in flight. Counters reset per process. Configure ingress body and connection limits independently, trust only approved proxy addresses and redact access log queries. Application startup disables Uvicorn access logging; any front proxy and alternate launchers require their own review.

## Environment

| Setting | Purpose |
| --- | --- |
| `CLERK_PUBLISHABLE_KEY` | Browser Clerk instance. Use a nonproduction `pk_test_` key for isolated mode. |
| `CLERK_ISSUER` | Exact HTTPS Clerk Frontend API origin, with no trailing slash. Determines the trusted JWKS URL. |
| `CLERK_AUTHORIZED_ORIGINS` | Comma-separated exact browser origins, including port if applicable. Local loopback HTTP is allowed for development. |
| `CLERK_AUDIENCE` | Optional exact audience. Set when the Clerk session token configuration includes one. |
| `CREDIT_STATE_ISSUER` | Issuer that owns the JSON subject keys. Must equal the verified Clerk issuer before the app reads or writes balances. |
| `APP_ISOLATED_MODE` | Defaults to `false`. Set `true` only for single-worker isolated staging with disposable state. |
| `CREDIT_STATE_FILE` | Explicit absolute path to a writable disposable file for isolated mode. The repository's tracked file cannot be used for writes by this gate. |
| `APP_PUBLIC_ORIGIN` | Canonical origin used to build Checkout return URLs. |
| `STRIPE_SECRET_KEY`, `STRIPE_TEST_ACCOUNT_ID` | Test-mode credential and expected account. The application does not construct a Stripe client for a live key. |
| `STRIPE_PRICE_PRO_ID`, `STRIPE_PRICE_TEAM_ID` | Distinct test-mode one-time USD prices of 500 and 2,000 cents. The application controls the credit grants. |

## Manual verification in an isolated browser

1. Configure a development Clerk instance, exact origins, two synthetic Clerk accounts, disposable JSON state and Stripe test prices. Run one worker. Use approved sample images only. Keep external model calls mocked or use approved nonproduction fixtures.
2. Open the public landing page signed out. Sign in, sign out and switch accounts. Check the browser network panel for same-origin `__session` routing and the Clerk-managed cookie scope and security attributes. Record attributes and request outcomes without recording token values. Check desktop and mobile tab navigation.
3. Check one starter credit, both image workflows, example selection and an upload. With one credit per workflow, use separate accounts or test purchases. Check expired-session messaging, balance refresh and suppression of old results when switching accounts. Confirm no duplicate analysis request follows an authentication rejection.
4. Try the header and dashboard Checkout controls in Stripe test mode. Verify both prices, root cancellation, the return URL, owning-account confirmation, repeat confirmation and private recent history. To test expiry, keep the return tab open, sign in through the new-tab link, then retry confirmation in the original tab. Check application, SDK and ingress logs with test identifiers and verify queries and payment IDs are absent.
5. Record runtime versions, evaluated routes, expiry and browser outcomes and verify hosted ingress limits, cookie behavior and rollback. Automated checks use signed synthetic Clerk tokens, mocked Stripe and AI workflows, and a mocked browser script environment. They do not establish hosted cookie or payment parity.

## Migration and rollback

Ship the updated browser, backend and configuration together. Reload old tabs and update clients that passed an owner ID, used GET Checkout or invoked generated Gradio endpoints. Verify issuer continuity and inventory paid, pending and unverified legacy sessions with the billing owner. Preserve redacted reconciliation evidence and an authorized checkpoint before any release. Keep the JSON bridge isolated and the legacy grant-on-GET closed.

If the secured path fails, pause affected writes and serve the last tested secured revision or a maintenance view with generic status. Preserve financial state and reconcile outstanding Stripe activity without restoring old JSON over newer state. The previous unauthenticated application is not a rollback target. [Migration strategy](../architecture/migration-strategy.md) · [Task 02 plan](../../specs/002-server-side-auth/plan.md)

## Verification evidence

Offline verification ran from the repository root using Windows Python 3.11.15, pytest 9.2.0 and Node 24.17.0. The installed runtime included Gradio 6.33.1, FastAPI 0.168.1, Starlette 1.10.0, Stripe 17.1.0, PyJWT 2.15.1, cryptography 51.0.1, Pillow 13.0.0 and Uvicorn 0.57.0. The harness exports frozen V1 source separately from the current implementation and blocks external socket and DNS operations. [Test commands](../testing/regression-testing.md)

- `.\venv\baseline\Scripts\python.exe -m pytest tests/security tests/regression` passed 94 tests in 31.74 seconds, including 57 current-app security tests and 37 frozen V1 regressions.
- `node --test tests/security/test_browser.cjs` passed both mocked browser tests.

| Acceptance area | Offline evidence | Pending evidence |
| --- | --- | --- |
| Token verification | Synthetic RSA signatures, rejected claims and keys, JWKS refresh and outage, issuer binding | Hosted Clerk configuration, cookie attributes and refresh |
| Ownership and errors | Two accounts, read-only balance, legacy flat state, zero balance and no business calls on denial | Verified provenance and reconciliation of migrated balances |
| Gradio ingress | Actual ASGI mount denies upload, callback, queue, stream and file routes. The bridge rechecks expiry before spend and isolates simultaneous uploads and results. | Hydrated Gradio UI, actual tab navigation and hosted ingress |
| Checkout, return and history | Both configured pack values, owner and fixed return URLs, retired GET, origin and input rejection, verified test grants and replay, filtered recent history | Stripe test-mode browser round trips and payment recovery drill |
| Browser and isolation | Mocked sign-in, account switching, example submission, discarded late results, and explicit confirmation retry after expiry | Desktop and mobile browser parity, account-switch behavior with live Clerk and Stripe cancellation |
| API security | Origin policy, CORS rejection, cache and referrer headers, upload limits, rate limits and sanitized failure logs | Edge body limits, trusted proxy settings, full SDK and ingress log review |
| Regression and handoff | Frozen baseline checks and current implementation checks run independently of provider credentials | Release-owner review and secured rollback rehearsal |

## Remaining release gates

Task 04 must establish authoritative ownership, signed webhook fulfillment, an auditable transactional credit ledger and cross-worker idempotency. An authenticated test confirmation depends on the browser return. JSON locking and atomic file replacement protect single-process test state only. They cannot enforce multi-instance consistency or recover ambiguous payments. Token revocation is bounded by the Clerk token's remaining validity unless a future policy adds an online check. Output validation and provider-specific risks beyond safe rendering remain in M4. Review trusted hosts and proxies, ingress rate limits, cookie attributes, package contents and operational logs before any live rollout. [Threat assessment](server-authentication-spec.md) · [Ledger and Stripe design](credit-ledger-stripe-spec.md)

The bridge charges once before an accepted workflow runs, so provider failure can still consume a credit. Provider calls have transport timeouts, but a workflow can span several calls and fallbacks. Two local execution slots and process-local quotas bound application concurrency. Validate an overall timeout and edge controls in staging. The current SDK loads from a CDN and Gradio navigation depends on its HTML and tab behavior. A test return reference lives only in the open tab after the URL is scrubbed. Closing or reloading the tab can require billing reconciliation. A paid entry in recent test history can appear before its credit grant.
