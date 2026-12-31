# Verification

## Offline

| Command | Result |
|---|---|
| `python -m pytest tests/eos_edge` (2026-12-31, with T17; its 4 path tests fail without the fix) | PASS, 65 |
| `python -m pytest tests/catalyst_edge` (2026-12-30, after the T14 fix; #600 had left one failure) | 1,686 passed, 8 skipped |
| `python -m pytest tests/nexus_edge` (unmodified, A7) | PASS, 64 |
| `python3 scripts/dev/verify-spec-artifacts.py` | PASS |
| Image scan, HIGH and CRITICAL | 0 CRITICAL. 53 HIGH in Debian base packages, none in the Python packages |

The suites ran in an existing Python 3.12 environment, not through `run-contract-tests.py --prepare`.

## Live, on two vEOS-lab 4.33.1.1F switches

One OSPF, BFD, iBGP EVPN and VXLAN link between them. The application ran on one switch, in its own Podman.

| Check | Result |
|---|---|
| Collector | 31 reads, no errors, under 2 seconds |
| Sign-in: approver, viewer, wrong password, service account, wrong certificate | PASS |
| Seven change types, refusals, injection, drift and a failed session (29 checks) | PASS, except IS-IS metric: not exercised live |
| A change that drops a neighbor is rolled back and verified | PASS |
| Password in ledger or audit log | none in 74 records |
| OSPF, EVPN and VXLAN faults | seen in 57, 28 and 28 seconds; cleared within 32 |
| `shutdown` and `no shutdown` of the daemon | PASS |
| `reload now` | PASS, the application returned by itself in under 4 minutes |
| Agent, with a stand-in for the model: tools offered | 8: seven reads and `session_status` (A9) |
| Agent, same: shell, file read and write, web, schedule, change proposal, sub-agent | all 7 refused (A9) |
| AI key search on the switch, with a made-up key | only in RAM and in the agent's container (A8) |
| Agent with a real model (`claude-sonnet-5-5`), 10 questions compared with the switch | 9 right; one wrongly said the AI key is kept off the switch. Its instructions now say where the key is |
| Tool calls behind those answers | the model made its own reads for all 9 questions about the switch or itself; none for the request to show secrets |
| Anthropic with the made-up key | refused with HTTP 401, as expected |
| Dashboard and local chat in Chrome | PASS |

The change, fault and reload checks ran on builds just before the chat bundle was rebuilt from source. On the final build, the
sign-in, permission and one create and delete change were repeated. The browser and fault checks were not.

## Not tested

Physical switches, other EOS releases, MLAG, IS-IS in use, scale, production mode, SNMPv3, and federation.
A brief "CPU over 90%" finding appeared a few minutes after the reload and cleared by itself.

Agent image scan: 2 CRITICAL and 52 HIGH in OpenClaw 2026.7.1-2's own packages (the version NetClaw pins), plus the 53 HIGH in Debian. The
CRITICAL ones are `cross-spawn` (Windows only) and `proxy-addr` (needs a trusted-proxy setting this gateway does not use).

## Repository checks

| Check | Result |
|---|---|
| `reconcile-mcp.py`, six surfaces | PASS |
| `verify-catalog-coverage.py` | PASS |
| `run-contract-tests.py --suite eos_edge --prepare` | PASS |
| `npm run build` in `ui/netclaw-visual` | PASS |
| `npm test` in `ui/netclaw-visual` | 846 passed, 1 skipped. An earlier run in parallel with the build had one failure in `hermes-ui.test.js`, which did not repeat |

## Surfaces

Updated: README, SOUL, TOOLS, the `edge-overview` skill and its catalog entry, and the guide. Not applicable:
`config/openclaw.json`, `catalog.sh` and `install-steps.sh` (it is installed on a switch, not on the NetClaw host, like the other Edge
profiles) and a new HUD node (it has its own dashboard). Still open: `.env.example`
(the settings are in the guide); the edge server README, which #595 adds; the GAIT session log.

Agent memory: about 300 MB idle. Each new chat adds a helper of about 100 MB that ends a minute or two after its last use. Ten chats in one minute
reached 986 MB of the 1200 MB limit.
