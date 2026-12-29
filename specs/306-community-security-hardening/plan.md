# Plan: spec 306, community security hardening

**Spec**: [spec.md](spec.md) · **Tasks**: [tasks.md](tasks.md) · **Research**: [research.md](research.md)

> **Written after the fact.** The work merged in 2.19.0 with `spec.md` and `tasks.md` only. This file was
> reconstructed on 2026-12-28 from those two files, the Git history (`a83b13b1..c92ed96f`) and the plans of the
> child specs. It records what was done, not a plan that was reviewed beforehand.

## Summary

Spec 306 is an umbrella for integration work. It brings eight reviewed pull requests from Bobby G Roberts'
fork into main and keeps him as the commit author. The design of each change belongs to its child spec.

| Child spec | Design |
|---|---|
| 307 installer supply chain | [plan](../307-installer-supply-chain/plan.md) · [research](../307-installer-supply-chain/research.md) |
| 308 AWS MCP runtime | [plan](../308-aws-mcp-runtime/plan.md) · [research](../308-aws-mcp-runtime/research.md) |
| 309 MCP environment isolation | [plan](../309-mcp-environment-isolation/plan.md) · [research](../309-mcp-environment-isolation/research.md) |
| 310 device command authorization | [plan](../310-device-command-authorization/plan.md) · [research](../310-device-command-authorization/research.md) |
| 311 HUD session security | [plan](../311-hud-session-security/plan.md) · [research](../311-hud-session-security/research.md) |
| 312 container privileges | [plan](../312-container-privileges/plan.md) · [research](../312-container-privileges/research.md) |
| 313 MCP runtime pins | [plan](../313-mcp-runtime-pins/plan.md) · [research](../313-mcp-runtime-pins/research.md) |

The Blender change (fork PR #1) has no child spec. Its record is commit `27c3ece2` and the table in `spec.md`.

## Approach

1. Cherry-pick the commits with `-x`, so the author and the original commit ID are kept.
2. Resolve conflicts with main. Regenerate generated files instead of merging them by hand.
3. Renumber the specs from 288–294 to 307–313, because main already used those numbers. Leave commit subjects and
   code comments as authored; the table in `spec.md` translates them.
4. Compare test results with unmodified main and fix only regressions caused by the integration.

The integration landed in two steps: `419744f7` (specs 306–312), then `c92ed96f` (fork PR #5 as spec 313, and the
2.19.0 release).

## Technical context

- No new design, dependency or datastore belongs to this umbrella spec. Those are in the child specs.
- Maintainer changes were limited to conflict resolution, renumbering, the regenerated catalog and one test fixture
  (`tests/unit/test_standalone_enable_credentials.py`).

## Verification

Results and what was not performed are in [spec.md](spec.md#verification-this-branch-rebased-on-main-a83b13b1).
The clean-host installer run is still open in `tasks.md`.
