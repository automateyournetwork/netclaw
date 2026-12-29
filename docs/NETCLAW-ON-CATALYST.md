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
- **Never** `reload`, `write erase` or `format` from NetClaw (a hard rule). The one exception is the owner-run lab test in `scripts/catalyst-edge/catalyst_edge_reload.py`: it refuses outside `NETCLAW_EDGE_MODE=lab`, needs `--lab-owner-approved`, and requires the running and startup configs to match. The Border agent and its change engine still refuse `reload` (production needs an approved change request). Review `specs/9000-edge-border-c9300/` before pointing it at production.

## Hard-won lessons (so you do not repeat them)

- Reinstalling or upgrading the app changes its MAC and strands it behind a stale ARP entry. Prefer stop/start, or `app-hosting upgrade`; never uninstall to upgrade.
- `app-hosting data ... copy` refuses to overwrite: delete first. It also leaves new files root-only (0600) so a non-root app cannot read them; the app loads overlay modules from its data directory.
- SCP to the switch allows **one transfer per connection**; open one connection per file.
- gNMI native YANG paths need the `rfc7951:` origin on IOS XE, and a bad origin fails silently inside the client library: watch for a feed that is "subscribed" but never receives.
- IOx quotas are tight: the Border and members must run on demand where they can (cold members), and a second app (FRR) means shrinking the first.
- Do not touch apps you did not install (the DevNet lab has its own).

- **Certificates on the switch (read before you touch PKI).** A fresh switch's HTTPS server can point at a missing trustpoint (RESTCONF then fails with a TLS internal error): create a trustpoint and `ip http secure-trustpoint` it. gNMI wants a trustpoint holding an imported real certificate (self-signed gives "Device has not been provisioned"). In one run, importing the real PKCS12 and re-pointing HTTP/gNMI at it left the switch unable to complete SSH or HTTPS handshakes, with no recovery path in a console-less sandbox. Do the import first, verify SSH and RESTCONF from a fresh connection straight away, delete the PKCS12 file immediately, and keep a spare session open.

## NetBox sync: the switch wins

The NetBox card compares the **live switch** (the Border reads `show running-config | section ^interface` from its own switch) with a structured NetBox snapshot taken by the NetBox **member**. The switch is the authority: where they differ, the card recommends **Push switch state to NetBox**.

| Drift row | Push (recommended): NetBox follows the switch | Pull: the switch follows NetBox |
|---|---|---|
| On the switch, not in NetBox | create the interface | manual text only (removing an interface is never offered) |
| Admin state differs | update `enabled` | manual CLI text |
| Description differs | update `description` | **change workflow** (interface description) |
| In NetBox, not on the switch | mark the interface offline (`enabled=false`), second confirmation per item | **change workflow** for a Loopback; manual CLI text for anything else |
| IP on the switch, not in NetBox | create the IP on its interface | manual CLI text |
| IP in NetBox, not on the switch | mark the IP `deprecated`, second confirmation per item | manual CLI text |

Nothing is ever deleted from NetBox (the plan format has no delete, the member refuses one, and the guard does not expose the delete tools). To remove an object, do it in NetBox yourself.

**Flow.** Tick rows (or **Select all recommended**) and choose Push or Pull per row, press **Preview changes (dry run)** (nothing changes; each side shows object type, id and before to after), then type the item count and press **Approve and apply**. Each item reports ok, failed or skipped; the drift and the last-run stamp refresh afterwards. Viewers see the drift but cannot propose, approve or apply. Every propose, approve, apply and rollback is audited with actor and session (never a token). **Roll back this sync** replays the recorded old values (a created object is marked offline, not deleted; a pulled switch change uses the change engine's own rollback).

**Who does what.** The Edge app is only the planner: it holds no NetBox token and makes no HTTP call. The plan (an exact list of operations with a SHA-256 hash) goes through the Border to the NetBox member's `netbox-sync` skill. The member recomputes the hash, refuses anything outside the plan or the allow-list, re-reads each object immediately before changing it (if its value is no longer the plan's `old` value that item is aborted and nothing in it changes), and only ever touches this switch's interfaces and IPs. Pull items are device changes and run through the same propose, approve, apply, verify and rollback engine as the Change workflow card (lab or production mode, change-request hook in production). Items the engine's form cannot build (admin state, IP addresses, physical-port creation, protected targets) are shown as read-only CLI and never executed.

