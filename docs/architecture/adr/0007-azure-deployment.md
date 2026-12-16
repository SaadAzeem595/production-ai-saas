# ADR 0007 — Azure Container Apps release target

**Status** Proposed

**Context.** [The App Service workflow](../../../.github/workflows/master_saad-ai-nutrition.yml) targets a Production slot and [the registry workflow](../../../.github/workflows/deploy.yml) builds a container. [Dockerfile](../../../Dockerfile) and the App Service workflow use Python 3.11, while [.python-version](../../../.python-version) and [runtime.txt](../../../runtime.txt) indicate 3.13. Live production topology requires operator verification.

**Decision.** Stage V2 in separate Azure Container Apps resources. Preserve current production through validation. Use a reviewed ACR image by digest, pinned Python and dependency resolution, explicit port and startup command, HTTPS ingress, managed identity and scoped secret references. Use Python 3.11 as the compatibility trial baseline until the runtime matrix confirms the chosen version. Set startup, readiness, and liveness probes with appropriate dependency checks. Exercise multi-replica operation and webhook continuity with disposable state. Use tested traffic shifting between schema-compatible V2 revisions under one ledger authority. [Azure probes](https://learn.microsoft.com/en-us/azure/container-apps/health-probes) · [Secret management](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets) · [Revision traffic splitting](https://learn.microsoft.com/en-us/azure/container-apps/traffic-splitting)

**Alternatives.** App Service could be retained for V2 if the team confirms it meets rollout and operational requirements. Kubernetes adds operations and deployment ownership beyond current needs.

**Consequences and validation.** The target introduces cloud and database egress, cold-start and capacity constraints. Confirm container context exclusions, queue behavior, resource sizing, trusted ingress, rollback image and recovery thresholds. Approve a separate production release after the [staging gates](../../product/roadmap.md) and follow the [migration procedure](../migration-strategy.md).
