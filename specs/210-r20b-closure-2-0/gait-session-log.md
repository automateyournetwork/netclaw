# GAIT Session Log: R20B, #310 closure and 2.0 release preparation (210)

> **Audit trail kept per Constitution Principle IV (Immutable Audit Trail).**
>
> `gait_mcp` is not registered in this Claude Code shell, so this git document is the append-only trail. Entries are appended and never rewritten. A correction is a new entry that refers to the original. Per-iteration records are in `checklists/ralph.md`; per-task evidence is in `tasks.md` (*As built* notes) and `verification.md`.

---

## Session metadata

| Field | Value |
|-------|-------|
| Spec | `specs/210-r20b-closure-2-0/` |
| Branch | `210-r20b-closure-2-0`, stacked on R20A (`209-r20a-audit-enterprise-gaps`, PR #396) |
| PR | #398 (draft, not merged) |
| Session | 2026-12-09 |
| Agent | Claude Opus 5.5 (Claude Code), with worktree forks I, H, R, C and V |
| Operator | the repository owner |
| Spend | $0. Local W0 runs only, each torn down with verified zero |

## Owner decisions recorded

1. **Nightly live runs dropped.** The owner said "forget it". The per-PR isolation gate is the only gate, and the R20A matrix receipts are the live evidence (spec Clarifications; FR-005 removed).
2. **The 2.0 release needs explicit owner approval at that moment.** R21 (the owner-supplied security audit) comes first.
3. **Earlier decisions carried forward:** 90-day retention defaults; the 1.12.0 upgrade floor; all clients to 2.0.0 (Mobile 2.0.0+8).

## Agent defaults raised for owner confirmation

- **Named member execution:** the agent default was a per-installation opt-in. **The owner decided on 2026-12-09: on by default** (T054).
- **1.x clients cannot sign in to a multi-user 2.0 Border, and they show no upgrade message.** This was found by T050, and the docs were corrected. **The owner decided on 2026-12-09: add a version check with an update option** (T055: Border `netclaw.minimumClient`; VS Code and Mobile **Update NetClaw**).

## Work summary

| Area | Result |
|---|---|
| Isolation gate (US1) | 12 considerations, 74 refs, real Keycloak, both runtimes; a skip counts as a failure. The 12 seeded leaks are all caught. CI run 48385028856 passed |
| Installer and upgrade (US2, Fork I) | Guided multi-user setup; `netclaw-upgrade.py` (snapshot, verify, resume, rollback), rehearsed from v1.12.0 and 1.27.1 |
| Clients (US3, Forks H and C) | HUD identity bar, Personal/Shared labels, role visibility; VS Code labels; Mobile device-key deletion; legacy local HUD removed |
| HUD administration (US4, Fork H) | Accounts and links, roles and grants, audit, retention, recovery status; live 17/17 journey |
| Runtimes (US5, Fork R) | Hermes control-only Border; Hermes member limit DECLARED; raw harness documented and run with Claude Code |
| Docs and traceability (US6) | README 2.0 section and 21-row #310 table (links tested); Admin guide, User guide, Upgrading to 2.0, Mobile platform limits |
| Release kit (US7, Fork V) | 2.0.0 bumps, changelogs, release notes; VSIX, HUD and iOS simulator re-verified; Android UNQUALIFIED; closing-comment and blog drafts |
| Carry-overs | Team-knowledge scope dedup; lab listen/advertise split; lab bundle provisioning |

## Defects found and fixed

1. **Team-knowledge reviewer inbox:** a spec 209 regression, found live by T026 and fixed with a regression test.
2. **VS Code test driver:** reported success when the editor detached. It now fails.
3. **Docs:** "R15–R17 later" cloud warnings; overclaims about cloud Borders; the false "upgrade message" claim about 1.x clients.
4. **A coordinator tooling error, corrected:** a note-insertion script damaged `tasks.md`, leaving duplicate open tasks and three lost notes. It was repaired in e551a39c, and the script was replaced with an index-safe version.

## Release gate

**STOPPED.** No tag, `vsce publish`, App Store or TestFlight upload, release push or announcement was made. The #310 closing comment and the blog post are drafts for the owner. The owner-supplied R21 materials in `specs/211-security-audit/` were left untouched and untracked.
