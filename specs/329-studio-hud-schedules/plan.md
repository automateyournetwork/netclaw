# Implementation plan

1. Extend the owner-bound [Studio editor](../../docs/WORKFLOW-EDITOR.md) using a small typed request surface. Keep read-only history available without scheduling. Check the session, origin, installation, runtime, private workspace and scheduling configuration on the server. Use a fixed worker and a bounded response.
2. Build schedule review from an immutable operations definition. Show the reviewed time and zone, exact version, engine, source, affected scope and lack of delivery. Separate the approval for a schedule from save and immediate execution. Removing a schedule requires its own review of the exact retained item.
3. Keep confirmation state on the server. Consume a short-lived session ticket once. Recheck the selected definition against its approved digest before registration and verify the exact job binding before removal. Preserve the existing metadata lock, scheduler dispatch policy and worker gate. Never wait on a long device read to list schedules.
4. Display lifecycle states, previous or current slots, next timestamp and verified run references. Use existing receipt checks for reports. If a reply is lost, reload schedules and verify history before attempting further action. Preserve the owner's chat recovery path.
5. Check isolated fixtures and the Linux browser flow with both engines. Document any guard-only runs, skipped cases, open questions and remaining operational limits. Restore the test environment without changing unrelated jobs.

## Request and response boundaries

The signed owner API uses `POST /api/hud/studio/editor` and the existing installation header. Advertise `capabilities.studioSchedules` only when the HUD editor and scheduling switches are on. Require `NETCLAW_STUDIO_EDITOR=1` and `NETCLAW_STUDIO_SCHEDULES=1` in the HUD process. Recheck plugin policy independently in Python. Never take gateway connection details or a shell command from a browser.

| Action | Browser input beyond action | Result |
|---|---|---|
| `schedules` | None | Up to 20 retained Studio schedules |
| `schedule` | Studio schedule ID | One current item |
| `prepareSchedule` | Name, numeric version, engine, definition digest and time selection | Checked graph, scope, timing, engine, digest and ticket |
| `createSchedule` | Ticket | Created or existing item |
| `prepareRemove` | Studio schedule ID and definition digest | Exact item and ticket |
| `removeSchedule` | Ticket | Removed Studio schedule ID |

Each item exposes the Studio ID, name, version, engine, source, definition, timing, state, next UTC occurrence, last slot and verified run ID if present. Withhold internal cron IDs and command payloads. Support inspection and removal of existing schedules from other supported Studio sources. Create only repeatable operations schedules. Use the existing five-minute, one-use editor ticket per owner session across all review types. Reject removal if the reviewed item changed before confirmation.

The removal ticket also holds a private digest of the registry entry and matching gateway job identity or absence. Check it under the schedule metadata lock. A gateway job that appears or changes after review requires another approval. Keep schedule changes independent of the manual editor writer so a long run cannot monopolize removal.

Use the [operator guide](../../docs/WORKFLOW-SCHEDULES-HUD.md) to review setup and recovery. The schedule panel checks the latest ten runs for the selected version. Require the exact schedule ID, slot, run, source, engine and definition. For older results use verified library history or the exact private chat report command.
