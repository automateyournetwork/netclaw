# Research: R20B (spec 210)

These are the survey facts behind the plan. They come from repository surveys on 2026-12-09, and file references are on branch `210-r20b-closure-2-0`.

## R1. Isolation gate: one manifest, one runner, one always-on workflow

- **Fact:** isolation tests already exist for all 12 considerations, but they are scattered across `tests/n2n`, `tests/`, `ui/netclaw-visual/src/**`, `extensions/netclaw-vscode/test` and `scripts/lib`. No consideration-to-test mapping exists.
- **Fact:** CI runs them only through path-filtered workflows:
  - `hud-ci.yml` runs only `src/**/*.test.js`.
  - `mcp-reconciliation.yml` runs the n2n suite.
- **Fact:** these tests never run in CI: `scripts/lib/sso-client.test.mjs`, `sso-device.test.mjs`, `tests/test_workspace_runtime_209.py` and `tests/test_r20a_*.py`.
- **Fact:** `@pytest.mark.keycloak` cases skip unless `NETCLAW_KEYCLOAK_URL` is set (`tests/n2n/conftest.py:38-42`), and no workflow starts Keycloak.
- **Decision:**
  - The manifest `tests/isolation/considerations.json` lists each consideration with its test ids. Each id records its runner (pytest, node, vscode), its path and an optional name filter, plus the optional R20A receipt links.
  - `scripts/isolation-suite.py` runs every listed test and fails if any consideration has zero passing tests or any listed test fails or is skipped. A skip counts as a failure, except for tests marked `requires: keycloak` when `--no-keycloak` is given locally; CI never passes that flag. It writes `isolation-report.json` and `.md`.
  - `.github/workflows/isolation-ci.yml` runs on every `pull_request` and `push` to main with no path filter. It starts a Keycloak 26 service container in dev mode, imports the R20A realm fixture and exports `NETCLAW_KEYCLOAK_URL`.
- **Seeded-leak proof (SC-001):** `scripts/isolation-suite.py --mutate <consideration>` applies one canonical leak patch per category from `tests/isolation/mutations/`. Example: the memory query drops the subject filter. The gate must then go red. This runs in a local rehearsal, and its results are recorded in verification.
- **Alternatives considered:**
  - Separate jobs added to each existing workflow: rejected, because the path filters make it skippable.
  - Mutation testing in CI on every PR: rejected for runtime cost. It is a recorded rehearsal instead.

## R2. Installer: extend `setup.sh` with an enterprise section; add an upgrade tool

- **Fact:** `scripts/lib/tui.sh` is a dependency-free TUI. `install.sh` uses it, but `setup.sh` only uses it for the logo, and `setup.sh` covers integrations and credentials only.
- **Fact:** every enterprise building block already exists as a CLI:
  - first admin: `protected-owner.py bootstrap-local`;
  - retention: `retention-config.py`;
  - DefenseClaw: `defenseclaw-enable.sh`;
  - SSO provider config: a JSON file with `clientSecretFile`/`privateKeyFile` paths (`sso-providers.js:306-334`);
  - role: spec-153 plan schema (`border`/`member`).
- **Fact:** nothing records an installed NetClaw version. `netclaw-components.conf` holds component ids only.
- **Fact:** `prepare-release.py:12,18` and `release-metadata.yml` only accept 1.x versions.
- **Decision:**
  - The new `scripts/lib/setup-enterprise.sh` is reached from `setup.sh` through a TUI menu entry, "NetClaw 2.0: multi-user and SSO". Its steps are:
    1. choose the role (Border/member);
    2. turn on multi-user (writes the protected HUD config `access.mode: named-local`);
    3. for each chosen provider, show its registration steps and the exact callback `https://<origin>/auth/sso/callback/<id>`, take the secret with `read -rs`, write it 0600 to `<home>/netclaw-hud/sso/<id>.secret`, and put only the path in config;
    4. bootstrap the first admin;
    5. set retention;
    6. offer DefenseClaw.
  - Every step is idempotent and can be re-run.
  - The new `scripts/netclaw-upgrade.py` provides `status`, `plan` (dry-run), `upgrade`, `rollback` and `resume`. It writes the install record `<runtime home>/netclaw-install.json`, first creating one for a detected 1.x install. Version detection uses the source tree's `VERSION`/tag and the component list, and it refuses anything older than 1.12.0. Before the upgrade it takes a copy-only snapshot of the state stores:
    - `federation.db`
    - `netclaw-federation/`
    - `netclaw-hud/`
    - the memory and RAG stores
    - the GAIT repo
    - `openclaw.json`
    - `.env`
    - the components file

    The snapshot goes to `~/.local/share/netclaw/upgrade/<stamp>/`, mode 0700, with a manifest of sha256 values. Rollback restores the snapshot and checks out the recorded prior source ref. Interruption is handled by a journal with per-step checkpoints, so `resume` continues where it stopped and `rollback` works from any step.
