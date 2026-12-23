# Verification

2026-12-23 · [pyATS_MCP PR #32](https://github.com/automateyournetwork/pyATS_MCP/pull/32), in pinned `main` commit `194a8be29a4586e61b54a90c769d861ee4e1bc3c`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, standalone, with a newly staged managed runtime. The skill's own command ran twice through the NetClaw bridge.

| Check | Result |
|---|---|
| Bundle (SC-001) | 7 of 7 commands accepted in both readings. 5 parsed, 2 returned text |
| Routes in hardware (SC-002) | 6 of 6, none in the retry queue |
| Stuck programming (SC-002) | No pending, stale or error objects in either reading |
| Fullest table (SC-002) | Control Plane TCAM at 56.64%. The next is Tunnel Termination at 3.91% |
| Drops between readings | None rose. `NO_EXCEPTION` rose by 100, which is not a drop. The skill now says so |
| CPU queues | No drops over 10 seconds, 1 minute or 5 minutes, and no policer drops |

The commands were run and judged by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 310 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |
| Skill contract test | 4 passed |

## Not tested

- A full table, stuck programming, or rising drops. The switch was healthy.
- Stacks, other Catalyst models and other releases.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
