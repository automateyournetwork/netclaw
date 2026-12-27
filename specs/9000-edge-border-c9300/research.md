# Research: NetClaw Edge Border on a Catalyst 9300

Device facts below were read from 10.10.20.181 on 2026-12-23 (read-only unless stated). Items marked **LIVE-CHECK** are not yet proven and have a task that must prove them before the dependent work is called done.

## Device facts

| Fact | Value | Source |
|---|---|---|
| Model / software | C9300-48T, IOS-XE 26.02.01 | `show version` |
| Hosting storage | `usbflash1:` SSD-120G, 101 GB free; internal flash is **not** supported for apps | `dir usbflash1:`, Cisco guide |
| Host DRAM | 7.5 GB, ~50% used (~3.7 GB free) | `show platform resources` |
| App CPU quota | 25% = 7400 units | `show app-hosting infra` (earlier) |
| Docker engine | v19.03.13-ce under IOx 2.17.0 | `show iox-service` |
| Management | Gi0/0 in `Mgmt-vrf`, 10.10.20.181/24, default route via 10.10.20.254 | running config |
| Management services | NETCONF-YANG (with candidate datastore), RESTCONF, HTTPS server on | running config |
| AAA | `aaa authentication login default local`, `aaa authorization exec default local`; no TACACS+/RADIUS | running config |
| DNS / NTP | No name server, NTP disabled; clock reads correctly (UTC) | running config, `show clock` |
| Internet | Default route exists; ping to 8.8.8.8 got no replies | `ping vrf Mgmt-vrf` |
| Guest Shell | `guestshell enable/run/portforwarding` present; Guest Shell is CentOS Stream 8 | `guestshell ?`, device log |
| Existing app | `opera_xe` (lab's, now stopped/deactivated by someone else) | device log |
| IOx state | **Disabled again** by another session at 18:53 UTC (we enabled it earlier) | device log |

## Decisions

### R1. Package and install
- **Decision**: Build one linux/amd64 image, `docker save` it to a tarball, copy to `usbflash1:`, and run `app-hosting install appid netclaw-edge package usbflash1:netclaw-edge.tar`, then `activate` and `start`.
- **Rationale**: Docker apps install without IOx packaging since 16.12.1 (Cisco guide); no `ioxclient`/`package.yaml` needed.
- **Alternatives**: IOx-package with `ioxclient` (extra tool, unnecessary); pull from a registry (switch has no DNS or internet).
- **LIVE-CHECK**: install of a docker-save tar on 26.02.01 and its signature-verification setting (`show app-hosting infra` showed verification disabled).

### R2. Image base and content
- **Decision**: `python:3.12-slim` (glibc) with Node 24, `supervisor`, `tini`. Processes: Border daemon, `syslog-mcp`, `snmptrap-mcp`, `gnmi-mcp`, `catalyst-edge-mcp`, HUD; pyATS Member `autostart=false`. No model, no OpenClaw gateway, no RAG or memory stacks.
- **Rationale**: glibc avoids the pyATS musl workaround spec 222 needed. Leaving out the AI runtime and heavy stacks keeps the image near 2 GB and idle memory under 700 MB.
- **Alternatives**: Alpine (smaller, but pyATS needed a special 26.11 build); full NetClaw (far over budget).

### R3. Network attachment and HUD exposure
- **Decision**: `app-vnic management guest-interface 0` on Gi0/0 with a static guest address in the management subnet and `app-default-gateway 10.10.20.254`; the HUD listens on that address, port 8443. The DNS name points at that address.
- **Rationale**: Cisco's guide documents this attachment (static or DHCP). It documents **no NAT or port forwarding** on the management interface, so the earlier "portforward" idea is not supported by the docs. `guestshell portforwarding` exists but applies to Guest Shell only.
- **Alternatives**: AppGigabitEthernet VLAN (touches data plane, rejected by the operator); `run-opts -p` NAT (not documented; test only as a bonus).
- **Risks / LIVE-CHECK**: (a) choose a free address after an ARP/ping preflight so the lab isn't disturbed; (b) the container ⇄ switch path on the same subnet: the switch must reach the container (syslog, traps, telemetry) and the container must reach the switch's own management address (RESTCONF/NETCONF/SSH). Hairpin behaviour is unproven. Fallbacks: Guest Shell `cli` module for the container-to-switch direction, and loopback-based reachability.

### R4. HUD sign-in delegated to the switch
- **Decision**: Validate credentials by authenticating to the switch (SSH, then `show privilege` for the level). The switch's own AAA decides, so local, TACACS+ and RADIUS work with no NetClaw user store. Map: 15 → propose/approve; 1–14 → read-only; 0 → refused (spec FR-011). Rate-limit per source and lock out temporarily; sessions are short-lived signed tokens with an idle timeout.
- **Rationale**: Honors "use the device's accounts" with the least code and no second source of truth.
- **Alternatives**: copy credentials into NetClaw (rejected); RESTCONF basic auth only (does not return privilege level reliably).
- **LIVE-CHECK**: where the existing HUD server accepts a pluggable auth provider (spec 209/210 added SSO and a local-access file); confirm and extend rather than fork.

### R5. CRUD and rollback path
- **Decision**: Reads and writes go through RESTCONF/NETCONF (`ncclient` against the candidate datastore, which is already enabled) with **confirmed-commit** and a timer, plus a pre-change config snapshot on the SSD and `configure replace` as the second-line restore. Applies happen under an exclusive lock (NETCONF `lock` / `configure terminal lock`). Guest Shell (`guestshell run …` over SSH, CentOS Stream 8 with the `cli` module) is the fallback path and the on-box command path for Story 5.
- **Rationale**: Confirmed-commit restores automatically if management access is lost, which is the exact failure the spec calls out.
- **Alternatives**: CLI-only scraping (fragile, no atomic commit).
- **LIVE-CHECK**: confirmed-commit behaviour on 26.02.01 and that a lock held by another session produces a clear refusal.

### R6. Always-on listening
- **Decision**: Syslog UDP/514 via `syslog-mcp` (24 h retention is already its default, rate limiting and dedup exist); SNMP traps via `snmptrap-mcp`; telemetry via `gnmi-mcp` **dial-in** subscriptions (reconnect with backoff, gap detection). Switch-side settings: `logging host <app-ip> vrf Mgmt-vrf`, `snmp-server host <app-ip> vrf Mgmt-vrf …`, and `gnxi`/gNMI enablement. Overload shedding keeps critical events and sheds low-severity first, recording the shedding.
- **Rationale**: Reuses existing, tested receivers; no new collector code.
- **Alternatives**: gRPC dial-out MDT (needs a new `MdtDialout` server; kept as a later enhancement).
- **LIVE-CHECK**: gNMI/`gnxi` is not enabled today (running config shows only NETCONF and RESTCONF); enabling it is part of the install manifest.

### R7. Certificate with no internet on the switch
- **Decision**: Issue the `netclawoncatalyst.automateyournetwork.com` certificate on the operator's workstation with the existing `lego` DNS-01 tooling (GoDaddy), then deliver certificate and key to the container volume with `0600`; renewal is an operator-side job. If the container later has egress, it can renew itself. Fallback: clearly labelled self-signed certificate.
- **Rationale**: DNS-01 needs no inbound access and, done off-box, no switch egress. The DNS A record points the name at the container's private address (reachable over the VPN only).
- **Credential (resolved 2026-12-23)**: GoDaddy accepts the token as a single `Authorization: Bearer` value; no separate secret is needed (confirmed by `modern_website/discovery/CONNECTION_STATUS.md` and by a read-only check today). Both `GODADDY_API_KEY` in the project `.env` and `GODADDY_PAT` in `~/.openclaw/.env` returned HTTP 200 (21 records) for `automateyournetwork.com`; no record named `netclawoncatalyst` exists yet. The existing NetClaw tooling (`scripts/ha-dns-godaddy.py`, `ha-r10-acme-hook.py`) reads `GODADDY_PAT`, so the plan standardizes on `GODADDY_PAT` and the installer maps from `GODADDY_API_KEY` if only that is set. **DNS write permission is untested**; it is proven at implementation time with the operator's go-ahead, by creating the one A record.
- **External changes (need operator go-ahead at implementation time)**: create the DNS A record; request the certificate.

### R8. Risk with an on-box pyATS Member
- **Decision**: The Border forms a Risk (spec 056 pattern) and enrolls pyATS as Member `edge-pyats`, started on demand by the Border (`autostart=false`, one job at a time, `nice`, wall-clock and memory ceilings). The testbed is generated from `C9K_*` for the host switch, connecting to its management address with credentials from the environment. Before/after captures from this Member are the evidence used by the change engine's verify step.
- **Rationale**: Meets the new requirement while keeping idle cost near zero.
- **Alternatives**: always-on Member (too expensive); run pyATS inside Guest Shell (CentOS 8, older Python, limited resources).
- **LIVE-CHECK**: parse/learn latency and peak memory for the chosen commands on this device; tune the ceiling.

### R9. Resource profile
- **Decision**: `app-resource profile custom`: `cpu 3700`, `memory 1536`, `vcpu 2` to start (half of the 7400-unit quota, 1.5 GB), tuned from measurement. Persistent data via `run-opts` bind mount to the SSD data share. The Cisco guide gives no numeric platform maximums (they are images), so the device must be asked.
- **LIVE-CHECK**: `show app-hosting resource` and `show app-hosting infra` currently report "not responding" because IOx is disabled; re-read once IOx is running.

### R10. Start-on-boot and "reload" testing
- **Decision**: Rely on the app-hosting auto-restart (documented as default-on) and verify it. Because the constitution forbids NetClaw issuing `reload`, SC-002 is demonstrated by (a) `app-hosting stop/start` and an IOx service cycle done by NetClaw, and (b) an operator-initiated reload when the operator chooses to run one.
- **LIVE-CHECK**: auto-restart after IOx cycle; document the operator-reload procedure.

### R11. Sharing the switch
- **Decision**: Preflight always reads current state (IOx enabled? app present and running? feeders present? who else is logged in? recent config events). Applies take an exclusive lock. The install manifest records ownership, and the installer refuses to override a change it did not make. Coordination with other sessions is done by the operator; the log showed another session on the same workstation modified IOx and `opera_xe`.
- **Rationale**: Prevents the "we undo each other" failure already observed.

### R12. Model access
- **Decision**: Reasoning uses hosted `claude-sonnet-5-5` with the key from `.env`. With no verified egress, the first release degrades gracefully (FR-023): listening, sign-in, search and direct device tools keep working; reasoning-assisted HUD features show "model unreachable". An approved egress path (DNS server plus proxy or relay through the operator's NetClaw) is a task, not an assumption.
- **LIVE-CHECK**: test egress from inside the container once it runs; the switch-level ping alone is not conclusive (ICMP may be filtered).

## Open live checks (ordered)

1. Coordinate with the other session; confirm IOx stays enabled. (blocker)
2. `show app-hosting resource/infra` limits with IOx up.
3. Install a trivial docker-save tarball; confirm install/activate/start and auto-restart.
4. Management attachment: static address, container ⇄ switch reachability both ways.
5. Confirmed-commit and lock behaviour via NETCONF.
6. gNMI enablement and a dial-in subscription.
7. Egress from the container (DNS, HTTPS) and certificate delivery path.
8. pyATS parse/learn cost; tune ceilings.