- **Rehearsal:** build a real 1.x home from `git worktree` checkouts of `v1.12.0` and of 1.27.1 (main before R20A) in scratch `HOME`s. Seed conversations, memory, knowledge and audit through those trees' own code paths, upgrade to the branch, verify record counts and readability, roll back, and verify 1.x starts. This runs locally at zero cost.
- **Alternatives considered:**
  - A new TUI framework (whiptail/gum): rejected because of the extra dependency; `tui.sh` exists.
  - In-place upgrade with no snapshot: rejected by Constitution I.

## R3. HUD: presentation over existing authority

- **Fact:** these already exist:
  - account management (admin), resource access/roles/delegated review (capability-gated), a raw-JSON audit dump, team-knowledge row gating;
  - routes `/api/hud/owner/accounts` and `/api/hud/operator/access` (actions `audit`, `policy_*`, `review`, `decide`), plus the workspace routes.
- **Fact:** these are missing:
  - role display (the bar shows name and subject only);
  - personal/shared labels in Chat, Canvas and terminal;
  - a list of linked accounts (`account_summary` returns no links);
  - controls for password fallback;
  - a retention UI or route;
  - a recovery UI;
  - a workspace-audit view.
- **Decision:**
  - The identity bar component shows name, role and provider on every protected view.
  - A `Personal`/`Shared` badge comes from server-provided `scope` fields, which already exist on workspace items and knowledge rows.
  - Role-aware actions reuse the `capabilities` action result, and each client hides controls the server would refuse.
  - The new admin operations are added to the existing `/api/hud/owner/accounts` and `/api/hud/operator/access` dispatch. No new route prefix, so the route-inventory tests cover them automatically.
  - `account_summary` gains a `links` array: provider id, issuer host, display name, linked-at, fallback state. Raw subject ids are never shown.
  - Two new actions, `retention_read` and `retention_write`, are admin-only and audited. They use `retention-config.js` with the same validation as the CLI.
  - Recovery is **read-only status plus instructions** in the HUD: the custodian count, whether a recovery window is open, and the last restore. Opening recovery and restoring an admin stay CLI-only on the host, by design. Break-glass must not be reachable from a browser that may be the compromised factor.
  - The audit viewer is a paged table with filters (actor, action, outcome, time) over the existing `audit` action, plus the workspace audit.
- **Legacy local switch (FR-015):**
  - Delete the `legacy:` branch in `server.js:135-138,194` and `local-auth.js:93,112`.
  - When the env var is set, refuse to start with `legacy_local_removed: use "netclaw hud open"`.
  - Update the tests and `docs/LOCAL-ACCESS-KEYS.md`.

## R4. VS Code and Mobile

- **Fact:** VS Code already has:
  - local and SSO-device sign-in;
  - `sessionLabel` with name, role and provider;
  - accounts, approvals, memory and knowledge views.

  It does not have personal/shared labels in Chat or Canvas. `test/editor-r20a-t2.cjs` covers 7 flows, but not approvals, memory or knowledge.
- **Decision (G12, affected):**
  - Add the scope labels.
  - Extend the extension-host run with `approval_decide`, `memory_save_correct_erase` and `knowledge_publish_review`, against a local W0 three-node group at $0.
  - Run it in CI where possible as a headless extension-host job using a fixture Border, and live locally.
