# GAIT Session Log — R20A audit, enterprise gaps and live matrix (209)

> **Audit trail maintained per Constitution Principle IV (Immutable Audit Trail).**
>
> These sessions ran in a Claude Code shell where `gait_mcp` is not registered, so this document is the
> append-only audit trail kept in git. Entries are appended, never rewritten; a correction is a new
> entry that references the original. Detailed per-iteration records are in `checklists/ralph.md`, and
> per-task evidence is in `tasks.md` (*As built* notes) and `verification.md`.

---

## Session metadata

| Field | Value |
|-------|-------|
| Spec | `specs/209-r20a-audit-enterprise-gaps/` |
| Branch | `209-r20a-audit-enterprise-gaps` (from origin/main `fd4f42e7`) |
| Sessions | 2026-12-06 to 2026-12-09 |
| Agent | Claude Opus 5.5 (Claude Code), with worktree forks |
| Operator | John Capobianco (owner) |
| Status | R20A COMPLETE: T001–T077 checked; campaign torn down with verified zero |

---

## Entry 1 — 2026-12-06: audit and implementation

- Phase A audit committed (`d8a871d3`): critical A-01 and A-02, high A-03 to A-18.
- Phases 2–8 implemented: identity storage and retention, open-lab exclusion, legacy path, device binding, linked-account lifecycle, 90-day retention across stores, GAIT segments with verified export, audit forwarders, team knowledge at scale, member-side NetBox and ISE reads, sign-in throttles, device-code approval, R17 policy fixes, the growth harness, and the matrix tooling.
- Owner decisions: open-lab kept as exclusive, read-only opt-in; 90-day retention; a standing cloud authorization of $25 per cloud with a $20 projected stop.

## Entry 2 — 2026-12-07 to 12-08: live matrix windows

- W0 (local, $0), W1 (GCP and AWS), sitting A (Google, GitHub, Apple), W2 (Azure and multi-cloud) and sitting B (Entra). Every window was torn down with verified zero. Details are in tasks.md T058–T064 and ralph.md TG7-US3d to TG7-US3g.

## Entry 3 — 2026-12-09: closure

- Run `r20a-20261209-2f79` reached verified zero once the owner had re-authenticated to AWS. Leftover worktree-started local processes were stopped by hand; teardown is now run-scoped by run directory and pid files, and never touches the shared Keycloak (`ee6f3071`, `a9537693`). Ten stale R20A DNS records were deleted.
- T1/github-org ran live (`a9537693`). FR-010 admin page (`f89df61b`). LB-probe regression test (`5041bace`). ServiceNow change-record read moved to the member: no ServiceNow token on a Border (`4fe2daac`, T050a).
- T073: VS Code flows live in an extension host against T2 (`73778ecd`).
- T065: iPhone sitting against Azure T3b (`r20a-20261209-a2ec`). Native app: sign-in, views, reconnect and sign-out. Safari: Entra SSO. Journeys 3, 4 and 6b were recorded as UNQUALIFIED on a physical device by owner decision.
- T066 matrix 31/47/9/3; T072 suites; T074/T075 `verification.md` (`d29f6d24`); T076 campaign-wide verified zero, Entra purged, spend GCP $9.38, AWS $7.77, Azure $8.70 (`62668fa9`).
- T077, owner decisions:
  - Constitution IV amended (option 2): 1.2.1 → 1.3.0, with a retention clause (removal only below a verified export watermark; records never edited; exported archives never deleted by NetClaw).
  - Waivers accepted as documented 2.0 limitations: Google groups have no live cell (provider anti-automation; Workspace trial cancelled), and AWS cells have no load balancer (the account cannot create one).
  - The milestone post stays a draft (`milestone-draft.md`). The WordPress MCP is not used in this shell; the owner publishes it manually.
- Owner console actions still open outside the tooling: delete the GitHub team `netclaw-r20a-engineers` and the two R20A OAuth Apps, the Google OAuth client "NetClaw R20A", and revoke the R20A Apple key.
- Next: R20B (pillars, CI isolation suite, #310 comment, 2.0 preparation), then R21 (an owner-supplied security audit), then the 2.0 release, which needs the owner's explicit approval.
