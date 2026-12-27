# Verification

2026-12-23 · upstream [pyATS_MCP PR #24](https://github.com/automateyournetwork/pyATS_MCP/pull/24) merged to `main` as `5b274b5408d223bec58ae49bb1ec64b51574ad9a`

## Live device

A reserved DevNet Catalyst 9300-48T running IOS XE 26.02.01, over SSH.

| Check | Result |
|---|---|
| New test on unplugged Gi1/0/37, Genie 26.9 | Finished in 11.4 s. All four pairs open at 0 m, verdict `open_at_port` |
| Approved test on connected Gi1/0/1, Genie 26.9 | Finished in 12.1 s. All four pairs normal at 9 to 10 m, tolerance 10 m, verdict `normal` |
| Recovery of Gi1/0/1, the spanning-tree root port for VLAN 1 | Line protocol down for about 8.5 s (17:52:29.7 to 17:52:38.2), then forwarding again |
| Test on connected Gi1/0/1 without approval | Refused. No test command sent |
| Management port Gi0/0 (Genie 26.11) | Reported as unsupported |
| `interface`, `layer2`, `hardware` and `capacity` bundles, Genie 26.9 | Every command parsed or returned no entries. None failed |
| Stored result through the NetClaw bridge | Returned as structured data |
| `access_security` bundle through the bridge with a six-command limit | Completed. Four commands charged |
| Cable tool through the bridge with a limit | Refused before connecting |

With collection limits enabled, the testbed device name must match the real hostname. This already applied to existing tools.

## Offline

| Check | Result |
|---|---|
| Upstream tests on macOS, Python 3.10, 3.11 and 3.12 | 302 passed on each |
| Upstream tests in the Linux arm64 Docker image, Python 3.10 | 302 passed |
| Real Genie parser test on release 25.2 | Fails, as expected |
| Managed runtime staged by `setup-pyats-runtime.py`, then runtime, session, testbed, bridge and recovery tests | 56 passed |
| `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits`, `token-budget` and `setup-installer` suites | Passed |
| Unit tests, 109 files run in separate processes | 1,136 passed |
| Spec, release, catalog, coverage and reconciliation checks | Passed |

One managed runtime test timed out on its first run, just after installation. It passed on every later run. On this Mac the first load of new compiled libraries was slow.

### Rerun on the merged commit

After the pin moved to `5b274b54` and the skill was added, on macOS with Python 3.12:

| Check | Result |
|---|---|
| `pyats-tasks`, `reachability`, `itential-gateway`, `skill-limits`, `token-budget`, `setup-installer` and `unit` suites | Passed |
| Newly staged managed runtime: runtime, session and testbed tests | 16, 3 and 15 passed. One runtime test timed out while other jobs were running, then passed alone |
| Cable skill contract test | 6 passed |
| Spec, release, catalog and coverage checks | Passed |
| `reconcile-mcp.py` | Failed locally, only because this Mac's Python lacks packages for unrelated servers. CI is the reference |
| `testbed/testbed.yaml` on pyATS 25.2 and 26.9 | The old file failed to load on both. The corrected file loads on both |
| Login to the live Catalyst 9300 with the corrected layout, pyATS 26.9 | Connected and parsed `show version` |

## Not tested

- A cable that is really faulty, so `fault` relies on sample output.
- The `pyats-cable-diagnostics` skill driven end to end by an agent. The tools it calls were tested live one by one.
- IOS switches other than IOS XE, multigigabit ports, stacks and Linux amd64.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
- Suites that were not affected by this change.
