# Spec Kit cross-artifact review

The [requirements](spec.md), [plan](plan.md), [protocol](contracts/workspace.md) and [delivery tasks](tasks.md) cover FR01–FR10. T003 addresses data placement, T004 identity, storage ownership, limits and audit, T005 isolated runtime execution, T006 client state, T007 upgrade, and T008 deployment and fault qualification. T009 checks the release evidence. The numbered feature remains independent of SSO and resource-scoped authorization.

| Review finding | Resolution |
| --- | --- |
| A named group login alone does not pin the account's data location. | Bind the approved cohort fingerprint to the immutable subject at the named authority. A second Border with a different digest fails before touching user data. |
| A successful data quorum does not prove the identity quorum is current. | Verify both authorities, inspect the signed cluster and recheck the session at delivery. Collect distinct evidence for each quorum after an actual home failure. |
| An unavailable worker can leave a real model call uncertain. | Reserve a specific worker identity and nonce before first dispatch. Query that worker for a result. Use a different approved worker only for a new intent. |
| Role administration or a matching display name cannot prove ownership of an old chat. | Require both a current original-owner session and possession of the old binding. Restore visible messages as stored content in an atomic import. |
| Native sign-in does not establish actor isolation across clients. | Use two equal-display-name subjects. Test owner and peer paths from Chrome, the VS Code extension host and an iOS simulator at the ordinary product entry points. |
| A read-only stored terminal record cannot establish network session behavior. | Attach subsequent requests to an owned terminal and its selected worker. Qualify actual SSH transport, pinned host identity and separate synthetic device accounts. |
