# Contract: IOS-XE install manifest

Every device change made by the installer, in order, each with its removal. Before applying: snapshot to `usbflash1:`, preflight read, exclusive lock. Values in `<>` are rendered from the operator's `.env` and preflight, never hard-coded. The `opera_xe` application and any config not listed here is never modified.

| # | Apply | Removal | Why |
|---|---|---|---|
| 1 | `iox` (if absent) | `no iox` (only if this deployment turned it on and no other app needs it) | Application Hosting |
| 2 | `app-hosting appid netclaw-edge` / `app-vnic management guest-interface 0` / `guest-ipaddress <app-ip> netmask 255.255.255.0` / `app-default-gateway <gw> guest-interface 0` | `no app-hosting appid netclaw-edge` (after stop, deactivate, uninstall) | Management-network attachment |
| 3 | `app-resource profile custom` (`cpu <n>`, `memory <mb>`, `vcpu <n>`) and `app-resource docker` `run-opts` bind mount | removed with the appid | Resource budget and persistent data |
| 4 | `logging host <app-ip> vrf Mgmt-vrf transport udp port 514` (+ `logging trap <level>`) | `no logging host <app-ip> vrf Mgmt-vrf` | Syslog feeder |
| 5 | `snmp-server host <app-ip> vrf Mgmt-vrf version 2c <community-ref> ...` and a minimal trap set | `no snmp-server host <app-ip> ...` | Trap feeder |
| 6 | gNMI enablement (`gnxi` and secure-server settings) and a read-only telemetry scope | matching `no` commands | Telemetry feeder |
| 7 | (optional, operator-approved) `ntp server <server> vrf Mgmt-vrf` | `no ntp server ...` | Event timestamp accuracy |

Rules: idempotent (re-running yields no diff); each entry records `pre_state`; removal restores `pre_state` and verifies by a config comparison that differs only in items the manifest lists as intentionally retained (SC-010); an entry whose live value no longer matches what we applied is **reported, not overwritten** (FR-025). Items 1-6 are applied automatically per the clarification; item 7 only on explicit approval.
