# Verification

2026-12-23 · [pyATS_MCP PR #31](https://github.com/automateyournetwork/pyATS_MCP/pull/31), in pinned `main` commit `1650c38876f8d35e4332ecc982ee78043fcb54a3`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01. Every change was a description on the unused port Gi1/0/37.

| Check | How it ran | Result |
|---|---|---|
| Preview | Skill, through the NetClaw bridge | The diff showed one added value. Nothing was applied |
| Apply, read back, keep | Skill, through the bridge | `pending`, value read back, `kept`, still there |
| Remove the value again | Bridge | Diff showed one removal. The port was as before |
| Undo | Upstream tools, one process per call | `undone`. The value was gone |
| Keep, then wait past a 30-second limit | Upstream tools | The value stayed |
| Neither keep nor undo | Upstream tools | The switch restored the earlier value by itself |
| Second change while one is pending | Upstream tools | Refused: `the configuration database is locked by session ...` |
| Change that the switch rejects | Upstream tools | Error with the element name. Nothing was applied |

After the upstream tool tests, the running configuration matched the copy from before them, apart from an unrelated certificate change.

The commands were run by the developer's coding agent, not by a deployed NetClaw agent. The testbed was a temporary copy with a `netconf` connection.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 330 passed on each |
| Upstream black, isort, flake8 and Docker image build | Passed. GitHub CI is disabled on that repository, so these ran locally |
| `unit`, `setup-installer`, `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits` and `token-budget` suites on the new pin | Passed. `pyats-tasks` first needed `lxml` in its test environment |
| Managed runtime, session and testbed tests on the new pin | Passed, after the expected tool count was changed from 38 to 41 |
| HUD test for the Avatar speech setting | Made to wait for the page. It failed at random in CI, also before this spec. 3 of 3 runs passed |
| HUD test for retrying a file edit | Made to wait until the retry button is enabled. It failed once in CI; the page itself was correct |
| VS Code extension build tools: `parse5` 8.1.1 for a new high-severity advisory that failed CI | Check, build, 260 tests, audit and packaging passed. No extension was published |

## Not tested

- A change that really cuts off access. The timeout was tested with a harmless change.
- Other platforms and releases, and a device that checks SSH host keys.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
