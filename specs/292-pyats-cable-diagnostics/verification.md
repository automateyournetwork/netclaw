# Verification

2026-12-23 · upstream [pyATS_MCP PR #24](https://github.com/automateyournetwork/pyATS_MCP/pull/24) at `3ee670f152eef2bc0ead2020c002e402ffa43e0b` (not yet merged)

## Live device

A reserved DevNet Catalyst 9300-48T running IOS XE 26.02.01, over SSH.

| Check | Result |
|---|---|
| New test on unplugged Gi1/0/37, Genie 26.9 | Finished in 11.4 s. All four pairs open at 0 m, verdict `open_at_port` |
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

## Not tested

- A live test on a connected port, so `normal` and `fault` rely on sample output.
- IOS switches other than IOS XE, multigigabit ports, stacks and Linux amd64.
- A rebuilt Itential Gateway image. Only its offline contracts ran.
- Suites that were not affected by this change.
