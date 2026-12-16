# ADR 0005 — Versioned structured output contracts

**Status** Proposed

**Context.** [src/models.py](../../../src/models.py) uses permissive defaults and flattened dictionary properties. [src/crew.py](../../../src/crew.py) accepts wrapped JSON and free-form recipes, and [ui/__init__.py](../../../ui/__init__.py) extracts and renders multiple shapes.

**Decision.** Maintain separate Pydantic contracts for recipe and analysis success behind a versioned response envelope with workflow and a defined outcome. Require typed nested fields, explicit nutrition units and serving basis, bounded collections and strings, and finite, plausible quantities. Reject extra or missing fields under the frozen version. Treat valid empty results, non-food, and no dietary match as defined outcomes. Expose bounded technical errors and refusals via separate outcomes. Use provider structured generation when supported, with application-side validation for every provider path. Serve validated data with context-safe rendering. [Pydantic strict mode](https://docs.pydantic.dev/latest/concepts/strict_mode/)

**Alternatives.** Prompt-only JSON and formatter defaults hide errors. Provider schema enforcement alone couples correctness to external support. Keeping coercions in an explicit legacy adapter allows historical fixtures to be interpreted with recorded provenance.

**Consequences and validation.** Strict contracts can reduce rendered-result rates while improving traceability. Freeze schema artifacts and document supported versions. Introduce incompatible changes under a new version and keep older readers during migration. Run both workflow fixtures, provider capability tests, and comparative evaluation for validity and quality. Decide any bounded repair or retry policy before V2 validation.
