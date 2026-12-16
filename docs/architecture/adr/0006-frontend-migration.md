# ADR 0006 — Secure Gradio first, pilot a PWA later

**Status** Proposed

**Context.** [app.py](../../../app.py) mounts Gradio at the root. [ui/head_auth.html](../../../ui/head_auth.html) polls for the hidden Clerk ID input, sets checkout URLs and relies on Gradio DOM selectors for navigation. [ui/style.css](../../../ui/style.css) also targets Gradio internals.

**Decision.** Preserve Gradio workflows while introducing server-verified access and a shared application API. Keep a public sign-in surface and protect the Gradio work area, or use an equivalent verified callback bridge. Spike `mount_gradio_app(..., auth_dependency=...)` with the pinned Gradio version and test mounted upload, queue, callback and result endpoints individually. Remove the browser ID as an identity source. After API stabilization and V2 staging validation, build a responsive PWA and pilot it alongside Gradio. Service workers may cache approved public assets. Authenticated API, payment and result responses bypass caches. [Gradio mounting API](https://gradio.app/main/docs/gradio/mount_gradio_app)

**Alternatives.** A PWA-first rewrite couples authentication, billing, and UI changes. Keeping Gradio indefinitely retains the DOM coupling and limits independent frontend evolution. A phased bridge adds temporary maintenance with a parity fallback.

**Consequences and validation.** Test layout, keyboard use, both workflows and account/billing journeys through both clients before redirecting default navigation. Keep Gradio available through parity and the fallback exercise. Decide framework, device/browser matrix and offline scope at M6.
