# Rationale and constraints

[Earlier onboarding](../321-workflow-onboarding/verification.md) identified 26 pending skills declaring pyATS. The first rollout uses three narrow operations that can be checked on virtual IOS XE routers. The [parallel operations skill](../../workspace/skills/pyats-parallel-ops/SKILL.md) distinguishes the threaded multi-device method from native pCall. This release uses the former. A single MCP call can represent six SSH reads.

The [upgrade procedure](../../workspace/skills/pyats-upgrade-readiness/SKILL.md) requires more than the software image. Summarize available version and image observations only. [Platform health](../../workspace/skills/pyats-platform-health/SKILL.md) also covers physical sensors, which an IOL lab cannot validate. Expose CPU and memory with an explicit scope note. License enforcement and reporting remain outside the adapter.

The [prior evidence](../320-workflow-operations/verification.md) showed that a model can transcribe identifiers incorrectly while retaining the operational values. Retain verbatim, line-presence, run-reference and original-delivery checks independently. Native and Swamp responses differ in length because Swamp includes its own extra reference.
