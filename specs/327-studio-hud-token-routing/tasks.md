# Release checks

- [x] Verify owner, tenant, runtime and method restrictions. Reject unsupported arguments and suppress private diagnostic output.
- [x] Exercise empty, unavailable and changed evidence. Verify version digests, GAIT projections, prior schedule markers and bounded comparison windows.
- [x] Review navigation, keyboard access, narrow screens, report structure, copy-only actions and stale request handling.
- [x] Test explicit saved-run routing and refusals on both engines. Confirm opt-in, no duplicate execution, verified receipt and no model activity.
- [x] Review Linux test evidence, rerun corrected cases and document remaining gaps. Keep simulations and live observations separate.

## Product review

**Accepted for local owner-only HUD reads and explicit saved-run commands in private OpenClaw webchat.** The [operator guide](../../docs/WORKFLOW-HUD.md) describes the supported workflow. Browser execution, general language routing and the separate assisted pilot are outside this decision.

Two QA reviewers checked authorization, the explicit chat grammar, the shared direct-run guard, the separate scheduled writer guard and paired results. They rechecked fixes for a writable GAIT lookup, selection drift after refresh and malformed comparison rows. Linux passed 47 targeted HUD checks, 20 plugin checks, 16 GAIT checks and 322 Studio tests on each of Python 3.12 and 3.14. The full HUD suite passed 882 checks and skipped one unavailable three-node fixture. See [verification](verification.md) for the build, earlier failures and test boundaries.

**Independent recalculation.** All 40 distinct direct runs used one definition and returned identical healthy findings. Each engine started first ten times. The 20-pair HUD comparison matched the ledger to displayed precision. Native averaged 17,352.230 ms and Swamp 21,273.359 ms inside the workflow. Native finished faster in 19 pairs. The harness verified 40 exact replies. The HUD correctly showed no measured token or model reply pairs. These runs cannot establish a billing advantage.

**Simulated operator review.** Three agents reviewed signed-in Chromium captures at 1536 and 390 pixels. The on-call reviewer recovered a report with six booted routers and 16 established peer observations. The auditor distinguished the schedule, NetClaw run, Swamp run, UTC slot and GAIT commit. The capacity reviewer identified seven measured turns and 13 direct runs per engine on a separate historical page. That page is excluded from the 20 fresh pairs.

Studio now identifies HUD chat availability separately and displays a scroll cue for overflowing tables. A retained scheduled report can still contain the shared “Direct Studio command” note. Use **Scheduled** and the slot in **Evidence** to identify the trigger. Historical results cannot establish whether a timer is still active.
