# Visual scheduling verification

## Setup and scope

On 1 January 2027 UTC, a scripted Chromium session signed into a temporary owner-only HUD on the Linux lab VM. The test used a private home, an independent loopback OpenClaw gateway, an empty cron store, a private GAIT workspace copy and a real subnet calculator MCP. The original gateway and its daily qualification schedules were outside this test. No router credentials, CML changes or production schedules were needed.

Follow the [operator guide](../../docs/WORKFLOW-SCHEDULES-HUD.md) in a disposable environment. Use a unique name, future times and a fresh repeatable local workflow. Retain private identifiers for comparison. Do not publish gateway configuration, authentication material or raw receipts.

## Observed timer results

The operator saved `quartz-check v1` through the HUD for `192.0.2.0/27`. Each approval was a separate action. All four occurrences were dispatched by OpenClaw command cron after the registration browser closed. The times below are the scheduled slots. Durations measure just the workflow.

| Frequency | Engine | UTC slot | Workflow time | Observed next UTC start |
|---|---|---|---:|---|
| Once | Native | 02:51:00 | 2,661.519 ms | None |
| Once | Swamp | 02:51:30 | 5,765.039 ms | None |
| Daily | Native | 02:54:00 | 2,511.876 ms | 2 January at 02:54 |
| Daily | Swamp | 02:55:00 | 6,560.212 ms | 2 January at 02:55 |

All four scheduled reports were healthy. Each made one verified calculator call and returned 32 addresses, 30 usable. The eight step outcomes succeeded. The two comparisons showed matching status and result digest. The verifier checked the scheduled trigger, exact definition, slot, schedule and run identities, retained evaluation and active workspace GAIT turn. For each Swamp run it also verified the engine history, successful jobs and artifact digest. Both engines bypassed inference. Token counts and model reply accuracy are inapplicable.

The two pairs ran in native-first order. The VM also ran offline tests during this exercise. No claim is made about typical performance, chat latency, token savings, a second calendar day, physical devices or CML behavior. Overlaps, stale bindings and interrupted gateway writes used fixtures. The [product review](tasks.md) describes the simulated operator checks.

## Browser evidence

The [four timer measurements](evidence/results.json) use milliseconds and UTC slots. The original Chromium captures show the same saved version under [one-time native review](evidence/review-once-native.png) and [daily Swamp review](evidence/review-daily-swamp.png). The definition digest identifies the test workflow. The review screens precede registration. The isolated HUD had chat disconnected.

The [unconfirmed creation warning](evidence/lost.png) belongs to the separate Toronto recovery test below. The [empty schedule list](evidence/empty.png) shows the isolated registry after cleanup. The independent gateway check confirmed there were no remaining test jobs. The original qualification jobs used a different registry.

## Recovery, authorization and cleanup

- Changing the engine invalidated the displayed confirmation. Creation used keyboard approval. Authenticated requests for an unknown schedule returned HTTP 404. The 390-pixel schedule view kept its controls in the panel.
- A fifth registration targeted 11:35 America/Toronto. The harness dropped the successful response before it reached the browser. The operator explicitly selected the retained entry and verified the next start at 16:35 UTC. An intentional repeat after reconciliation returned the same schedule ID. Removal before its first occurrence left exactly the original four jobs.
- During review the team added a private job binding to deletion approvals and rechecked authorization after acquiring the metadata lock. Tests cover an absent job appearing, a matching job changing identity, a lost reply after deletion, a busy manual worker, wrong sessions, expiration and replay. The original four timer registrations preceded the final removal and recovery refinements. The recovery registration, all four report lookups and approved removals exercised the updated paths.
- The operator removed all four retained entries in the HUD. A separate read of the test registry and gateway confirmed zero remaining jobs. All four original report IDs, GAIT evaluations, workspace turns and both Swamp proofs still verified. The disposable gateway and both HUD services were stopped. The original gateway PID, two job definitions, next slots, five qualification timers and post-boundary history count were unchanged.
- An early harness check omitted the UTC suffix in its expected timestamp. The operator inspected the accepted job and continued with the three remaining timers. Two test corrections distinguished an unauthenticated HTTP 401 from a forbidden request and waited for a refreshed detail panel before clicking the report action.

## Linux regression commands

Run in a prepared checkout with disposable local state and both Python versions available.

```sh
for py in python3.12 python3.14
do
  "$py" -B -m unittest discover -s tests/workflow-studio -q
done
node --test extensions/openclaw/studio-receipt/index.test.js
python3 scripts/dev/run-contract-tests.py --suite workflow-studio
python3 scripts/dev/verify-spec-artifacts.py
python3 scripts/verify-catalog-coverage.py
python3 scripts/dev/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability
cd ui/netclaw-visual
npm run build
node --test src/hud-server/studio.test.js src/dashboard/studio-ui.test.js src/dashboard/ui.test.js src/dashboard/model.test.js
npm test
```

Both Python versions passed 349 tests each, including 15 HUD scheduling cases. All 20 plugin checks and 75 targeted HUD tests passed. The Workflow Studio contract suite, catalog coverage, specification artifacts and six reconciliation surfaces passed. The production build completed with a large-chunk warning.

## Full HUD suite and runtime caveat

The first full run on the VM's Node 24.24.0 installation stalled in two security suites during intentional server shutdown. The lab operator terminated only the stalled test workers. An isolated authentication check showed a child process exiting with SIGSEGV. Loading `ssh2` and immediately exiting reproduced signal 11 without starting the HUD, even after rebuilding dependencies with matching Node headers. A plain process exited normally. The precise native dependency cause remains unresolved.

| Linux runtime | Dependency setup | Authentication and route checks | Full suite |
|---|---|---:|---:|
| Node 22.22.1 | Original offline installation | 16 passed | 910 passed, 1 skipped |
| Node 24.24.0 | Separate clean copy with `npm ci --offline --ignore-scripts` | 16 passed | 910 passed, 1 skipped |

Both suites ran without changing assertions or excluding any test files. Both skipped the three-voter test because a qualified `rqlited` binary was unavailable. The 75 targeted tests are included in the full suite. The second dependency configuration was diagnostic. It does not qualify the default Node 24 native dependency installation. The real browser and timer checks used the original Node 24 installation. No dependency, lockfile or production runtime setting was changed to mask the crash.
