# Verification

## Offline

| Command | Result |
|---|---|
| `python -m pytest tests/eos_edge` | PASS, 58 |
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
| Anthropic with the made-up key | refused with HTTP 401, as expected |
| Dashboard and local chat in Chrome | PASS |

The change, fault and reload checks ran on builds just before the chat bundle was rebuilt from source. On the final build, the
sign-in, permission and one create and delete change were repeated. The browser and fault checks were not.

## Not tested

Physical switches, other EOS releases, MLAG, IS-IS in use, scale, production mode, SNMPv3, federation, and answers from a real model.
A brief "CPU over 90%" finding appeared a few minutes after the reload and cleared by itself.

Agent image scan: 2 CRITICAL and 52 HIGH in OpenClaw 2026.7.1-2's own packages (the version NetClaw pins), plus the 53 HIGH in Debian. The
CRITICAL ones are `cross-spawn` (Windows only) and `proxy-addr` (needs a trusted-proxy setting this gateway does not use).
