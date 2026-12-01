# Qualification sequence

1. Run the existing isolated setup, attachment, admission and recovery unit tests recorded in [verification](verification.md). Use fresh test homes and synthetic credentials.
2. Prepare a disposable supported 1.x installation with named sentinel records for owner history, enrollments, grants and prior operations. Measure before and after migration. Preserve the original copy. Record the exact source version.
3. Run the [placement and outage matrix](contracts/availability.md) against local test fixtures. Capture member-local evidence, configured bounds and original counters before disconnection, during total loss, when a quorumless peer returns and after restoration.
4. Use the normal installer in fresh standalone on-prem and cloud deployments. Prove actual placement and isolate dependencies explicitly. Run the internal hybrid cases and the separate peer export case. Reconcile effects by their original IDs. Protect and retire only resources created for this run.
5. Recover an original operation through HUD and VS Code. Record Mobile impact and actual qualification for affected paths. Enter measured results and remaining exceptions in verification before marking the tasks complete.

Ordinary named login and the emergency credential ceremony enter acceptance in [R15a](../../docs/roadmap/issue-310/briefs/R15a-local-login-recovery.md). Spec201 exercises the supported owner-bound path.
