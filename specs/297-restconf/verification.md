# Verification

2026-12-23 · [pyATS_MCP PR #30](https://github.com/automateyournetwork/pyATS_MCP/pull/30), in pinned `main` commit `57c07efbeba414e16ec10605b4558f2f221f5b76`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with a newly staged managed runtime. The skill's own commands ran through the NetClaw bridge.

| Check | Result |
|---|---|
| Model list | 200, 663 models |
| Selected interface fields (SC-001) | 200. Name, admin and operational state, and input errors |
| `PATCH` of one description (SC-002) | 204. Read back as set |
| Undo with `DELETE` of that leaf (SC-002) | The interface matched its state before the change |
| `PATCH` before the upstream fix | Refused by the MCP layer. Nothing reached the switch |

The commands were run by the developer's coding agent, not by a deployed NetClaw agent. The tests used `verify: false` in a temporary testbed file, because the sandbox switch has a self-signed certificate.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 310 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |
| Skill contract test | 5 passed |

## Not tested

- A device certificate signed by a CA. The connector's `verify` option for a CA file was read in its source, not tried.
- `POST` and `PUT`, XML bodies on a live device, and other platforms or releases.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
