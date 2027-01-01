# Qualification checklist

- [x] Verify the local owner, installation, runtime and opt-in boundary. Retain existing browsing and manual execution behavior.
- [x] Verify exact-version and engine binding, timing validation, duplicate handling, capacity, one-use input refusal and no automatic dispatch on review.
- [x] Exercise explicit create and remove confirmations. Reject wrong-session, changed, expired and replayed approvals. Preserve unrelated jobs.
- [x] Inspect daily and one-time states, overlap, next UTC and last slot. Recover a lost response without an extra job or execution.
- [x] Compare equivalent native and Swamp results, verify GAIT evidence and optional Swamp history, and test report access after removal.
- [x] Review desktop, narrow-screen and keyboard flows. Distinguish simulated operator findings, fixture checks and live Linux observations in the acceptance record.

## Product review

**Accepted for the opt-in single-owner Linux OpenClaw HUD.** The operator used a temporary gateway with real OpenClaw cron and a local subnet MCP. Chromium exercised approval by keyboard. The operator reported 349 Studio tests passing on each of Python 3.12 and 3.14, 20 plugin tests and 75 targeted HUD checks. Tests covered overlapping workers and evidence retention after removal. See [Linux verification](verification.md) for detailed scope and cleanup.

The [operator guide](../../docs/WORKFLOW-SCHEDULES-HUD.md) covers the two HUD opt-ins, OpenClaw prerequisites and recovery. A product designer reviewed desktop and 390-pixel layouts. Browser changes following review clear a missing schedule selection, require an explicit choice during recovery, add a horizontal scrolling hint and distinguish an unavailable report from one outside the latest ten runs.

Execution QA identified a stale removal risk after an interrupted registration. A private server-side binding now covers the original registry record and the matching job ID or its absence. Replacing a matching gateway job or adding a previously absent one invalidates approval. Schedule management can proceed separately from a long manual editor run.

Reporting QA checked exact trigger, run, source, slot and engine matching. If the gateway removes a job but loses its response, the HUD refuses to delete an unmatched linked entry. A regression test covers this state and the guide explains reconciliation.

## Live schedule results

Independent review matched four distinct schedules, UTC slots, runs and GAIT evaluations against the two HUD comparisons. All four runs shared one saved definition and one result digest. All eight steps succeeded. Each execution made one calculator call for `192.0.2.0/27` and returned 32 addresses, 30 usable.

| Workflow duration | Native first | Swamp second | Swamp − native |
|---|---:|---:|---:|
| One-time pair | 2,661.519 ms | 5,765.039 ms | +3,103.520 ms |
| Daily pair | 2,511.876 ms | 6,560.212 ms | +4,048.336 ms |

The two one-time jobs completed with no next start. Each daily job fired once and showed the next UTC time 24 hours later. These checks cover a single day and local computation. They do not establish typical speed, dispatch delay, multi-day recurrence or CML device behavior. Both comparisons had zero measured pairs for model usage and chat accuracy. Scheduled runs bypass inference.

## Simulated operator checks

Three agents chose operator scenarios. The Linux operator exercised the HUD in an isolated browser and provided captures for review.

- **On call.** The operator dropped a registration reply for a separate native job set for 11:35 in Toronto. The reviewer matched the recovered entry to the next 16:35 UTC occurrence in January. Repeating the request returned the same schedule. This exercise tested recovery without waiting for that job to run.
- **Audit.** The reviewer matched both one-time schedules to their UTC slots, NetClaw runs and separate GAIT evaluations. The operator reported HTTP 404 for an unknown Studio ID.
- **Capacity.** The analyst selected one adjacent scheduled pair, inspected the run identities and compared the one-time workflow durations. A comparison step in the guide now explains how to verify each schedule and slot before interpreting the difference.
