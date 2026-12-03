# Bounded R17 kickoff review

The objective for each pass was to check the standalone R17 scope against the pinned R16 base, both enforcement points, delegation, approvals, audit, native clients and release gates. Each pass reread the current artifacts, corrected a discrepancy and checked its evidence. The installed Ralph setup and stop hook ran under a three-pass cap. Codex supplied its own review summaries to the hook. No background loop remains.

| Pass | Finding | Correction and check |
| --- | --- | --- |
| 1 of 3 | Existing native clients retrieve an operation through the requester's reference. R16 group admission also provides insufficient data for resource rights. | Compared both clients and the SSO projection to the new stories. Required an independently authorized approver inbox and explicitly verified entitlement inputs at both enforcement points. |
| 2 of 3 | A blank resource policy had no trusted first writer. A requester could otherwise appear independent using another account whose credentials they control. | Added the single-use policy-management seed, separate credential enrollment, and a first Administrator/User journey. Checked current CLI, last-admin rules, SSO linking and installer documentation, then added matching tasks and acceptance. |
| 3 of 3 | The inherited first-admin path needed a fresh witness and the clean worktree initially could not load the member guard in five tests. | Reproduced concurrent bootstrap and administration through the actual CLI on a disposable fixture. Restored matching local test dependencies, ran 104 Python and 15 HUD regressions and checked artifact links, requirement coverage, task dependencies, checkout isolation and R16 status. |

The first stop-hook invocation could not parse whitespace in the review transport. Compact JSON serialization fixed it, and the same bounded prompt restarted at pass one. Runtime R17 acceptance and human ratification are still open at the cap. Future implementation reviews use the same objective, at most three passes per review, with dated observations and original evidence. Stop for a human decision, an unknown effect, demonstrated acceptance or the iteration cap.
