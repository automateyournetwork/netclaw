# Verification

2026-12-23 · [pyATS_MCP PR #33](https://github.com/automateyournetwork/pyATS_MCP/pull/33) · Pinned `main` commit `3ca8c4ee74ff45cff29b7e81caffd7fb660f2bc0`, which also contains the packet capture tool of [PR #34](https://github.com/automateyournetwork/pyATS_MCP/pull/34)

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01. The skill's own commands ran through the NetClaw bridge, each in a new process, with the features `interface` and `vlan`.

| Check | Result |
|---|---|
| Compare 23 seconds after the snapshot, nothing changed (SC-001) | `unchanged`, although 16 traffic counter fields moved. They were named in the result |
| Add a description on the unused port Gi1/0/37 (SC-002) | `changed`, with that description as the only change |
| Remove the description again (SC-002) | `unchanged` |
| Save a second snapshot under the same name | Refused |

The commands were run by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12, at the pinned code | 364 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |

## Not tested

- A real port failure, routing change or upgrade. Lost ports, rising errors and unreadable features are covered by upstream tests only.
- Live comparison of the other features, such as BGP or OSPF. The switch does not run them.
- Other platforms.
