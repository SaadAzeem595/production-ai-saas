# V1 baseline limitations

## Legacy defects observed in source

| Boundary | Finding |
| --- | --- |
| Identity and ownership | The hidden browser field and caller-provided billing IDs act as the subject. No server-side Clerk session verification or ownership check appears on these paths. The application logs the supplied ID. [app.py](../../app.py) · [Clerk browser integration](../../ui/head_auth.html) |
| Upload | `analyze_food` saves a shared relative image path. Concurrent submissions may overwrite another upload. The internal preprocessing helper also accepts path and URL inputs and may return raw encoded bytes after some failures. [app.py](../../app.py) · [src/tools.py](../../src/tools.py) |
| Output | Malformed analysis can be carried in a raw wrapper and displayed with fallback dish or portion labels. Recipe parsing can recover prose. Model and exception text can be interpolated directly into HTML. Ingredient filtering follows the model response and cannot establish allergy safety. [src/crew.py](../../src/crew.py) · [ui formatter](../../ui/__init__.py) |
| Charging and storage | The callback deducts before workflow validation and execution. The JSON store serializes individual loads and saves, leaving gaps across read-modify-write operations. Corrupt input falls back to empty state and save failures can be swallowed. [app.py](../../app.py) · [credits_manager.py](../../credits_manager.py) |
| Stripe | Checkout and return effects occur on GET, redirect origin comes from the request, and the browser return drives fulfillment. Sequential deduplication does not establish concurrent idempotency. History filters a bounded global list by caller-selected ID. [app.py](../../app.py) · [credits_manager.py](../../credits_manager.py) |
| Packaging and diagnostics | A broad container copy and exploratory probes increase exposure risk. Provider failures and some application errors can enter logs or output. [Dockerfile](../../Dockerfile) · [src/tools.py](../../src/tools.py) · [Threat model](../security/threat-model.md) |

## Research and verification limits

- The reconstructed Windows environment resolves declared minimums at the time of setup. Original deployment package versions, model revisions, runtime settings and live artifact equivalence remain unverified.
- Dataset labels describe intentionally generated scenes. The chana chaat example has an authored illustration label, with measured composition and photographic annotation still pending. The dataset is suitable for replay and scorer checks. Empirical generalization and nutritional accuracy require approved measured and independently annotated inputs.
- Scripted failures, success, costs and labels have no evidentiary value for provider quality or availability. The single scripted allergy violation checks whether the scorer detects an explicit excluded term even after a compliant filtering step. The rubric does not assess cross-contact, trace allergens, or ingredient safety in free prose.
- A synthetic ASGI client and direct callback calls do not establish browser sign-in, queue semantics, or live Stripe compatibility. Static concurrency defects remain outside the offline verification claim.
- M0 reviewer sign-off, independent rerun, dataset governance, provider availability, and measured-trial thresholds require the owners identified in the [migration strategy](../architecture/migration-strategy.md#open-decisions).
