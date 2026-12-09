# Implementation Plan: R20B — Issue #310 closure and NetClaw 2.0 release preparation

**Branch**: `210-r20b-closure-2-0` | **Date**: 2026-12-09 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/210-r20b-closure-2-0/spec.md`

## Summary

R20B closes issue #310 from the user's side and prepares NetClaw 2.0. The work has eight parts:
1. A per-PR cross-user isolation gate. A consideration manifest maps every #310 security consideration to named tests across the Python, HUD, VS Code and SSO-client suites. One runner executes them all, and a new always-on CI workflow runs them with a Keycloak service container, so the Keycloak cases run instead of being skipped.
2. The guided enterprise section of `scripts/setup.sh`, built on the existing pure-bash TUI, plus an upgrade/rollback tool with an install record.
3. HUD UX and admin screens: identity and role everywhere, personal/shared labels, linked accounts, audit viewer, retention, and recovery status.
4. VS Code personal/shared labels, plus a wider extension-host run.
5. Runtime parity. Hermes becomes a control-only protected Border, and the isolation cases run per runtime. The raw harness is documented and verified.
6. The README rewrite, plus Admin and User guides.
7. Traceability, the #310 comment and a blog draft.
8. A coordinated 2.0 release kit up to the release gate.

The R20A carry-overs close along the way. Survey facts behind this plan are in [research.md](research.md).

## Technical Context

**Language/Version**: Python 3.10+ (federation, tooling; tests on the 3.12 contract venv), Node 24 (HUD, SSO client), TypeScript (VS Code extension), Bash (setup TUI), Dart/Flutter and Swift/Kotlin (one Mobile carry-over)
**Primary Dependencies**: Existing only. These are FastMCP/federation stack, Express/React HUD, the VS Code API and `scripts/lib/tui.sh`. CI adds the Keycloak 26 container image as a **CI service only** (test tooling, as in R20A). No new runtime packages.
**Storage**: Existing stores. New: a per-install `netclaw-install.json` record (version, profile, upgrade checkpoint) and private pre-upgrade snapshots under `~/.local/share/netclaw/upgrade/<stamp>/`. No new database.
**Testing**: pytest (`tests/n2n`, `tests/`), `node --test` (HUD, SSO client, extension), the VS Code extension host (`@vscode/test-electron`), `flutter test`, and the new isolation runner `scripts/isolation-suite.py`.
**Target Platform**: macOS and Linux/WSL2 hosts (installer); GitHub Actions ubuntu-latest (isolation gate); iOS/Android (one Mobile change).
**Project Type**: Multi-component product: federation daemon, HUD web app, VS Code extension, mobile app, installer.
**Performance Goals**: The PR isolation gate finishes in under 20 minutes on GitHub-hosted runners. A fresh guided install reaches a signed-in admin in under 30 minutes (SC-004).
**Constraints**: No cloud spend (owner decision). Never echo or log secrets (G4). No tag, publish or announcement before owner approval (release gate). Backwards compatibility for single-user installs and the raw harness (G8, Constitution XV).
**Scale/Scope**: 12 #310 security considerations; 5 providers plus generic OIDC; 4 clients; 2 runtimes; upgrade sources 1.12.0 through 1.27.1.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Assessment |
|---|---|
| I Safety-first / II Read-before-write | The upgrade tool snapshots before any write and is dry-run by default. Rollback is rehearsed. PASS |
| III ITSM-gated changes | No network-device changes. N/A |
| IV Immutable audit (1.3.0) | Admin screens and recovery status are audited. The upgrade keeps GAIT segments and archives untouched; the snapshot is copy-only. PASS |
| V MCP-native / VI Multi-vendor | Unchanged. The raw-harness doc uses the existing MCP servers. PASS |
| VII Skill modularity | No skill changes beyond docs. PASS |
| VIII Verify after change | Every pillar has a verification journey in quickstart.md. PASS |
| IX Security by default / XIII Credential safety | Secrets are entered with no echo and written 0600 as files; the config refers only to file paths. The isolation gate becomes mandatory on every PR. PASS |
| X Observability | The isolation report and the upgrade journal are recorded artifacts. PASS |
| XI Artifact coherence | Coherence checklist at verification (README, guides, CLAUDE.md, installer, HUD, tests). PASS (gated at T-final) |
| XII Docs-as-code | README rewrite and the Admin/User guides are in-repo. PASS |
| XIV Human-in-the-loop external comms | The #310 comment and the blog post are drafts only; the owner posts them. PASS |
| XV Backwards compatibility | Legacy local switch removal (FR-015) is a deliberate 2.0 break, with a migration note and a refusal message that names the replacement. The upgrade preserves data. JUSTIFIED (see Complexity Tracking) |
| XVI Spec-driven | This cycle. PASS |
| XVII Milestone docs | Blog draft at the end; owner publishes. PASS |

Result: **PASS** with one justified item (XV).

## Project Structure

### Documentation (this feature)

```text
specs/210-r20b-closure-2-0/
├── plan.md, research.md, data-model.md, quickstart.md
├── contracts/
│   ├── isolation-manifest.md    # consideration → tests mapping schema + report
│   ├── install-record.md        # netclaw-install.json, upgrade/rollback CLI
│   ├── setup-enterprise.md      # guided setup flow and refusals
│   ├── hud-admin.md             # new HUD routes/screens and authorization
│   └── release-kit.md           # versions, changelog, re-verification checklist
├── checklists/ (requirements.md, ralph.md)
├── tasks.md, verification.md
└── release/ (closing-comment-draft.md, blog-draft.md, release-notes-2.0.md, reverify-checklist.md)
```

### Source Code (repository root)

```text
tests/isolation/considerations.json          # NEW manifest (12 considerations → test ids)
scripts/isolation-suite.py                   # NEW runner + report (JSON + Markdown)
.github/workflows/isolation-ci.yml           # NEW: every PR, Keycloak service container
scripts/setup.sh, scripts/lib/setup-enterprise.sh   # NEW guided enterprise section (tui.sh)
scripts/netclaw-upgrade.py                   # NEW: detect/plan/upgrade/rollback, install record
scripts/protected-owner.py, scripts/retention-config.py   # reused by the TUI
mcp-servers/protocol-mcp/bgp/federation/local_accounts.py, team_knowledge.py  # link list; scope dedup
scripts/lib/protected_role.py, ui/netclaw-visual/src/hud-server/protected-server.js  # Hermes control-only Border
ui/netclaw-visual/src/dashboard/*            # identity bar, labels, Linked accounts, Audit, Retention, Recovery
ui/netclaw-visual/src/hud-server/protected-operations.js, retention-config.js  # admin routes
ui/netclaw-visual/server.js, src/security/local-auth.js   # remove NETCLAW_HUD_LEGACY_LOCAL
extensions/netclaw-vscode/src/views/*, test/editor-r20a-t2.cjs  # labels; wider host run
mobile/netclaw-mobile/lib/main.dart, ios/Runner/EdgeIdentityPlugin.swift, android/.../MainActivity.kt  # key delete
labs/cloud/r20a/site.py, bundle.py           # listen/advertise split; runtime + knowledge provisioning
README.md, docs/ADMIN-GUIDE.md, docs/USER-GUIDE.md, docs/RAW-HARNESS.md, docs/MOBILE-PLATFORM-LIMITS.md, docs/UPGRADE-2.0.md
VERSION, CHANGELOG.md, scripts/prepare-release.py, .github/workflows/release-metadata.yml  # 2.x support
```

**Structure Decision**: Extend the existing components in place. The only new top-level artifacts are the isolation manifest and runner, the upgrade tool, the enterprise setup module and the guides.

## Phases (task groups for /speckit.tasks)

- **TG1 Isolation gate (P1, US1)**: manifest, runner, CI workflow with Keycloak, SSO-client tests in CI, seeded-leak proof, R20A receipt links.
- **TG2 Installer and upgrade (P1, US2)**: enterprise TUI section, install record, upgrade/rollback, rehearsals from v1.12.0 and 1.27.1.
- **TG3 HUD UX and admin (P1/P2, US3/US4)**: identity bar, labels, role-aware actions, admin screens and routes, legacy-switch removal.
- **TG4 VS Code and Mobile (P1, US3)**: labels, extension-host run extended to approvals/memory/knowledge, G12/G13 decisions, Mobile key delete.
- **TG5 Runtimes (P2, US5)**: Hermes control-only Border, per-runtime isolation cases, raw-harness doc and verification.
- **TG6 Docs and traceability (P2, US6)**: README, Admin guide, User guide, Mobile limits, traceability table.
- **TG7 Carry-overs (hygiene)**: scope dedup, site.py listen/advertise split, bundle provisioning.
- **TG8 Closure and release kit (P3, US7)**: closing comment, blog draft, 2.0 bumps, changelog/notes/migration, prepare-release 2.x, built-artifact re-verification. **STOP at the release gate.**

Each TG runs bounded Ralph loops (at most 5 iterations), logged to `checklists/ralph.md`.

## Complexity Tracking

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| XV: removing `NETCLAW_HUD_LEGACY_LOCAL` breaks unauthenticated local HUD use | R20A FR-004 kept it only for transition; an unauthenticated local mode undermines the 2.0 isolation claim | Keeping it would leave an off-switch for every isolation guarantee. The local HUD key (`netclaw hud open`) already replaces it, and refusal names it |
| New CI workflow runs on every PR with no path filter | The isolation gate must not be skippable by touching only unrelated paths | Path-filtered workflows let a change outside the filter break isolation unnoticed |
