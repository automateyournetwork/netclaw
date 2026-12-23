# NetClaw on a Catalyst 9300 (spec 9000) — hand-off and replication guide

> **Status: under development (experimental).** This runs a real NetClaw Border, and a Risk of members, *inside* a Catalyst 9300
> as IOx app-hosting containers. It works end to end on a real C9300-48T (IOS XE 26.02.01) in a DevNet sandbox, but several
> roadmap items are unfinished (see [Roadmap and outstanding](#roadmap-and-outstanding)). Treat it as a lab build. Nothing here is
> released, and no client build is published from it. Spec: `specs/9000-edge-border-c9300/`.

## Preface: from bringing the model to bringing the agent

In 2024 John Capobianco showed Ollama running on a Catalyst 9300: a small model (TinyLlama, then Phi-3) in the IOS XE Guest Shell,
triggered by EEM scripts, writing summaries back to syslog. That put the **model** on the edge device. This spec is the next step:
put the **agent** there. A NetClaw Border listens to the switch's own syslog, traps and telemetry, serves a dashboard behind the
switch's own accounts, and can change the device through an approve-and-rollback workflow. Its members (CVE, NetBox, pyATS) answer to the Border.
The model itself stays in the cloud (Sonnet 5.5), reached through a reverse tunnel to the operator's workstation, because the lab
switch has no direct internet.

## What you get

| Piece | What it does |
|---|---|
| **Edge Border** (IOx app `netclaw_edge`) | Listens for syslog, SNMP traps, gNMI telemetry and RESTCONF poll data. HTTPS front door that signs users in with the **switch's own local accounts** (TACACS+/RADIUS is the production path). Change workflow: propose, approve, apply (NETCLAW candidate datastore + confirmed commit), verify, auto-rollback. Hash-chained audit log. |
| **`/edge` dashboard** | CPU, memory, temperature, feeds, events, interfaces, change workflow, CVE health, NetBox sync, on-demand health tests, and one card per routing protocol once that protocol is configured. |
| **Risk on the box** | A Border daemon (iN2N) plus separate members that dial it: CVE (NVD + CISA known-exploited), Cisco PSIRT (authoritative IOS XE advisories with first-fixed releases; needs `CISCO_PSIRT_OPENVULN_API_KEY`/`_CLIENT_SECRET` in `edge.env`), NetBox, and a lean pyATS member. The real NetClaw HUD runs on the box and is reached at `/hud/`. |
| **FRR lab router** (optional, separate IOx app `frr_lab`) | An independent router (own container, vnic and MAC) on the private segment, for BGP, OSPF, IS-IS and EIGRP adjacency tests against the switch. |
| **Reverse tunnel** | The container dials nothing. The operator's workstation dials the container over WSS and carries only allow-listed hosts (model API, NVD, CISA) and named local services (NetBox). |

## The reverse tunnel (why it exists, how it works)

**Why.** The DevNet sandbox switch has no route to the internet, and its container can only reach the management network. The agent still needs
three outside things: the model API (`api.anthropic.com`), CVE data (NVD and CISA) and, in our lab, a NetBox on the workstation. A real switch
with a proxy or internet path does not need this; skip it there.

**Direction.** The container never dials out. The **workstation dials in** to the container over the VPN, so only the workstation's internet
path is used and nothing on the lab network has to allow egress.

```
 container (on switch)                                   workstation (VPN to the lab)
 ┌──────────────────────────────┐   WSS  /tunnel  :8443   ┌────────────────────────────────┐
 │ apps set HTTPS_PROXY ─►      │ ◄────────────────────── │ scripts/edge_egress_proxy.py   │
 │ 127.0.0.1:3128 (CONNECT proxy)│   one outbound socket   │ dials the container, then      │
 │  TunnelHub ── frames ───────►│ ───────────────────────►│ opens real TCP to allowed hosts│
 └──────────────────────────────┘   from the workstation  └──────────────┬─────────────────┘
                                                                          ▼ api.anthropic.com / NVD / CISA / NetBox
```

**Protocol.**
1. The workstation opens a WebSocket to `wss://<container>:8443/tunnel`.
2. **Mutual HMAC-SHA256 authentication** using the shared `C9K_TUNNEL_SECRET`: each side proves it holds the secret by answering the other's random nonce. The secret never crosses the wire and is never logged.
3. Inside the socket, binary frames `>BI` (type, stream id) multiplex many connections: `OPEN` (carries host:port), `DATA`, `CLOSE`, and `OK`/`FAIL` replies.
4. In the container a local **HTTP CONNECT proxy** on `127.0.0.1:3128` (set as `HTTPS_PROXY`) turns every client's CONNECT into an `OPEN` frame. The HTTP libraries, the model client and the members need no special code.
5. **Two allow-lists**, one at each end: the container refuses to open streams to unlisted hosts, and the workstation refuses to dial them. Defaults: `api.anthropic.com`, `services.nvd.nist.gov`, `www.cisa.gov`, `apix.cisco.com`, `id.cisco.com` (the last two are Cisco PSIRT).
   The workstation can also expose **named routes** (`--route netbox.local=127.0.0.1:8000`) so the container can reach a local service by name without ever choosing an address. A container-side forward (`NETCLAW_EDGE_FORWARDS="8000=netbox.local:8000"`) maps a local port onto one.

**Security notes.** TLS to the real destination still terminates at the client (the tunnel carries opaque bytes after CONNECT). Anyone who can reach `:8443` but lacks the secret
cannot open a tunnel. Rotate the secret by editing `.env`, re-running `settings`, then restarting both ends. During bootstrap the allow-list is temporarily widened for package hosts (PyPI, npm, nodejs.org); narrow it afterwards.

**Operating it.** Start it on the workstation before anything that needs the internet; if it is down the feeds stay green but the model, CVE and bootstrap calls fail with a clear `egress: down` on the dashboard.
It reconnects on its own. After any app restart, refresh the gateway's ARP entry for the container (see lessons below) or the workstation will not reach `:8443`.

## What you need

- **A Catalyst 9300** (tested: C9300-48T, IOS XE 26.02.01) with **IOx**, an **SSD** (USB flash file system) and `AppGigabitEthernet1/0/1`.
  - **A Catalyst 9200 will not work** (no app hosting). DevNet sandboxes sometimes hand out a 9200 stack: check `show inventory` for a C9300 and
    `show interfaces AppGigabitEthernet1/0/1` before you start.
  - The SSD's file system name differs between switches (`usbflash0:` or `usbflash1:`). The installer detects it; override with `C9K_STORAGE`.
- IOx quota is shared and small: about **25% CPU and 2048 MB RAM** total. Defaults here: Border 3000 CPU units / 1792 MB, optional FRR 600 / 256.
- On the workstation: Python 3.12 with `paramiko scp websockets pygnmi httpx`, Docker (to build the images), `lego` (for a real certificate), and an Anthropic API key.
- A DNS name you control for the HTTPS front door (optional: the Border also serves a self-signed certificate).

## Replicate on a DevNet sandbox

> **Fastest path:** `python3 scripts/catalyst_edge_rebuild.py --dry-run`, then run it without `--dry-run`. It runs the phases below with a check after each (and resumes with `--from <phase>`). The manual steps remain here so you can see what it does.

1. Reserve the **Catalyst 9300** sandbox, connect the VPN, put `C9K_HOST`, `C9K_USERNAME`, `C9K_PASSWORD` in a git-ignored `.env` (mode 0600). Generate `C9K_TUNNEL_SECRET`
   (random 32+ characters) and set `ANTHROPIC_API_KEY`. Never commit `.env`; never put credentials in the switch config.
2. Build the image: `deploy/catalyst-edge/build.sh` (linux/amd64, about 130 MB). Optional FRR image: `deploy/frr-lab/build.sh`.
3. Preflight: `python3 scripts/catalyst_edge.py preflight` (read-only). `python3 scripts/catalyst_edge.py manifest` prints every config line it will apply, with its removal.
4. Enable `iox` and `ip scp server enable`, push `netclaw-edge.tar` to the SSD over **SCP** (about 9 minutes; the sandbox policy rejects HTTP and TFTP copies), then
   `python3 scripts/catalyst_edge.py install`.
5. `settings` delivers the app's private `edge.env` (credentials never touch the running config). `cert` delivers a certificate if you have one.
6. Start the workstation tunnel: `python3 scripts/edge_egress_proxy.py --allow-host api.anthropic.com --allow-host services.nvd.nist.gov --allow-host www.cisa.gov --allow-host apix.cisco.com --allow-host id.cisco.com --route netbox.local=127.0.0.1:8000`.
7. After a restart the container gets a new MAC address and the lab gateway keeps a stale ARP entry. Fix: `clear arp-cache vrf Mgmt-vrf <container-ip>`.
8. Risk runtimes (Python venvs, Node, OpenClaw, HUD) are installed onto the app's persistent disk through the tunnel, not baked into the image: deliver the source bundle and run
   `deploy/catalyst-edge/risk_bootstrap.py` in the container (about 25 minutes), then `deploy/catalyst-edge/risk_init.py provision`. The container is Debian slim, so a tiny `ps` stand-in is provided (`deploy/catalyst-edge/` notes).
9. Open `https://<your-name>:8443/edge`, sign in with the switch account.

## Replicate on your own (real) gear

- **Internet:** a production switch can usually reach the model API itself. Drop the tunnel: set `HTTPS_PROXY` in `edge.env` to your proxy or leave it empty.
- **Auth:** replace local accounts with TACACS+/RADIUS in `aaa` and the Border follows the switch's own privilege level (15 = may approve changes).
- **Mode:** `NETCLAW_EDGE_MODE=production` fails writes closed until a change-request hook approves them. `lab` mode allows writes, still audited.
- **Telemetry:** gNMI on IOS XE needs `gnxi secure-password-auth` and a trustpoint, and rejects QoS markings in subscriptions (the Border handles this).
- **SNMP:** many managed environments reject SNMPv2c. Use SNMPv3 for traps, or rely on the syslog and RESTCONF polling already wired in.
- **Never** `reload`, `write erase` or `format` from NetClaw (a hard rule). Review `specs/9000-edge-border-c9300/` before pointing it at production.

## Hard-won lessons (so you do not repeat them)

- Reinstalling or upgrading the app changes its MAC and strands it behind a stale ARP entry. Prefer stop/start, or `app-hosting upgrade`; never uninstall to upgrade.
- `app-hosting data ... copy` refuses to overwrite: delete first. It also leaves new files root-only (0600) so a non-root app cannot read them; the app loads overlay modules from its data directory.
- SCP to the switch allows **one transfer per connection**; open one connection per file.
- gNMI native YANG paths need the `rfc7951:` origin on IOS XE, and a bad origin fails silently inside the client library: watch for a feed that is "subscribed" but never receives.
- IOx quotas are tight: the Border and members must run on demand where they can (cold members), and a second app (FRR) means shrinking the first.
- Do not touch apps you did not install (the DevNet lab has its own).

- **Certificates on the switch (read before you touch PKI).** A fresh switch's HTTPS server can point at a missing trustpoint (RESTCONF then fails with a TLS internal error): create a trustpoint and `ip http secure-trustpoint` it. gNMI wants a trustpoint holding an imported real certificate (self-signed gives "Device has not been provisioned"). In one run, importing the real PKCS12 and re-pointing HTTP/gNMI at it left the switch unable to complete SSH or HTTPS handshakes, with no recovery path in a console-less sandbox. Do the import first, verify SSH and RESTCONF from a fresh connection straight away, delete the PKCS12 file immediately, and keep a spare session open.

## Roadmap and outstanding

State legend: **Verified live** = ran on a real C9300; **Built, tested offline** = unit tests and/or Docker interop, never run on the switch; **Open** = not done.

| Item | State |
|---|---|
| Border on the switch, syslog / SNMP-trap / RESTCONF feeds, HTTPS front door, device sign-in | **Verified live** (twice, on two C9300 sandboxes) |
| Approve / apply / roll back change workflow, hash-chained audit | **Verified live** (first sandbox) |
| Reverse tunnel for model, CVE and NetBox traffic | **Verified live** |
| gNMI telemetry | Verified live on the first sandbox with an imported real certificate. On the second, a self-signed trustpoint gives "Device has not been provisioned"; the real-certificate step then wedged SSH/HTTPS (see lessons). The rebuild script now orders this last and verifies after each step. |
| `/edge` dashboard: base cards | **Verified live** |
| `/edge` dashboard: NetBox sync, on-demand tests, protocol cards, PSIRT, security posture | Built, tested offline (not yet seen in a browser on the switch) |
| Risk on the box: Border daemon + CVE and NetBox members | Installed and enrolled on the first sandbox; a routed Border-to-member request is **not yet proven** |
| PSIRT member (authoritative IOS XE advisories) | Built; live API call proven from a workstation; not yet run on the box. Needs your own PSIRT API credentials. |
| Lean pyATS member (core + AEtest + unicon, nine read-only checks) | Built, tested offline with a fake device; unicon login and parsers not yet run on a real switch |
| Cisco CX Cloud member (coverage, contracts, lifecycle) | **Blocked**: the API keys obtain tokens but every data call returns 403. Needs a role in a CX Cloud account and the switch in its inventory. |
| Real NetClaw HUD at `/hud/` | Source and proxy installed; **never confirmed loading**. Memory fit inside the IOx quota is the open question; fallback is the pre-built HUD without the dev server. |
| FRR lab router (separate IOx app) and BGP / OSPF / IS-IS / EIGRP adjacencies with the switch | Built and config-validated; **no adjacency proven on the switch**. Multicast and link-layer frames over the app trunk are untested. FRR's EIGRP is the least mature. |
| NetClaw OSPFv2, IS-IS and EIGRP neighbour speakers (protocol-mcp, RFC-based, read-only) | Built; each forms an adjacency with FRR 10.2.1 in Docker (IS-IS point-to-point and broadcast). Not run on the switch. Known deviations of FRR EIGRP from RFC 7868 are in `docs/eigrp-speaker.md`. |
| NetClaw BGP speaker as a passive neighbour of the switch | Speaker exists; the on-switch peering config is in `docs/EDGE-LOCAL-PEERING.md`; not yet exercised |
| Always-on security posture checks (13) and revised heartbeat | Built, tested with mocked output; parsers not yet run on real IOS XE output |
| Hardening: SNMPv3 traps, TACACS+ / RADIUS sign-in, production change-request hook | Built, tested against fakes only; see `docs/EDGE-HARDENING.md` |
| One-command gated rebuild (`scripts/catalyst_edge_rebuild.py`) | Built, unit-tested with a fake switch; never run end to end |
| eN2N federation with an external NetClaw | **Open.** Needs the peer Border's address, certificate-pin comparison and operator go-ahead. Nothing federates without explicit approval. |
| Persist config (`write memory`) and prove survival across a reload | **Open.** The reload is the owner's to run; NetClaw never reloads. |

**Is the Risk part of the smoke test?** Yes: the rebuild's final phase checks that the Border, the CVE / PSIRT / NetBox / pyATS members are enrolled and answer a routed request, that `/hud/` loads, and that every non-telemetry feed is ok.

## Where things are

`specs/9000-edge-border-c9300/` (spec, plan, tasks, verification) · `mcp-servers/catalyst-edge-mcp/` (the Border app) · `deploy/catalyst-edge/` (image, risk installer and provisioner) ·
`deploy/frr-lab/` (FRR app and the matching switch-side config) · `scripts/catalyst_edge.py` (installer and operations) · `scripts/catalyst_edge_rebuild.py` (gated one-command rebuild) · `docs/EDGE-LOCAL-PEERING.md`, `docs/EDGE-HARDENING.md`, `docs/ospf-speaker.md`, `docs/isis-speaker.md`, `docs/eigrp-speaker.md` · `scripts/edge_egress_proxy.py` (workstation tunnel) · `tests/catalyst_edge/`.

Questions, fixes and real-gear reports are welcome: open an issue and tag the spec number (9000).
