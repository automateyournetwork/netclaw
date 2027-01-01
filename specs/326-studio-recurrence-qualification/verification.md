# Workflow Studio · live qualification through day one

**Restart recovery and overlapping jobs passed. Multi-day qualification remains open.** All ten scheduled commands produced one healthy report each. Four pairs were one-time jobs and one pair was the first daily occurrence. A second consecutive daily occurrence is required.

## What ran

On December 31, 2026, the team used private OpenClaw webchat and the gateway's actual clock on the Linux VM. The saved six-router workflow used the same approved definition, source and targets on native NetClaw and Swamp. The lab supplied six virtual IOL XE routers, a management switch and an external connector. CML and pyATS MCP calls checked power, BGP and software images via read-only collections. A separate live pyATS SSH check matched the expected map of 16 directional peer observations before and after testing.

| UTC slot | Scenario | Native workflow | Swamp workflow | Cron overlap |
|---|---|---:|---:|---:|
| 23:38:47 | Default gateway baseline | 15.87 s | 20.54 s | 0 s |
| 23:43:02 | Two workers | 16.73 s | 22.02 s | 24.30 s |
| 23:47:08 | Two workers and live status | 18.14 s | 18.45 s | 25.58 s |
| 23:50:55 | Gateway offline at trigger | 17.93 s | 18.69 s | 0 s |
| 23:56:00 | First daily occurrence | 15.54 s | 22.93 s | 0 s |

Native averaged 16.84 s and Swamp 20.53 s inside the workflow. Native ran first in every pair and the first pair used the earlier implementation. These are operational observations across different conditions. They cannot establish an engine speed advantage. Cron duration includes startup, queueing inside the worker and verification. Dispatch delay is measured separately.

## What the evidence establishes

- **Overlap.** OpenClaw dispatched two processes concurrently in both two-worker trials. Studio serialized the scheduled writers. The first result appeared before the next claim in both 250 ms sampling traces. Chat distinguished `running` from `queued` on retest. The previous-slot warning has regression coverage. Its live daily use has yet to be observed. Default gateway concurrency was restored.
- **Recovery.** The gateway was inactive from 23:50:41 until the start request at 23:51:02. Automatic dispatch followed the original slot by 13.054 s for native and 37.568 s for Swamp. Each original slot produced one evaluation. The gateway also restarted before and after the daily pair. The same two schedules and gateway job IDs survived with the expected next times. No live workflow was killed mid-execution.
- **Reports.** Ten of ten private chat reports matched their verified six-section Markdown renderings. All five pairs agreed on normalized findings, including six booted routers, 16 established peer observations and six images. Every run had the expected provider calls, one verified workflow receipt and a matching workspace GAIT turn. Each Swamp run also matched its recorded workflow history and artifact. No extra evaluations were found for the workflow.
- **Usage.** No model turn was observed. Cached input, uncached input, output and total model tokens are inapplicable. There is no measured token saving or model accuracy score for this path.
- **Operator checks.** Post-restart list and show, ten-run history and usage, prior receipt retrieval, unknown-ID refusal and an adjacent two-pair comparison passed. The comparison rehearsal used the outage and first daily pairs. The first history assertion missed the newline before the closing Markdown fence. The corrected assertion matched the stored response without rerunning the workflow.

## Remaining qualification

Both daily jobs are due again at **23:56 UTC on January 1, 2027**. The lab returned to its original stopped state between windows. The CML Personal license rejected API-token creation. No temporary token was issued. A fresh interactive session must cover boot, execution and shutdown. The VM's guarded startup check runs eight minutes before the slot. Without readiness it attempts to remove only the two qualification jobs. Independent shutdown and cleanup timers are armed. The VM must stay up for these transient timers.

After the second slot, verify both original identities, the next due time, the first day's Swamp receipt, the two actual daily pairs and removal of the test jobs. A skipped day or a manual run cannot close this check.

## Regression checks

On the Linux VM all 312 Workflow Studio tests passed separately on Python 3.12 and 3.14. All 18 plugin tests passed. The suite covers queued duplicates, revocation, opt-out, stale work and timing boundaries. Fixture results are excluded from the live counts.
