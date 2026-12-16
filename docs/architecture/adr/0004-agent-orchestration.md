# ADR 0004 — Preserve the active workflow runner

**Status** Proposed

**Context.** [src/crew.py](../../../src/crew.py) imports CrewAI conditionally, exposes `crew().kickoff()`, and executes both workflows through direct tool calls. [src/tools.py](../../../src/tools.py) has tool wrappers and provider routing. Agent/task YAML describes the domain roles. The active `kickoff` methods implement a deterministic call sequence.

**Decision.** Retain the two workflows, their step ordering, and the CrewAI-shaped interface during the core upgrade. Wrap the flow in an application service that owns job state, credits, input limits and validation, and records provider outcomes. Keep model calls outside database transactions and give model/tool execution no billing or identity authority.

**Alternatives.** Native CrewAI execution or another orchestration framework could be evaluated for durable workflow state, tracing or provider support. Either changes the measured intervention and adds runtime and dependency work. A full rewrite of the current runner adds risk to parity without addressing the current identity or credit defects.

**Consequences and validation.** Confirm step parity and runtime compatibility, including the conditional CrewAI import path. Record the active runner in research manifests. Reopen this decision with measured evidence of a reliability, observability, or maintainability gap and compare candidate runners on the same fixture and provider configurations.
