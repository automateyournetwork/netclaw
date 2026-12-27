# Draft: NetClaw meets UniFi Network

_Status: draft for owner review (Principle XVII). The WordPress MCP server was not available in the implementation session, so this has not been posted._

A lot of branch offices, labs and home networks run on UniFi. Until now NetClaw could reason about the firewall in front of a site but not the switches, access points and clients behind it. NetClaw 2.20.0 adds UniFi Network controllers through the external rustunifimcp server, pinned to a signed release. It is the second integration on the signed-binary path that spec 286 built for Proxmox, and the shared install helper did not need to change.

**Read-only by default.** Ask "what's on site default?", "how healthy is the branch?" or "why is this client struggling?". NetClaw answers from 13 tools: sites, devices, clients, networks, firewall policy, statistics, and site health, topology and traffic-flow reports. Every call names a controller, so two controllers never get mixed up. UniFi's supported Integration API covers devices and clients. Most other resource kinds, statistics, locate and backups use the controller's private API, so that is a separate, explicit setting. When it is off, NetClaw says what it could not read instead of reporting an empty answer as healthy.

**Governed lab changes.** Lab mode adds change sets with the usual NetClaw pattern: observe, record a GAIT baseline, plan, show the server's preview, apply, verify with a fresh read. Lab mode waives the second approver and nothing else. UniFi has no candidate configuration and no commit, so an apply is a sequence of live writes. NetClaw shows the preview, including that statement, before it applies. A partial result is reported from a fresh read and undone only through a planned rollback change set. In testing, a change made out of band after staging was refused as stale, and a set left past its window was refused with nothing written.

**Two people for production.** In two-person mode the server runs as a system service under its own account. The agent plans and applies but cannot approve. A human approves with `unifi-approve.sh`, which shows the stored preview and approves exactly the plan they read. Live, the agent's own approve call was refused with a 403 while the operator's helper went through.

**One switch for one-step actions.** `UNIFI_ALLOW_DIRECT_COMMIT=true` enables the seven actions the server gates: device restart, adopt, upgrade and PoE power-cycle, and client block, unblock and reconnect. Locate and backups change no configuration and need no switch. With the switch off, the server refuses the device actions and the client tool is not even in the agent's token.

**Found along the way.**
- NetClaw's own system prompt still said UniFi was "read-only today; decline any change request". That would have made the agent refuse every lab and two-person change. A test now pins the wording.
- Ubuntu 26.04 ships sudo-rs, whose `sudo -v` asks for a password even under NOPASSWD. The migration now checks `sudo -n true` first.
- Under `systemd --user` only the seccomp directives are actually enforced. The filesystem and namespace lines are accepted and do nothing. The user unit now carries only what is enforced, and the docs say so.
- A review caught a time-of-check race in the system-unit upgrade steps. They now verify a copy that only root can write.

**What we could not test.** The lab controller had no adopted device or client, so device and client actions were proven only up to the controller (test addresses, rejected as unknown). We have not yet reconnected a real client. The coverage roadmap marks UniFi as covered (claimed) rather than verified for the same reason.

Setup: `scripts/install.sh --add unifi`, a least-access controller API key in `.env`, then `scripts/unifi-enable.sh enable`. See `docs/UNIFI.md`.
