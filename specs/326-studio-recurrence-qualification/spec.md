# 326 · Recurring jobs and gateway recovery

An operator can schedule the same reviewed workflow through native NetClaw and optional Swamp and distinguish a queued job, an active claim, and a verified result. A restart must preserve the retained job identities. An operator can look up the original slot after a later run.

- Keep the saved workflow, approvals, source, job identities, zone and time fixed for two consecutive daily occurrences. Never count a manual invocation or a clock adjustment as a scheduled day.
- Verify a controlled restart before dispatch and a short outage spanning a due time. Record late starts against the intended slot and distinguish pre-dispatch recovery from interruption of a workflow in progress.
- Exercise simultaneous due times with one and two OpenClaw workers. Permit one scheduled writer per operator through GAIT readback. Recheck admission after waiting. Leave schedule management available.
- Preserve the normal report structure, receipts, scope guards and no-model command path. Verify exactly one evaluation per successful slot and record rejected or uncertain attempts separately.

See the [operator guide](../../docs/WORKFLOW-REPORTS.md) and [verification record](verification.md).
