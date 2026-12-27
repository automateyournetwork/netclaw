# Verification

2026-12-23 · [pyATS_MCP PR #25](https://github.com/automateyournetwork/pyATS_MCP/pull/25), merged to `main` as `9263a0b5f3d5f1de23e028ef53fa923aedaea640`

## Live device

A reserved DevNet Catalyst 9300-48T, standalone, IOS XE 26.02.01, over SSH with pyATS and Genie 26.9.

| Check | Result |
|---|---|
| `platform_health` through the MCP tool function | Completed. Six of six commands parsed |
| The skill's command through the NetClaw bridge and a newly staged managed runtime | Completed. Six of six parsed |
| Supply 1 | `ok`, system power `good` |
| Supply 2 | `show environment all`: `no input power`, `bad`. `show environment fan`: `NOT PRESENT`. `show environment power all`: row missing from the parsed result |
| Result of the skill's power rules (SC-002) | No input power or absent, no power redundancy. The problem is not hidden |
| Fans and temperatures | Three fans `OK`. Inlet 29, outlet 36 and hotspot 60 Celsius, all `GREEN` |
| Reset history | 263 lifetime resets, last reason `PowerOn` |

The rules were applied by the developer's coding agent reading the skill, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 302 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |
| Skill contract test | 4 passed |

## Related Genie fix

[genieparser #1018](https://github.com/CiscoTestAutomation/genieparser/pull/1018) keeps the unpowered supply in the parsed result. The skill does not depend on it.

## Not tested

- A supply or fan that has really failed, stacks and other Catalyst models.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
