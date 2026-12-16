# AI Nutrition Coach repository instructions

Read [the PRD](docs/product/PRD.md), [current architecture](docs/architecture/current-architecture.md), and the [ADR index](docs/architecture/adr/README.md) before changing behavior. Use the [roadmap](docs/product/roadmap.md) to identify prerequisites and the [migration strategy](docs/architecture/migration-strategy.md) for release gates and decision ownership.

- Keep V1 reproducible at its recorded commit. Use an isolated working copy, synthetic credit state, approved fixtures, and nonproduction credentials for experiments. Follow the [research methodology](docs/research/research-methodology.md) when comparing workflows.
- Scope changes to the requested task. Preserve the Gradio upload, recipe, nutrition analysis, and billing journeys during the transition. Route sensitive actions through shared server-side authorization and business rules.
- Derive user identity from verified Clerk sessions. Keep Stripe fulfillment and credit balance changes transactional, auditable, and idempotent. Review the [threat model](docs/security/threat-model.md) when touching identity, billing, uploads, provider calls, or deployment.
- Treat model responses and user input as untrusted. Validate against a versioned contract and escape data for the rendering context.
- Use fixtures or isolated test resources for checks. Keep environment values, credentials, real user records, payment payloads, images, and prompts out of output and version control. Review build contents before packaging the repository.
- Obtain explicit authorization for production deployment, database writes, billing configuration changes, commits, and pushes. Branches that trigger delivery workflows require release coordination.
- Record verification evidence, residual risks, and open decisions in the change handoff. See [CONTRIBUTING.md](CONTRIBUTING.md) for review expectations.
