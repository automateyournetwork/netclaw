# Bounded R17 reviews

## Kickoff

The objective for each pass was to check the standalone R17 scope against the pinned R16 base, both enforcement points, delegation, approvals, audit, native clients and release gates. Each pass reread the current artifacts, corrected a discrepancy and checked its evidence. The installed Ralph setup and stop hook ran under a three-pass cap. Codex supplied its own review summaries to the hook. No background loop remains.

| Pass | Finding | Correction and check |
| --- | --- | --- |
| 1 of 3 | Existing native clients retrieve an operation through the requester's reference. R16 group admission also provides insufficient data for resource rights. | Compared both clients and the SSO projection to the new stories. Required an independently authorized approver inbox and explicitly verified entitlement inputs at both enforcement points. |
| 2 of 3 | A blank resource policy had no trusted first writer. A requester could otherwise appear independent using another account whose credentials they control. | Added the single-use policy-management seed, separate credential enrollment, and a first Administrator/User journey. Checked current CLI, last-admin rules, SSO linking and installer documentation, then added matching tasks and acceptance. |
| 3 of 3 | The inherited first-admin path needed a fresh witness and the clean worktree initially could not load the member guard in five tests. | Reproduced concurrent bootstrap and administration through the actual CLI on a disposable fixture. Restored matching local test dependencies, ran 104 Python and 15 HUD regressions and checked artifact links, requirement coverage, task dependencies, checkout isolation and R16 status. |

The first stop-hook invocation could not parse whitespace in the review transport. Compact JSON serialization fixed it, and the same bounded prompt restarted at pass one. At the kickoff cap the runtime work and human review were open. The implementation and acceptance cycles below each had a fresh three-pass limit.

## Implementation · three passes

| Pass | Correction and direct check |
| --- | --- |
| 1 | Compared the initial policy evaluator with an independent role/action matrix. Added missing-device metadata and unknown entitlement denials, separate administrator activation, stale-revision rejection and per-target checks. Repeated the matrix and account authority tests on SQLite and group storage. |
| 2 | Raced first-administrator bootstrap and policy seed on three real mTLS voters. The other Borders enforced grant withdrawal, leader loss and quorum loss. Constructing the normal member exposed a flat-profile assumption in diagnostic selection. The wrapped production profile became the next pass’s test case. |
| 3 | Repaired wrapped profile selection and ran a real enrolled TLS read on both member runtimes. Checked two organizations, native approvals and a separately reviewed RESTCONF restoration. Preserved the uncertain original after a lost HTTP reply. The hook stopped at its configured cap. |

## Acceptance · three passes

| Pass | Correction and direct check |
| --- | --- |
| 1 | An initial device status design could expose a result after a slow fetch and policy withdrawal. Rechecked the session and old/current resource scope after recovery. Saved machine signatures before fallible result audit. Tested original recovery after withholding the reply and changing leaders. |
| 2 | A permit obtained at the MCP boundary preceded SSH login. Added a one-use check at the device command, pinned its broker in the packaged profile and withdrew access after the actual SSH login. Zero commands followed withdrawal. The normal frozen Hermes executable exposed zero TCP listeners and returned one signed result. |
| 3 | The migration contract promised original lookup after switch-off. Added status-only recovery for existing standalone, grouped and external operations with current account and scope checks. A fresh leader recovered a staged signature with its member offline. Verified a disabled origin could retrieve the member’s original signature without a new effect. Completed ordinary-app URL delivery and native Face ID cancellation, checked cross-scope audit pagination and reconciled the receipt and release ledgers. |

Each cycle kept its own setup, progress transcript and stop-hook receipt under the [private evidence index](../receipt-index.json). Code and customer release acceptance remain separate decisions. An uncertain campaign retains its original evidence and operation identity.
