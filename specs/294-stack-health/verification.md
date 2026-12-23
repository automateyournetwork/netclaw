# Verification

2026-12-23 · [pyATS_MCP PR #26](https://github.com/automateyournetwork/pyATS_MCP/pull/26), merged to `main` as `12ad04e201402098ce9c7895c78cb44ec89ae379`

## Live device

A reserved DevNet Catalyst 9300-48T, standalone, IOS XE 26.02.01, over SSH with pyATS and Genie 26.9.

| Check | Result |
|---|---|
| `stack` through the MCP tool function | Completed. All seven commands accepted, five parsed |
| The skill's command through the NetClaw bridge and a newly staged managed runtime | Completed, with the same result |
| Members | One: switch 1, `active`, `ready` |
| Stack ports | Both `down` in `show switch detail`. The port summary was `no_data`, but its text shows both `DOWN` |
| Redundancy | `Simplex`, `Non-redundant`, peer `DISABLED` |
| StackPower | 350 W total, 243 W allocated, 107 W unused, one supply, `Stndaln`. Cannot survive losing the supply |
| StackWise Virtual | Not configured |
| Result of the skill's rules (SC-002) | Standalone, no stack redundancy, if one member is expected |

The rules were applied by the developer's coding agent reading the skill, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 303 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |
| Skill contract test | 5 passed |

An upstream test uses made-up output to prove that down ports stay visible when the summary parses as empty.

Genie's own sample output was also parsed with 26.9 and compared with the skill's rules by hand. This is not an automated test:

| Sample | Parsed evidence |
|---|---|
| Three-member stack | `active`, `standby` and `member`, all `ready`, every port `ok` |
| Older stack | `master` role, and a neighbor (switch 5) that is not in the member list. Both led to a change in the skill |
| Ring speed | `Half` and `Full` |
| Redundancy | `STANDBY HOT` with `sso`, and a peer still synchronizing |
| StackWise Virtual | Domain and links for two switches |

## Related Genie fix

[genieparser #1019](https://github.com/CiscoTestAutomation/genieparser/pull/1019) parses stack ports that are down. The skill does not depend on it.

## Not tested

- A multi-member stack, a lost member, a broken ring or a StackWise Virtual pair. No hardware was available. SC-003 is partly met: the port-down case has an automated test, and the multi-member case was checked by hand against samples.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
