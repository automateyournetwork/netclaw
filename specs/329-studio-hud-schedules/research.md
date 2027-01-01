# Reuse the existing scheduler

The [chat command](../../extensions/openclaw/studio-receipt/README.md#schedule-a-saved-workflow) and [scheduling implementation](../../scripts/workflow_studio/scheduling.py) already define the lifecycle. Keep one schedule store and one OpenClaw command job per retained schedule. A second scheduler would duplicate state, device reads and audit events.

The [execution guard](../../scripts/workflow_studio/schedule_run.py) verifies the saved definition, approved local bindings, source and input repeatability. Apply those checks to creation and keep dispatch checks intact. A private snapshot consumes its alias once. A new schedule cannot target that operation.

One-time requests use UTC with seconds and must be at least 60 seconds ahead when registered. Daily requests use a local minute and zone. A missing local minute can be skipped. A repeated hour permits at most one start per local date. OpenClaw chooses catch-up behavior. Studio rejects starts ten minutes late or later.

The gateway may have accepted a request even if the browser loses its response. Creation persists intent before registering a job. Removal revokes the local binding before deleting a matched job. Preserve visible pending, unconfirmed and interrupted states so the operator can reconcile them. A gateway status by itself cannot prove a workflow result.
