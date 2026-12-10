# Quickstart: verifying R20B (spec 210)

1. **Isolation gate:** `python3 scripts/isolation-suite.py --report /tmp/iso` with Keycloak running (`labs/cloud/r20a/keycloak/kc.sh up`). Expect exit 0 and 12/12 considerations passing. Then `--mutate cross-user-retrieval` (and each other id); expect `caught`. In CI, open a PR and check that `isolation-ci` is green.
2. **Fresh install:** in a scratch `HOME`, run `scripts/setup.sh`, then choose "NetClaw 2.0: multi-user and SSO". Choose Border, multi-user and Keycloak (local), create the admin, and keep the 90-day retention. Open the printed URL and sign in as the admin, then through Keycloak SSO.
3. **Upgrade rehearsal:**
   - Run `git worktree add /tmp/nc-1.12 v1.12.0` and seed a scratch home through 1.12's own code paths.
   - Run `scripts/netclaw-upgrade.py plan`, then `upgrade`; the verify step must pass.
   - Run `rollback` and start 1.12; its data must be intact.
   - Repeat from 1.27.1.
4. **HUD:** sign in as Viewer, then as Engineer. Check the identity bar, the badges and the absent controls. As an admin, check linked accounts, a role grant and revoke in Audit, a retention change, and the recovery status.
5. **VS Code:** run `node scripts/editor-r20a.mjs` against a local W0 three-node group; all flows pass, including approvals, memory and knowledge.
6. **Runtimes:** run the isolation suite's Border cases with `--runtime hermes`. For the raw harness, follow `docs/RAW-HARNESS.md` with `claude -p`, running one skill and one MCP tool.
7. **Docs:** follow `docs/ADMIN-GUIDE.md` alone to add a provider and grant a role, and `docs/USER-GUIDE.md` alone to sign in and save a memory.
8. **Release kit:** run `python3 scripts/prepare-release.py --check`, build the artifacts and run `release/reverify-checklist.md`. **Stop. Ask the owner.**
