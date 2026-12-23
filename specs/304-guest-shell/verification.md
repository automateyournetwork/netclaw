# Verification

2026-12-23 · [pyATS_MCP PR #35](https://github.com/automateyournetwork/pyATS_MCP/pull/35), in pinned `main` commit `35c2fbbe58835133cc71aa203d1ffc25b71e544e`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, Guest Shell with Python 3.6.8. Guest Shell was enabled by hand for the test.

| Check | How it ran | Result |
|---|---|---|
| App states and free resources (SC-001) | Skill, through the NetClaw bridge | All three apps named, 9% CPU and 256 MB free |
| The skill's example script (SC-002) | Skill, through the bridge | Three clock readings, exit status 0 |
| Script longer than its limit (SC-002) | Bridge | `stopped`, exit status 124 |
| Files left by earlier calls (SC-002) | Bridge | Only the running script's own directory existed |
| Script that calls `reload` | Bridge | Refused before connecting |
| Quotes, `ü`, separate errors and exit status 3 | MCP layer | Returned correctly, after the encoding fix |
| Script that ignores the stop signal | MCP layer | Killed, `stopped`, exit status 137 |
| 40 KB of output | MCP layer | Cut to 16 KB, and reported as cut |
| Switch afterwards (SC-003) | Comparison | Guest Shell off again. The configuration matched the copy from before, apart from one HTTPS certificate line from an earlier spec that was removed on purpose |

Another app on the switch was being upgraded by its owner at the same time, so its state changed independently. The commands were run by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 381 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |

## Not tested

- Guest Shell switched off, and lost contact during a script. Both are covered by upstream tests only.
- A script that changes the configuration, other releases and other platforms.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