**The NetBox writer.** The member uses the vendored [`netbox-crud-mcp-server`](../mcp-servers/netbox-crud-mcp-server/README.md) (the owner's `NetBox_MCP`, pinned commit in `PIN`). Upstream has no read-only mode and exposes delete, bulk and 119 object types (users, tokens, permissions), so the member only ever runs `guarded_server.py`: four tools (get, list, create, update), interfaces and IP addresses only (devices read-only), allow-listed fields, PATCH only. Give the member a NetBox token scoped to change `dcim.interface` and `ipam.ipaddress` with no delete permission.

Status: built and tested offline against fakes. Never run against a real NetBox, a real member or a browser.

## Roadmap and outstanding

State legend: **Verified live** = ran on a real C9300; **Built, tested offline** = unit tests and/or Docker interop, never run on the switch; **Open** = not done.

| Item | State |
|---|---|
| Border on the switch, syslog / SNMP-trap / RESTCONF feeds, HTTPS front door, device sign-in | **Verified live** (twice, on two C9300 sandboxes) |
| Approve / apply / roll back change workflow, hash-chained audit | **Verified live** (first sandbox) |
| Reverse tunnel for model, CVE and NetBox traffic | **Verified live** |
| gNMI telemetry | Verified live on the first sandbox with an imported real certificate. On the second, a self-signed trustpoint gives "Device has not been provisioned"; the real-certificate step then wedged SSH/HTTPS (see lessons). The rebuild script now orders this last and verifies after each step. |
| `/edge` dashboard: base cards | **Verified live** |
| `/edge` NetBox push/pull card (switch wins; needs the `netbox-sync` member skill and `netbox-crud` runtime, see its section) | Built, tested offline only (no real NetBox, member or browser) |
| `/edge` dashboard: NetBox drift, on-demand tests, protocol cards, PSIRT, security posture | Built, tested offline (not yet seen in a browser on the switch) |
| Risk on the box: Border daemon + CVE and NetBox members | Installed and enrolled on the first sandbox; a routed Border-to-member request is **not yet proven** |
| PSIRT member (authoritative IOS XE advisories) | Built; live API call proven from a workstation; not yet run on the box. Needs your own PSIRT API credentials. |
| Lean pyATS member (core + AEtest + unicon, nine read-only checks) | Built, tested offline with a fake device; unicon login and parsers not yet run on a real switch |
| Cisco CX Cloud member (coverage, contracts, lifecycle) | **Not part of this Risk.** Deferred to production environments; see [CX Cloud in production](#cx-cloud-in-production). |
| Real NetClaw HUD at `/hud/` | Source and proxy installed; **never confirmed loading**. Memory fit inside the IOx quota is the open question; fallback is the pre-built HUD without the dev server. |
| Chat at `/chat` (the real NetClaw Canvas) | The unmodified Canvas bundle (`ui/netclaw-visual/src/canvas-chat`, MIT, Adam Mason) served from `deploy/catalyst-edge/chat-dist` (built with `npx vite build -c vite.chat-edge.config.js` in `ui/netclaw-visual`; 1.7 MB, no node at runtime). The Edge app implements only the routes it calls (`/api/runtime`, `/api/hud/session`, `/api/gateway/status`, `/api/chat`, `/api/chat/conversations`) and forwards chat to the Border agent over the OpenClaw gateway. Sessions, attachments and evidence export live in the browser. Its SSH-terminal, topology and observability lanes have no backend here and answer 404. **Never opened in a browser; never run against the real gateway.** |
| Full HUD (optional) | `NETCLAW_EDGE_HUD=1` starts it and shows its links; the default is off (saves roughly 300 MB RSS). |
| FRR lab router (separate IOx app) and BGP / OSPF / IS-IS / EIGRP adjacencies with the switch | Built and config-validated; **no adjacency proven on the switch**. Multicast and link-layer frames over the app trunk are untested. FRR's EIGRP is the least mature. |
| NetClaw OSPFv2, IS-IS and EIGRP neighbour speakers (protocol-mcp, RFC-based, read-only) | Built; each forms an adjacency with FRR 10.2.1 in Docker (IS-IS point-to-point and broadcast). Not run on the switch. Known deviations of FRR EIGRP from RFC 7868 are in `docs/eigrp-speaker.md`. |
| NetClaw BGP speaker as a passive neighbour of the switch | Speaker exists; the on-switch peering config is in `docs/EDGE-LOCAL-PEERING.md`; not yet exercised |
| Always-on security posture checks (13) and revised heartbeat | Built, tested with mocked output; parsers not yet run on real IOS XE output |
| Hardening: SNMPv3 traps, TACACS+ / RADIUS sign-in, production change-request hook | Built, tested against fakes only; see `docs/EDGE-HARDENING.md` |
| One-command gated rebuild (`scripts/catalyst_edge_rebuild.py`) | Built, unit-tested with a fake switch; never run end to end |
| eN2N federation with an external NetClaw | **Open.** Needs the peer Border's address, certificate-pin comparison and operator go-ahead. Nothing federates without explicit approval. |
| Persist config (`write memory`) and prove survival across a reload | **Open.** Lab only: `scripts/catalyst-edge/catalyst_edge_reload.py pre|reload|post`, run on the owner's explicit instruction. The Border itself never reloads. |

**Is the Risk part of the smoke test?** Yes: the rebuild's final phase checks that the Border, the CVE / PSIRT / NetBox / pyATS members are enrolled and answer a routed request, that `/hud/` loads, and that every non-telemetry feed is ok.

## CX Cloud in production

CX Cloud is not part of the lab Risk: the DevNet sandbox has no CX Cloud account, and the keys we tried obtained OAuth tokens but every data call returned 403. In a production environment it can be added as one more member (coverage and contract status, hardware and software end-of-life milestones, field notices, advisories) with these prerequisites:

1. A **CX Cloud account** that owns the device, with the switch's serial number visible in its collected inventory (data can lag up to about 10 minutes after first authentication).
2. A Cisco user with a **role on that CX Cloud account** that permits the **CX Cloud APIs** (the v2 Alerts, Contracts, Customer and Inventory APIs), and an **API client (key + secret) per API** created for that account from the CX Cloud / Cisco API console.
3. The account's **`customerId`**, which every data call requires (look it up with the Customer API once the role exists).
4. Egress from the Border to `apix.cisco.com` and `id.cisco.com` (the same two hosts as the PSIRT member).
5. The credentials go into the member's private environment only, never the repository.

Until a call such as `GET /contracts/coverage?serialNumber=<serial>` succeeds, a card would only show invented data, so the lab ships without one.

## Where things are

`specs/9000-edge-border-c9300/` (spec, plan, tasks, verification) · `mcp-servers/catalyst-edge-mcp/` (the Border app) · `deploy/catalyst-edge/` (image, risk installer and provisioner) ·
`deploy/frr-lab/` (FRR app and the matching switch-side config) · `scripts/catalyst_edge.py` (installer and operations) · `scripts/catalyst_edge_rebuild.py` (gated one-command rebuild) · `docs/EDGE-LOCAL-PEERING.md`, `docs/EDGE-HARDENING.md`, `docs/ospf-speaker.md`, `docs/isis-speaker.md`, `docs/eigrp-speaker.md` · `scripts/edge_egress_proxy.py` (workstation tunnel) · `tests/catalyst_edge/`.

Questions, fixes and real-gear reports are welcome: open an issue and tag the spec number (9000).

## Who does the work (members, never the Border)

Every CVE, PSIRT, NetBox and pyATS call is made by the real RISK member that dialed in to the Border over pinned NCFED (iN2N),
delegated by the Border. The dashboard endpoints (`/edge/api/member/<name>/<action>`, `/edge/api/tests`) only ask: the app opens the
warmer's private socket (`op: delegate`), the warmer wakes the member if cold, the Border's router (`POST /n2n/route`) hands it the
request, the warmer polls the task and the member's answer is relayed unchanged (`pending: true` / HTTP 202 while it is waking or
working; `ok: false` with `stage`, `code` and the Border's reason otherwise). The Border and the Edge app hold no member credential
and make no call to NVD, Cisco, NetBox or the switch for member work; pyATS AEtest runs in the pyATS member.

Member credentials live in `<data>/secrets/<member>.env` (0600) and the member's own `.env`. For a volume that still has them in
`edge.env`: `risk_init.py migrate-secrets`, then delete the printed names from `edge.env`.

## The Model card (which LLM answers, and changing it)

The dashboard's **Model** card lists the LLM behind the Border and each member (provider, model id, where the setting comes from, live
state, last known call) and holds the **Model path** (reverse tunnel and egress allow-list) as a sub-section. Everything read-only comes
from files on the box: `<data>/model-settings.json` (set from the card), `edge.env` `NETCLAW_EDGE_MODEL` / `NETCLAW_MEMBER_MODEL`, and
what the supervisor last staged in `<data>/border/openclaw.json`, `<data>/members/<m>/openclaw.json` and `N2N_MEMBER_MODEL` in the member
`.env` (only that key is read). A row says "pending restart" when the staged value differs from the configured one.
"Last known call" is the last connection test (and a member's last run); the page does not see every model call.

**Changing it is destructive** (it changes what answers every question, can break the Border chat and all members, and is billed to the
provider key), so it is approver-only (switch privilege 15) and uses the change workflow's rules: propose, approve (elevated), apply with a
typed confirmation of the exact new model string, one change in flight, every view and step audited with actor and session, and in
production the change-request hook must approve the exact change hash. The previous settings (and key) are kept, so **Roll back** is one
click. Models are chosen from a provider list plus a strictly validated model id; a provider whose API host is not on the container's
`NETCLAW_EDGE_EGRESS_ALLOW` is shown disabled. **The app never widens egress**: the owner must add the host on the workstation
(`edge_egress_proxy.py --allow-host`) and in `edge.env`. **Test connection** makes one tiny call through the tunnel before apply.

API keys are write-only: stored in `<data>/secrets/model.env` (0600, directory 0700), never shown, logged, audited or returned (only
"set" and the last four characters). Apply restarts the RISK supervisor (Border agent, Border mesh, warmer, members) only when this app
owns it and the installed supervisor reads `model-settings.json`; otherwise the card says "saved, not applied" and prints the owner
command (`python3 scripts/catalyst_edge.py restart`). Routes: `GET /edge/api/model`, `POST /edge/api/model/{propose,approve,apply,rollback,test}`
(JSON body and an `X-Edge-Action: model` header required).