- **Fact (CLI-04):** Mobile's "Remove this device" never deletes the device identity key. The native plugins have no delete method.
- **Decision (G13, affected):**
  - Add `deleteKeyPair` to `EdgeIdentityPlugin.swift` (`SecItemDelete` on the tag) and to `MainActivity.kt` (`KeyStore.deleteEntry`), and call it from `_handleRemoveDevice`.
  - Covered by Flutter tests with platform-channel fakes, and qualified on the simulator. Physical-device qualification is UNQUALIFIED by default (R20A T065 owner stance).
  - Other Mobile flows are unchanged by R20B, which is a no-change disposition with a reason.

## R5. Runtimes: Hermes as a control-only protected Border

- **Fact:** a protected Border is control-only (`protected_role.py`: `control_only is (not member)`). It never runs the agent harness, and members execute.
- **Fact:** these two checks block Hermes:
  - `protected-server.js:45` requires `kind === 'openclaw'`;
  - `protected_role.py:287-289` raises `cloud_harness_unqualified` unless the runtime is `openclaw`. The one exception is the diagnostic-only HA Hermes member (`named_hermes_guard`, subnet_calculator only).
- **Decision:**
  - Allow `runtime_kind: hermes` for a control-only protected Border, standalone and HA, in both checks.
  - Keep the member-side restriction unless the bounded loop proves full named execution parity on Hermes members.
  - Parametrize the isolation manifest's Border-side cases by runtime kind (`openclaw`, `hermes`).
  - The private workspace runtime is a separate worker and stays as is, with no dependency on the Border's runtime kind. TG5 iteration 1 verifies this.
- **Fallback:** if parity is not shown within 5 Ralph iterations, the documented 2.0 limit is that Hermes is supported as a multi-user **Border**, while Hermes **members** run named execution in the diagnostic profile only. This is recorded in verification and the Admin guide.
- **Raw harness:** new `docs/RAW-HARNESS.md`. Claude Code or Codex loads NetClaw skills and MCP servers directly, through a `.mcp.json` example and the skills path, with no gateway. It is single-user, with no multi-user, RBAC or audit-attribution claims. Verification runs one skill and one stdio MCP (the subnet calculator, or the fixture MCP) through `claude -p` locally, and an import/stdio smoke test runs in CI.

## R6. Docs

- **Fact:**
  - README.md is 3,317 lines, has duplicated sections and stale "R15-R17 later" lines (:410, :413, :427), and has no traceability table.
  - Admin and User guides do not exist.
  - SSO setup is documented only in `specs/205-enterprise-sso/quickstart.md`, and recovery only in `specs/202-border-local-login/quickstart.md`.
- **Decision:**
  - Restructure the README. A new top section covers what NetClaw 2.0 is, the deployment shapes and the enterprise features, links the guides and carries the #310 traceability table. The integration catalog moves below.
  - Remove the duplicates and stale lines.
  - New `docs/ADMIN-GUIDE.md` covers providers (per provider: registration, callback, secret), roles and grants, approvals, audit, retention, break-glass, HA, upgrade and rollback, recovery and limits. It links the existing deep docs instead of duplicating them.
  - New `docs/USER-GUIDE.md` covers each client: HUD, VS Code and Mobile.
  - New `docs/MOBILE-PLATFORM-LIMITS.md`.
  - New `docs/UPGRADE-2.0.md` holds the migration notes.

## R7. Release kit

- **Fact:** the current versions are:
  - root `VERSION` 1.27.1 with `CHANGELOG.md`;
  - extension 1.6.2, whose changelog is missing a 1.6.2 heading;
  - HUD 1.0.0, with no changelog;
  - Mobile 1.0.4+7.
- **Decision:**
  - Bump every component to 2.0.0, and Mobile to `2.0.0+8`.
  - `prepare-release.py` and `release-metadata.yml` accept `2.x.y`, with tests.
  - Add a CHANGELOG entry for each component and `docs/releases/2.0.0.md`.
  - Build the artifacts locally: the `.vsix`, the HUD `dist`, and the Flutter iOS simulator build plus Android debug build. Run `release/reverify-checklist.md` against those builds.
  - **Nothing is tagged, uploaded or announced. Stop and ask the owner. R21 comes first.**
