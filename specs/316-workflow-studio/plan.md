# Implementation plan

1. Use a strict chat command grammar and a private runtime-specific SQLite database with immutable saved workflows and separate run records. Serialize execution per installation and reject concurrent calls.
2. Normalize synthetic and managed pyATS evidence. Compare against prior complete runs. Assess incomplete coverage separately from confirmed failures.
3. Bind each request and outcome to a GAIT operation ID. Provide an opt-in Swamp assertion workflow in an operator-controlled installation. Send counts only.
4. Package the skill and operator guide. Test isolated runtime homes, error paths, replay, GAIT and adapter contracts. Existing skill deployment, pyATS and audit components require no new MCP registration or installer package. This draft doesn't cut a release.

5. Verify original evaluation events before receipt reads or usage imports. Use GAIT MCP to record chat operations and check log readback. Preserve post-commit errors for operator reconciliation.
6. Publish aggregate results and sanitized per-turn counters. Keep the private lab harness, access material, topology and transcripts out of the repository.

## Release and rollback

This draft requests maintainer review of the BGP pilot only. No release is reserved. The proposed feature bump from 2.2.8 is 2.3.0. Before merge, coordinate against current main, run `python3 scripts/dev/prepare-release.py --bump minor --spec 316`, inspect the proposal, then use `--apply`, finish the changelog and release notes and run `--check`. No tag or publication is part of this draft.

Deploy the matching skill and scripts together. There is no new MCP registration, HUD control, mandatory Swamp package, credential environment variable or scheduled job. The local library creates missing tables on first use. Existing reports remain readable. An older trace missing full tool results cannot be newly reconciled. Use an isolated operator account. To roll back, disable the skill and restore the previous source and catalog together. Retain the library and audit trails. Revoke temporary CML access separately. No router rollback is required.
