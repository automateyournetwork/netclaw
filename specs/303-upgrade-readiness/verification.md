# Verification

2026-12-23 · [pyATS_MCP PR #32](https://github.com/automateyournetwork/pyATS_MCP/pull/32), in pinned `main` commit `194a8be29a4586e61b54a90c769d861ee4e1bc3c` (the same pin as spec 301)

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, standalone. The skill's own command ran through the NetClaw bridge.

| Check | Result |
|---|---|
| Bundle (SC-001) | 8 of 8 commands accepted and parsed |
| Install state (SC-002) | One committed image, auto-abort timer inactive. No blocker |
| Boot | `flash:packages.conf`, manual boot off |
| Free space | 9.4 GB on flash. Not judged, because no target image was given |
| Outage (SC-002) | Expected. No standby, and the switch reports no ISSU support |
| Way back | Three rollback points, none named. The skill asks a person to confirm the old image |
| Verdict without a target release | Condition only. The skill does not call the switch ready |

The command was run and judged by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites | Passed |
| Managed runtime, session and testbed tests | Passed for spec 301 on the same pin. Not repeated |
| Skill contract test | 5 passed |

## Not tested

- An actual upgrade, an unfinished install, bundle mode, and stacks.
- Reading requirements from Cisco's release notes for a real target.
