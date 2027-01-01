# Release checks

- [x] Verify owner, tenant, runtime and method restrictions. Reject unsupported arguments and suppress private diagnostic output.
- [x] Exercise empty, unavailable and changed evidence. Verify version digests, GAIT projections, prior schedule markers and bounded comparison windows.
- [ ] Review navigation, keyboard access, narrow screens, report structure, copy-only actions and stale request handling.
- [ ] Test explicit saved-run routing and refusals on both engines. Confirm opt-in, no duplicate execution, verified receipt and no model activity.
- [ ] Review Linux test evidence, rerun corrected cases and document remaining gaps. Keep simulations and live observations separate.

## Product review

The team reviewed the [operator guide](../../docs/WORKFLOW-HUD.md), Linux test results and signed-in browser captures at 1536 and 390 pixels. Two QA reviewers checked authorization, the explicit chat grammar, the shared direct-run guard, the separate scheduled writer guard and the interpretation of paired results. They rechecked fixes for a writable GAIT lookup, selection drift after refresh and malformed comparison rows.

Three simulated operators reviewed the browser evidence. The on-call reviewer recovered a saved report with six booted routers and 16 established peer observations. The auditor matched the report and receipt commands to the selected direct run. The capacity reviewer identified one comparable direct pair on a page containing ten direct and scheduled runs. Neither engine had measured model tokens on that page. The screenshots alone cannot verify receipt delivery or a historical schedule's current state.

The reviewers identified ambiguous gateway status and a mobile table with more columns off-screen. Studio now labels HUD chat availability separately and adds a scroll cue when a table overflows. Run history abbreviates IDs. Operators should confirm the full ID and any schedule slot in **Evidence**.
