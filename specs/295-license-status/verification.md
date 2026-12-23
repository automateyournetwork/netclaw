# Verification

2026-12-23 · [pyATS_MCP PR #27](https://github.com/automateyournetwork/pyATS_MCP/pull/27), merged to `main` as `8f2282f9159d3b7e82c69b4b1111281404621f2c`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, over SSH with pyATS and Genie 26.9.

| Check | Result |
|---|---|
| `licensing` through the MCP tool function | Completed. All six commands accepted |
| The skill's command through the NetClaw bridge and a newly staged managed runtime | Completed. Four parsed, `show license authorization` returned text, `show ntp status` returned `%NTP is not enabled.` |
| Clock | No NTP. About 3 hours fast, which does not affect a deadline months away |
| Licenses | `network-advantage` (perpetual) and `dna-advantage` (subscription), both `IN USE` and `NOT ENFORCED` |
| Reporting | Acknowledgement was due 28 April 2026, 239 days earlier. None has ever been received |
| Transport | CSLU, with no address set |
| Result of the skill's rules (SC-002) | Reporting overdue. The switch keeps working because nothing is enforced |

The rules were applied by the developer's coding agent reading the skill, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 303 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed |
| Managed runtime, session and testbed tests on the new pin | Passed |
| Skill contract test | 5 passed |

## Not tested

- A switch with current reporting, an enforced or export-controlled license, or an installed authorization code.
- Older Smart Licensing releases, stacks and other Catalyst models.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
