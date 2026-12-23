# Verification

2026-12-23 · pyATS_MCP [PR #28](https://github.com/automateyournetwork/pyATS_MCP/pull/28) (rollback) and [PR #29](https://github.com/automateyournetwork/pyATS_MCP/pull/29) (`eem` bundle), both in pinned `main` commit `f08ce167c83c0dec8aa06c898590dc71de31f6af`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, over SSH with pyATS and Genie 26.9.

| Check | Result |
|---|---|
| `eem` through the MCP tool function and the NetClaw bridge | Completed. All six commands accepted |
| SC-001, with the skill's own commands through the NetClaw bridge | The applet was added, and the difference held only its lines. Bouncing an unused port fired it, and the history shows `success`. It was removed by name, and the bundle no longer listed it |
| SC-002, through the MCP tool functions | One change added an applet, removed a description and added `spanning-tree portfast`. Rollback undid all three, the configuration matched, and the rollback file was deleted from flash |
| Rollback before the fix | Failed on `Building configuration...`, and the added applet stayed |
| `reload` inside an applet action | Refused by the tool |

The first run through the bridge timed out after 30 seconds although the changes were made. The skills added since spec 292 now set `MCP_CALL_TIMEOUT=180`, and the run above used that setting.

The commands were run by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 308 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed, before the time limit was added to the skills |
| Managed runtime, session and testbed tests on the new pin | Passed |
| Skill contract test | 6 passed |

## Not tested

- Other event types, Tcl and Python policies, and AAA command authorization.
- Rollback on classic IOS, NX-OS, IOS XR and ASA, and rollback through the bridge, where each call starts a new process.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
