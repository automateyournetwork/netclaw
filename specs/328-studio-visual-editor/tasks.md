# Qualification checklist

- [x] Preserve browsing by default. Require an opted-in owner, installation, current runtime and session-bound ticket for every save or run.
- [x] Validate typed operations, aliases, order and dependencies server-side. Reject changed inputs and stale or duplicate approvals. Preserve unrelated drafts.
- [x] Check local and six-router starters, version loading, edit and save, distinct execution review, both engine paths and report recovery.
- [x] Check GAIT evaluation records, actual device coverage, direct execution, privacy and controller safeguards.
- [x] Review desktop, narrow screen and keyboard interactions with simulated operators. Record Linux regression results and limitations separately.

## Product review

**Accepted for the opt-in single-owner Linux OpenClaw editor.** The operator reported a successful build, 63 passing targeted tests, 334 passing Workflow Studio tests on each of two Python versions and 20 passing plugin tests. The editor still requires an active GAIT session, approved local bindings and separate authorization for each run. This review covers the reviewed operations in the catalog and the two starter journeys.

The [guide](../../docs/WORKFLOW-EDITOR.md) covers separate save and execution approvals. See [Linux verification](verification.md) for test scope and reproducibility. Independent QA checked the authorization boundary and compared the Linux operator's two reports with the HUD comparison. A refresh regression reset the selected version and tab. The fix keeps the request key out of React's component identity. Other review findings led to exact lookup beyond the 100-version index, a warning about the scheduler window and recovery instructions that survive navigation between HUD views.

The six-router starter became `cedar-studio v1`. Version 2 moved the image inventory before BGP and selected Swamp as its saved default. Only v2 ran. Native ran first and Swamp second. Both verified reports followed the revised order, matched on status and result digest and covered six virtual routers, six image observations and 16 established BGP peer observations. Each engine performed 12 live SSH reads through two batched pyATS calls.

| One matched direct pair | Native | Swamp | Swamp − native |
|---|---:|---:|---:|
| Workflow (ms) | 15,696.366 | 24,970.163 | +9,273.797 |
| Approval click to verified report (ms) | 20,477 | 28,942 | +8,465 |

The timers overlap. A single pair checks functional parity. Both runs bypassed inference. There were no measured pairs for cached input, uncached input, output, total tokens or chat accuracy. This sample cannot establish typical performance or billing savings.

## Simulated operator checks

Three agents chose scenarios and reviewed the Linux operator's browser evidence. These were scripted checks. Desktop controls were visible at 1,560 pixels. At 390 pixels the graph scrolls within its panel. The user can also inspect each dependency in the review list.

- **On call.** The browser deliberately dropped a completed native response for `oncall-prefix v1`. The warning named the workflow, engine and UTC request time. History recovered one GAIT-verified report for `192.0.2.0/28` with 16 addresses, 14 usable. No retry was needed.
- **Audit.** The operator reopened v1, changed the prefix to `192.0.2.0/29` and reviewed the new version by keyboard. The saved v2 screen showed a distinct digest and required a new run approval. The subsequent library and GAIT checks confirmed both original inputs, the parent digest and each separate save event. An unknown run ID was refused.
- **Capacity.** The reviewer inspected the latest matching pair in **Compare engines**. The comparison used v2 because v1 had no runs. It showed both outcomes, the matched workflow duration and the absence of token measurements.
