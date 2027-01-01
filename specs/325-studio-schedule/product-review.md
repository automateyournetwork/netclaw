# Scheduling product review

**Accepted for private administrator chat on the single-operator Linux lab.** OpenClaw cron started one daily native run and one one-time Swamp run of `birch-fabric v1 ops`. Both collected live data over pyATS SSH and returned the same healthy findings. No model activity was observed. All test schedules were removed.

[Setup guide](../../extensions/openclaw/studio-receipt/README.md#schedule-a-saved-workflow) · [Report retrieval](../../docs/WORKFLOW-REPORTS.md#schedule-a-report-and-retrieve-it) · [Chat examples](chat-examples.md) · [Verification](verification.md)

## Acceptance checklist

1. Require an authorized administrator in private main webchat and explicit execution and scheduling opt-ins. Limit management to Studio-owned jobs. Accept only explicit saved versions, engines, sources and valid times. Reject past one-time requests, unapproved inputs and one-use snapshots.
2. Bind the approval digest at creation and verify it again at execution. Keep device readiness, resource limits and GAIT checks. Verify that a changed approval cannot run under the old schedule.
3. Confirm that a real OpenClaw cron firing produces one attributable result per slot on each engine. Preserve the scheduled time, Studio schedule ID, NetClaw run ID, GAIT evaluation and optional Swamp history. Check for model events and usage records separately.
4. Retrieve an exact report and receipt after firing. Distinguish successful dispatch from successful collection. A skipped check establishes guard behavior only. Preserve uncertain attempts without blind retries.
5. Remove the test schedules. Confirm that future starts are disabled, retained evidence remains readable, and the managed topology returns to its original power state.

## Independent QA

Two QA engineers checked the source and the redacted evidence. The operator verified private GAIT evaluations, workspace logs, Swamp job history, the deployed configuration and topology state on the lab VM.

| Engine | Trigger on 31 December 2026 UTC | Start delay | Workflow | Cron duration |
|---|---|---:|---:|---:|
| Native | Daily at 22:02:00 | 11 ms | 17.554 s | 24.955 s |
| Swamp | Once at 22:03:20 | 43 ms | 19.294 s | 27.211 s |

Both reports showed six booted routers, 16 established BGP peer observations and six virtual images. The managed topology returned to eight stopped objects. Each cron history contained one successful execution. All 30 private chat commands had zero agent events, including the three lookups after the labeling fix. Neither firing had a model trace, usage record or model reply score. The workflow and cron timers overlap. This single pair cannot establish relative speed or token savings.

The reviewers caught a late-start check that could admit a worker more than ten minutes after its slot, and a result lookup that trusted the stored run ID. They rechecked the fixes. Admission now checks the actual slot deadline. The lookup verifies the approved workflow definition, GAIT evaluation, schedule ID and slot before showing a run. The [verification record](verification.md) includes the Linux test results. The live exercise did not span a daylight-saving transition, a second daily firing or an interrupted worker.

## Simulated users

Three agents chose read-only chat inputs. The operator relayed those inputs and supplied redacted replies for review.

- **On-call recovery passed.** `/studio-schedule list` and `/studio-schedule show SCHEDULE_UUID` led to the daily workflow's exact report. Repeating a separate Toronto schedule request returned the existing entry. After removal, both reports reopened byte-for-byte unchanged.
- **Audit passed.** The completed one-time job linked to the Swamp run and its receipt. An unknown schedule ID disclosed no job details.
- **Usage interpretation passed.** The two runs appeared as model-free in usage. The comparison showed matching findings and no model scores.

**Trigger labels fixed and rechecked.** All three agents initially found the shared “direct command” label ambiguous. After removal, they reviewed fresh history and usage replies. Each scheduled row now identifies the trigger, UTC slot and schedule ID. The mixed history showed both scheduled runs alongside an earlier manual run labeled “direct command.” The original reports stayed unchanged.

**Remaining presentation issue.** Engine totals still group both trigger types under “direct.” This count means model-free executions. Use individual rows to distinguish manual and scheduled activity.
