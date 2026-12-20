# ADR 0002 — Verify Clerk sessions at the server

**Status** Approved for Task 02 implementation. Hosted validation and M1 sign-off pending.

**Context.** [app.py](../../../app.py) receives identity from browser fields and query parameters. [ui/head_auth.html](../../../ui/head_auth.html) currently drives Clerk display and ID synchronization.

**Decision.** Retain Clerk as identity provider. Use one server verifier for FastAPI and Gradio, with a supported SDK or an explicit verification implementation. Verify the signature and allowed algorithms from the configured issuer's trusted keys, issuer, expiry and validity window, nonempty subject, authorized party and audience where configured. Reject invalid tokens and unknown keys after bounded refresh. Derive application identity from the verified issuer and subject. Enforce subject ownership in all service queries and state changes. Apply origin/CSRF protection to cookie-authenticated mutations and reject unsafe origins. Validate same-origin cookies, queue entry and protected result ownership in the Gradio bridge. [Clerk verification guidance](https://clerk.com/docs/guides/sessions/manual-jwt-verification)

**Alternatives.** Switching to Supabase Auth would create identity migration work and interrupt Clerk continuity. Browser-only validation leaves server endpoints without a trustworthy principal. A proxy may complement the verifier if it covers every route and cannot be bypassed.

**Consequences and validation.** The application owns resource authorization and revocation policy. Choose a key-cache and session-expiry policy, decide whether sensitive flows need online revocation checks, and prove account isolation and queue behavior in the pinned runtime. Fail closed while verification is unavailable.

**Implementation.** The same-origin FastAPI bridge verifies Clerk cookies and resolves ownership from the signed issuer and subject. Gradio serves the public UI and static assets. Private uploads and results use the synchronous bridge. The [runbook](../../security/authentication.md) records the JWKS cache, session policy, contracts and verification evidence.
