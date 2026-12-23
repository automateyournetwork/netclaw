# Verification

2026-12-23 · [pyATS_MCP PR #34](https://github.com/automateyournetwork/pyATS_MCP/pull/34), in the commit that spec 299 pinned: `3ca8c4ee74ff45cff29b7e81caffd7fb660f2bc0`

## Live device

A reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, through the NetClaw bridge.

| Check | Packets | Result |
|---|---|---|
| The skill's first command: Gi1/0/1, 10 seconds | 13 | STP, loopback, DTP and ICMPv6. Stopped by the time limit |
| Gi1/0/1, incoming only | 10 | STP only |
| Control plane, at most 5 packets | 5 | Stopped by the packet limit |
| Gi1/0/1 with a TCP filter for example addresses | 0 | The result says that this is not proof |
| Open each pcap with `tcpdump` (SC-002) | 13, 10 and 5 | Same number of packets as reported |
| Pcap file permissions | | Readable by the owner only |
| `show monitor capture` afterwards (SC-001) | | Empty |

The skill's filter example uses example addresses, so it could only be tested without matching traffic. The commands were run by the developer's coding agent, not by a deployed NetClaw agent.

## Offline

| Check | Result |
|---|---|
| Upstream tests, Python 3.10, 3.11 and 3.12 | 364 passed on each |
| `unit`, `setup-installer`, `skill-limits` and `token-budget` suites | Passed |
| HUD page tests, after their helpers were made to wait for the page. One had failed at random in CI | 23 passed, also in 12 repeated runs under load |
| Suites and managed runtime tests for the pin | Passed in spec 299. The pin is unchanged |

## Not tested

- A filter that matches real traffic, and a busy port.
- Opening the pcap with `packet-analysis`, because `tshark` is not installed on the test computer.
- Other platforms.
