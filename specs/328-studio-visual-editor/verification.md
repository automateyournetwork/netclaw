# Phase 3B verification

The opt-in editor passed the two starter journeys on an isolated Linux OpenClaw installation. The [operator guide](../../docs/WORKFLOW-EDITOR.md) describes the prerequisites. Chromium used an authenticated loopback HUD with browser security enabled. The isolated installation had no chat gateway or running schedules. These checks exercise direct HUD execution. They do not test chat, billing or multi-day schedules.

## Reproduce the functional checks

1. Open **Workflow Studio → Open visual editor**. A fresh library should allow a local subnet preview before the database exists. Save the version and run it on native with the local subnet MCP. The preview left the database absent. The first save created it and the run returned healthy.
2. With the approved six-router CML topology converged, save the six-router starter as v1. Reload it and move image inventory before BGP. Change the default from native to Swamp. Review, then change the step ID. The prior approval disappeared. Review again and save v2. Verify both definitions and the v2 parent digest.
3. Approve v2 once on native and once on Swamp. Inspect both receipts and **Compare engines**. Match each run ID and definition against the library, the retained GAIT evaluation and the active workspace GAIT turn. Verify Swamp history for its run. Check coverage separately from digest parity.
4. Save a local subnet workflow for `192.0.2.0/28`. In a test browser intercept the response to the approved native run after the backend completes and discard that reply. Recover through **Back to library** without submitting again. Verify the original run ID against the independently captured response. Reopen v1, change the input to `192.0.2.0/29` and use the keyboard to review and save v2. Do not execute v2.

## Observed results

The [desktop editor](evidence/graph.png) and [390 px editor](evidence/mobile.png) show the unsaved `cedar-preview` starter with its built-in example aliases. The [engine comparison](evidence/comparison.png) shows the separate saved `cedar-studio v2` test below. The chat badge reflects the disconnected test gateway. The screenshots are browser captures. Private receipts and the test library are excluded.

The [two observation rows](evidence/results.json) list workflow and browser timings in milliseconds. Each row represents one run. `exact` means that the report returned to the browser matched the corresponding library report. `gait` records the evaluation and workspace checks. `swamp_history` applies only to Swamp. These aggregate observations allow the timing differences to be recalculated without access to the raw receipts.

| Six-router v2 | Native first | Swamp second |
|---|---:|---:|
| Verified result | Healthy | Healthy |
| Workflow time | 15.696 s | 24.970 s |
| Approval click to report | 20.477 s | 28.942 s |
| Live pyATS SSH reads | 12 | 12 |
| Established peer observations | 16 | 16 |
| Image observations | 6 | 6 |

The same saved definition ran twice against six CML virtual routers. Two batched pyATS calls per engine each covered all six targets. The reports followed the edited step order, had no skipped reads and matched on status and result digest. Each matched its independently retrieved report and both GAIT records. Browser times include the workflow. One pair in fixed order establishes functional parity only. Neither run invoked a model. Cached input, uncached input, output, total tokens and chat accuracy have no measured pairs. The controller confirmed all eight topology nodes stopped after the test.

The dropped response produced an unconfirmed warning. The recovered report exactly matched the original response. There was one subnet run in the library, against v1. An unknown run ID was refused. After the revision, both prefixes were intact and v2 referenced v1. All four saves across the two browser workflows matched distinct accepted GAIT events and their workspace turns.

The team reviewed the graph at 1,560 and 390 CSS pixels and verified saved-version and recovered-history access at 390 pixels. The graph scrolls inside its panel. These were scripted simulations. The live engine pair preceded final UI refresh, recovery and workspace guard refinements. The final browser checks used the local provider and the six-router preview without another device run.

An early browser run failed the origin check because the headless launcher disabled web security. Removing that test flag let the browser send a normal same-origin request. The server continued to require the origin check. A targeted refresh test also exposed a selection reset. The final suite passed after the UI fix.

## Regression checks on Linux

| Check | Result |
|---|---|
| Workflow Studio unit tests on Python 3.12 and 3.14 | 334 passed on each |
| OpenClaw receipt plugin | 20 passed |
| HUD test suite | 898 passed, 1 skipped, 0 failed |
| Targeted HUD checks included above | 63 passed |
| Production HUD build | Passed with bundle-size warning |
| Workflow Studio offline contracts | Passed |
| Specification artifacts and six MCP reconciliation surfaces | Passed |

The skipped three-voter integration test requires a qualified `rqlited` binary. No cluster behavior is claimed. The 20 reviewed operations were available to the editor. Only the local calculator, CML readiness, fleet BGP, image inventory and private report paths were exercised end to end.

During packaging, a proposed documentation pointer in the pinned chat skill changed its digest. The offline contracts caught the mismatch with one failure and eleven errors. The draft keeps the original skill and catalog pins. The editor entry points are in the README, TOOLS and HUD guides. The regression counts above apply to the restored skill.

Run these checks in a disposable Linux checkout with HUD dependencies installed.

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
npm test
```
