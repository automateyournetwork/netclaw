# Verification log: NetClaw Edge Border on a Catalyst 9300

Live device: C9300-48T, IOS-XE 26.02.01, 10.10.20.181 (DevNet lab, shared). Times are device clock (UTC, ~3 h ahead of the workstation clock in places). Credentials never recorded here.

## 2026-12-23

| # | Check | Result |
|---|---|---|
| 1 | T005 coordination with the other NetClaw session using the switch | Agreed. It will not remove `iox`, touch `opera_xe` or Guest Shell without telling us; it uses Gi1/0/37, `NETCLAW-*` applets, `netconf-yang feature candidate-datastore` and `flash:netclaw-baseline.cfg` (all left untouched). It pauses NETCONF confirmed-commit tests while we change config. |
| 2 | T012 preflight (read-only) | IOS-XE 26.02.01; IOx initially off; AAA local only; Gi0/0 `Mgmt-vrf` 10.10.20.181/24; NETCONF/RESTCONF on; no DNS, no NTP; SSD 101 GB free; DRAM ~3.7 GB free. |
| 3 | IOx limits once running | CPU quota 25% (7400 units) all free; vCPU max 2; app memory 2048 MB; storage 91.7 GB. Planned profile (cpu 3700, memory 1536, vcpu 2) fits. |
| 4 | Container address | 10.10.20.182: no ARP, no reply from the switch or the workstation. |
| 5 | gNMI | `gnxi`, `gnxi secure-init`, `gnxi secure-server` applied; `show gnxi state` = Enabled / Up. |
| 6 | **Shared-switch incident** | A cancelled NETCONF confirmed-commit by the other session restored the earlier running config and silently removed `iox` (gNMI lines survived). Re-added `iox`; the other session now holds its tests while we change config. Every apply step re-reads state afterwards. |
| 7 | **Managed security policy** | `copy http://...` to the switch is rejected: "weak file transfer protocol like FTP/TFTP/RCP/HTTP ... use SFTP/HTTPS/SCP". Used `ip scp server enable` and an SCP push instead (added to the manifest). |
| 8 | SCP throughput | ~140 KB/s over the lab VPN, so the 124 MB image takes about 15 min. Plan: keep images small; layer heavy members (HUD, Border, pyATS) as separate installs. |
| 9 | Image v0 (edge gateway, listeners, device tools, MCP) | linux/amd64, 124 MB. Runs locally under emulation: `/healthz` OK, `/edge` and `/edge/api/*` refuse unauthenticated access (303/401), idle memory ~94 MB. |
| 10 | Unit tests | 45 passing (policy, audit chain, events and shedding, gap detection, device auth, change engine, edge app). |

## 2026-12-24 (sandbox reset, rebuild, gNMI, federation)

| # | Check | Result |
|---|---|---|
| 1 | Operator-initiated lab reload (T083, SC-002) | Reload confirmed 23:56 EST 12-23. The switch did not answer for about 7.5 h, then came back with its startup configuration reset to the sandbox default (no `iox`, no app definition); the SSD kept the image tars and the app persistent disk. **Reload survival is NOT proven**: the reset was the sandbox's, not the app's. Do not reload a DevNet sandbox again. |
| 2 | Rebuild on the reset switch | `iox`, install (RUNNING), settings, arp, tunnel, health, verify: four members ok. `write memory` saved the app definition. Persistent data (venvs, members, overlay) survived. |
| 3 | Bug found and fixed: warmer counted cgroup v1 page cache as used memory | NetBox and pyATS were refused with `insufficient_memory` on an idle box. `risk_warm.read_memory` now subtracts `total_inactive_file`. Regression test added. |
| 4 | gNMI (T-gnmi) | Importing the real Let's Encrypt certificate (EC p384 key) made SSH offer only an ECDSA host key it could not sign with (every new SSH session died at key exchange) and crashed `gnmib` (rc 139, held down). Recovered through the RESTCONF CLI RPC (`ip ssh server algorithm hostkey rsa-sha2-512 rsa-sha2-256 ssh-rsa`). gNMI now runs on the self-signed RSA trustpoint `NETCLAW-HTTPS` shared with HTTPS (an unbound self-signed trustpoint is auto-deleted by the switch), with `gnmi-yang secure-allow-self-signed-trustpoint`. `p_gnmi` rewritten with these steps. |
| 5 | gNMI results | Capabilities: gNMI 0.7.0, 486 models. Streaming works with the `rfc7951:` origin: interface counters (wildcard keyed path), CPU, memory, temperature. The list-wide `.../interface/statistics` path is closed by the switch. Telemetry feed `ok`. |
| 6 | Live telemetry tab `/edge/viz` | Served 200 with assets; snapshot reports `source: gnmi` (no RESTCONF request). Header link added (class `gohud3`, because the server strips `gohud gohud2` anchors when the full HUD is absent). |
| 7 | Federation with the Itential NetClaw (NCFED, pinned, `cert_mode=enforce`) | Edge identity changed from `as65001-4.4.4.4` (a duplicate of the gateway) to `as65010-10.10.20.182`. Gateway (lower AS) dialed 10.10.20.182:1179. Both sides: `federated`, channel `up`, trust model `pinned`, verify state `verified`. Trust both ways: chat and the shared skill `gait-session-tracking`. Chat round trip (gateway to Edge, read-only) answered correctly. The Edge advertises 1 skill; the gateway advertises 78. |
| 8 | Tests | 553 passing, 1 skipped in `tests/catalyst_edge`. |

## 2026-12-28 to 2026-12-30 (field fixes, on a Catalyst 8000V running IOS XE 17.13.1a)

The 8000V runs a patched build of an earlier Edge release, not this exact tree. Neither fix has been run on a Catalyst 9300.

| # | Check | Result |
|---|---|---|
| 1 | SSH session reuse (T108) | Successful logins by the Edge fell from 72 in a minute to 2 after the install. 32 reads, four at a time, all came back correct on 4 logins. |
| 2 | Tool start timeout (T109) | OpenClaw 2026.7.1-2 allows 1.5 s to list tools when `requestTimeoutMs` is unset. On another NetClaw edge build, with the same agent software, two of three chats started right after a restart ran without device tools. With 30 s set, four simultaneous chats on the 8000V all read the router. The failure itself was not seen on the 8000V. |
| 3 | Offline tests | `tests/catalyst_edge`: 1,686 passed, 8 skipped (12 new). |
