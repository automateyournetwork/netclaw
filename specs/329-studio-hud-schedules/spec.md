# 329 · Schedule saved workflows in the NetClaw HUD

A single local OpenClaw owner can review when a saved workflow will run, register a one-time or daily job, inspect the outcome and stop future starts from Workflow Studio. Native NetClaw and optional Swamp run the same approved workflow through the existing OpenClaw cron integration. Scheduled reports remain private.

## Operator journeys

1. Choose a saved operations workflow and exact version. Select one engine for the whole graph, then a daily local time with an IANA time zone or a one-time UTC timestamp. Review the version, definition, scope, timing and effects before approving creation. Creating a schedule never dispatches a manual run.
2. Inspect retained Studio schedules and their state, next UTC occurrence and last slot. Follow a completed occurrence to verified history. A queued worker can still show the previous slot. A missing or uncertain result needs investigation before requesting another run.
3. Review the exact Studio schedule and approve removal. Stop future starts while preserving saved versions, run history and GAIT evidence. A worker that already claimed its slot may finish.

## Acceptance

- Preserve read-only defaults. Require a private local owner, supported installation, explicit HUD authorization, Studio scheduling opt-ins and the existing gateway policy. Keep credentials, paths, arbitrary command strings and unrelated gateway jobs outside the browser.
- Bind a short-lived, single-use approval to the reviewed operation and owner session. Recheck authorization, definition and timing at commit. Reject stale or ambiguous actions. Never retry a write automatically.
- Refuse one-use inputs even for a one-time schedule. Preserve duplicate recognition and the limit of 20 retained schedules. Never remove a changed or foreign job.
- Show the selected engine, source and exact version. Separate schedule identity and UTC slot from the NetClaw run, GAIT evaluation and optional Swamp execution. A scheduled execution has no model turn. Keep unavailable measurements distinct.
- Verify both engines against equivalent saved inputs. Exercise browser recovery, daily time zones, one-time UTC, overlapping states, removal and evidence after removal. Distinguish live observations, retained history and simulated checks.

General cron administration, free-form shell commands, outbound delivery, automatic retries and editing an existing timer in place are outside this scope.
