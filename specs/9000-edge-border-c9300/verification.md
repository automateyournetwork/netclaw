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
