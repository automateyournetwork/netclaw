# Verification

2026-12-23 · NetClaw's own gNMI server. No pyATS MCP change.

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with certificate checking on against a lab CA. The checks called the server's tool functions in one process.

| Check | Result |
|---|---|
| Capabilities | 486 models; JSON, JSON_IETF and PROTO |
| Read one OpenConfig and one native value | Port state `UP`, and CPU load |
| Read config only (`data_type`) | Only configuration values came back |
| Subscribe to CPU load every 5 seconds (SC-002) | At least three samples, 5 seconds apart, with path and value |
| Cancel (SC-002) | The switch listed the subscription while it ran, and no longer after the cancel |
| `ON_CHANGE` on a port state | The switch refused it, and NetClaw reported the reason |
| Self-signed certificate on the switch | Every call was refused with `Device has not been provisioned` |

The checks were run by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| New `gnmi` suite against a local TLS gNMI server (SC-001) | 14 passed. Each fix had at least one test that failed on the code before it |
| `unit`, `setup-installer`, `installer`, `netconverter`, `skill-limits` and `token-budget` suites | Passed. `setup-installer` first needed the reviewed hash of the gNMI install step, because its printed vendor list changed |

## Not tested

- IOS XR, Juniper, Arista and Nokia devices after these changes. The local server covers the shared code only.
- gNMI Set on IOS XE, long-running or many subscriptions, and an update rate faster than 5 seconds.
