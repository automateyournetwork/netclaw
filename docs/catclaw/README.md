<p align="center">
  <img src="images/catclaw-hero.webp" alt="CatClaw: NetClaw on a Catalyst 9300" width="720">
</p>

<h1 align="center">CatClaw: NetClaw on a Catalyst 9300</h1>

<p align="center"><strong>An AI agent that lives inside the switch.</strong><br>
<a href="https://automateyournetwork.com/netclaw/catclaw/">Read the story</a> · 
Status: <em>NetClaw 2.2.</em> Lab mode on the Cisco DevNet Catalyst 9300 sandbox; install it on your own C9300 too.</p>

> **Read this first.** CatClaw (the NetClaw **Edge Border**) ships with **NetClaw 2.2** (source release `v2.21.0`). It has been run on
> one platform: a **C9300-48T on IOS XE 26.02.01** (the Cisco DevNet always-on sandbox) in **lab mode**. It is **not yet qualified for
> production**: that is a statement of status, not of purpose. The safety model below (approval-gated changes, privilege checks, a
> change-request hook, read-only defaults) is built for real networks. *Survives a reload* is **not** claimed. The clients that talk to it:
> The VS Code extension 2.1.0 is on the Marketplace as a pre-release. The 2.2.0 versions of the extension and of NetClaw Mobile are in the source and are not published yet.

In 2024 we put a **model** on a Catalyst 9300: a small LLM in the IOS XE Guest Shell, triggered by EEM, writing summaries to syslog. CatClaw is the
next step: we bring the **agent**. A NetClaw Border runs on the switch itself as an IOx app (`netclaw_edge`). It listens to the switch's own
syslog, traps, NetFlow and telemetry, speaks BGP, OSPF and IS-IS to its neighbours, serves a dashboard behind the switch's own accounts, explains
every verdict in plain words, and can change the device only through a propose / approve / apply / verify / roll-back workflow. Small read-only
**members** (CVE, Cisco PSIRT, NetBox, a lean pyATS) do the checks one at a time inside the switch's 2 GB app pool, and the whole thing
**federates (NCFED)** with your other claws, so capabilities such as an Itential claw or Jev can live elsewhere and be used from the switch.

Why? A network engineer's most trusted source of truth about a switch is the switch. If the agent that watches it, explains it and (with your
approval) fixes it sits *on* the box, it sees what the box sees, the moment it sees it, and answers to the box's own login.

> **Watch it first:** the full CatClaw 2.2 series is on YouTube, in order, with every episode linked in [VIDEOS.md](VIDEOS.md). Want one command? Run `scripts/catclaw-install.sh` (sandbox or your own switch, menu-driven; the FRR lab router is optional).

---

## Contents

1. [What you get](#1-what-you-get)
2. [Architecture](#2-architecture)
3. [Use the Cisco DevNet Catalyst 9300 sandbox (step by step)](#3-use-the-cisco-devnet-catalyst-9300-sandbox-step-by-step)
4. [Quick start](#4-quick-start)
5. [The dashboard tour](#5-the-dashboard-tour)
6. [Members and memory](#6-members-and-memory)
7. [VS Code and Mobile](#7-vs-code-and-mobile)
8. [Safety model](#8-safety-model)
9. [Things to try](#9-things-to-try)
10. [The reference configuration](#10-the-reference-configuration)
11. [Troubleshooting](#11-troubleshooting)
12. [Honest limits and roadmap](#12-honest-limits-and-roadmap)
13. [To confirm](#13-to-confirm)
14. [Contributing, links, specs and licence](#14-contributing-links-specs-and-licence)

---

## 1. What you get

Status words: **Verified live** = ran on a real C9300 sandbox. **Built, tested offline** = unit tests and fakes, never seen on the switch.
**Open** = not done. The authoritative per-item table is in [NETCLAW-ON-CATALYST.md](../NETCLAW-ON-CATALYST.md#roadmap-and-outstanding) and
[`specs/9000-edge-border-c9300/verification.md`](../../specs/9000-edge-border-c9300/verification.md); this table is a summary.

| Capability | What it does | Status |
|---|---|---|
| **Edge Border on the switch** | IOx app `netclaw_edge`: listens for syslog, SNMP traps, NetFlow, telemetry (RESTCONF polling, gNMI where it works) and serves HTTPS on port 8443 | Verified live (two C9300 sandboxes) |
| **Switch sign-in** | The dashboard signs you in with the **switch's own account** (privilege 15 = approver, 1 to 14 = read-only, 0 = refused). TACACS+/RADIUS are the production path | Local accounts verified live; TACACS+/RADIUS built, tested against fakes only ([hardening](../EDGE-HARDENING.md)) |
| **`/edge` dashboard** | One card per area (routing, CDP, NetFlow, QoS, queues, Layer 2, cables and power, control plane, identity, trends, time, Border container, more; see [section 5](#5-the-dashboard-tour)) | Base cards verified live; many extension cards built and tested offline |
| **Why? on every card** and **Ask NetClaw** | Every card explains its colour in plain words with the real evidence; a box lets you ask a question about that card | Built, tested offline; Ask needs a live model |
| **Timeline** ("What changed?") | One list merged from syslog and traps, the change audit, verdict transitions, routing changes and gateway wake/sleep, grouped into episodes | Built, tested offline |
| **CatClaw health colour** | One red / yellow / green verdict with a one-sentence reason, also advertised to federated peers | Built, tested offline |
| **Live telemetry `/edge/viz`** | Three.js and canvas views: switch faceplate, flow river, topology, QoS meters, spanning-tree tree and more | `/edge/viz` served and `source: gnmi` confirmed live; individual panels built, tested offline |
| **Chat `/chat`** (and `/chat/canvas`) | Talk to the Border agent; the chat wakes a sleeping gateway first | Built; the real Canvas bundle served from the box |
| **Change workflow** | Propose, approve, apply (candidate datastore + confirmed commit), verify, auto-roll-back, hash-chained audit | Verified live (propose, approve, apply, verify and roll back all ran on the sandbox switch; filmed) |
| **Members** | CVE (NVD + CISA KEV), Cisco PSIRT, NetBox (switch wins), lean pyATS, each cold/warm/hot | Installed and answering on the sandbox; NetBox push/pull ran against a real NetBox on 26 Dec 2026 (pushed 11 differences, then one push and one pull); pyATS checks run live |
| **Cold gateway** | The biggest process sleeps when idle and wakes on the first message | Verified live (about 50 s first message after idle) |
| **Time bridge** | The Border answers SNTP for the switch using time from HTTPS `Date` headers (about 1 s accuracy) | Built; found and fixed a feedback loop live |
| **Federation (NCFED)** | Peer with other claws; use their members and skills when they grant access | Verified live with an Itential claw (chat round trip, read-only) |
| **FRR lab router** (optional second app `frr_lab`) | An independent router on the same private link, so the switch has BGP/OSPF/IS-IS/EIGRP neighbours to watch | Adjacencies were formed by direct CLI in lab runs ([evidence](../../specs/9000-edge-border-c9300/PROTOCOL-EVIDENCE-BGP-OSPF.md)); the NetClaw speakers themselves are not proven on the switch |
| **VS Code** (Edge profile) | Findings, Problems, Timeline, Cards, Members, `@catclaw` chat, status bar, embedded pages | 2.1.0 is on the Marketplace as a pre-release; 2.2.0 is in the source, not published |
| **NetClaw Mobile** (CatClaw area) | QR enrollment gated by the switch login; findings, timeline, cards, members | Built and tested offline; **candidate**, not run on a real phone against a real switch |
| **Reverse tunnel for egress** | The workstation dials the container and carries only allow-listed hosts (model API, NVD, CISA, Cisco PSIRT) | Verified live |

---

## 2. Architecture

```mermaid
flowchart LR
  subgraph WS["Your workstation (on the DevNet VPN)"]
    BR["Browser or phone"]
    VSC["VS Code"]
    TUN["edge_egress_proxy.py<br/>dials the container"]
  end

  subgraph SW["Catalyst 9300 (IOS XE 26.02.01)"]
    direction TB
    FEAT["Syslog, CDP, NetFlow v9,<br/>observe-only QoS, NTP client"]
    subgraph IOX["IOx app-hosting, 2 GB pool"]
      direction TB
      APP["netclaw_edge on AppGigabitEthernet1/0/1<br/>HTTPS 8443: /edge /chat /chat/canvas /edge/viz /healthz"]
      subgraph RISK["Risk on the box"]
        direction LR
        GW["Gateway<br/>cold: sleeps when idle"]
        BD["Border daemon (iN2N)"]
        M1["cve"]
        M2["psirt"]
        M3["netbox"]
        M4["pyats-lite"]
      end
      TB["Time bridge (SNTP)"]
      FRR["frr_lab (optional)<br/>FRR router"]
    end
    FEAT -- "private /29, VLAN 3999<br/>172.31.254.0/29" --> APP
    APP --- RISK
    TB -- "ntp server on the private link" --> FEAT
    FRR -- "BGP OSPF IS-IS EIGRP<br/>same /29" --- FEAT
  end

  subgraph PEERS["Other claws"]
    ITC["Itential claw"]
    JEV["Jev (Science Officer)"]
  end

  BR -- "HTTPS, switch login" --> APP
  VSC -- "HTTPS, switch login" --> APP
  TUN == "WSS /tunnel, mutual HMAC" ==> APP
  TUN -- "allow-listed hosts only" --> NET["Model API, NVD, CISA, Cisco PSIRT"]
  APP <-- "NCFED: pinned, certificates, grants, audit" --> ITC
  ITC --- JEV
```

How to read it:

- **The switch** runs Application Hosting (IOx). The app `netclaw_edge` attaches to the management network and, through
  `AppGigabitEthernet1/0/1`, to a **private /29 on VLAN 3999** (`172.31.254.0/29`: switch `.1`, Border `.2`, optional FRR `.3`). Syslog, NetFlow,
  the time bridge and routing peering all use that private link, because the container cannot reach the switch's own management IP and the
  platform refuses the management VRF as a flow-exporter source or destination.
- **The Border and its members.** The Border runs a daemon (iN2N). **Members** dial it and do the work: `cve`, `psirt`, `netbox`, `pyats`.
  The Border and the dashboard never call NVD, Cisco, NetBox or the switch for member work themselves. Members start **cold** (on demand),
  can be **warm** or **hot**, and run **one at a time** because of the memory budget ([section 6](#6-members-and-memory)).
- **The cold gateway.** The OpenClaw gateway is the biggest single process. It sleeps when idle, frees about 1 GB, and wakes on the first chat message.
- **The reverse tunnel.** The lab switch has no internet and cannot connect back to your VPN address. The one direction that works is
  workstation to container, so `scripts/edge_egress_proxy.py` on your workstation dials the container and carries only allow-listed hosts.
  The container never dials out. On a switch that can reach the internet or a proxy you do not need it
  ([host networking guide](../EDGE-HOST-NETWORKING.md)).
- **NCFED.** The Border federates with other claws (certificate-pinned, grants, audit trail). Nothing new is opened on the switch for this.

---

## 3. Use the Cisco DevNet Catalyst 9300 sandbox (step by step)

This is the path we have actually used. You do not need your own Catalyst 9300 to try CatClaw: Cisco DevNet offers a hosted one.

### 3.1 What the sandbox is

The DevNet Catalyst 9300 sandbox is a **shared, Cisco-managed lab switch** you reach over a VPN. Ours was a **C9300-48T running IOS XE 26.02.01**,
with the management address on a private network (the switch and the app share one /24; your reservation shows its own values: always use the ones DevNet gives you). It is a *lab*: other people may use the same device, Cisco manages its
security policy, and it can be reset.

> **Check you got the right switch.** Sometimes a sandbox hands out a Catalyst **9200** stack, which **cannot host apps**. CatClaw needs a
> **C9300** with **IOx**, an **SSD** and `AppGigabitEthernet1/0/1`. The installer's preflight checks `show inventory` for a C9300 and refuses otherwise.
> Details: [NETCLAW-ON-CATALYST.md](../NETCLAW-ON-CATALYST.md#what-you-need).

### 3.2 Reserve it

1. Sign in to the Cisco DevNet Sandbox catalogue and find the **Catalyst 9300** sandbox (the always-on or the reservable one, whichever is on offer).
2. Reserve it (or open the always-on one) and wait for the confirmation. DevNet shows the VPN details and the switch credentials for **your** session.
3. Write down, privately: the VPN address and login, the switch address, and the switch username and password.

*We could not confirm the exact catalogue wording or reservation lengths from this repository; follow the DevNet page.* See [To confirm](#13-to-confirm).

### 3.3 Connect the VPN (your workstation, and your phone if you use Mobile)

The switch is on a private network, so **everything you do goes over the DevNet VPN** (Cisco Secure Client / AnyConnect):

- Your **workstation** needs it to reach the switch (SSH, SCP, RESTCONF) and the app's `https://<app-ip>:8443`.
- Your **phone needs the VPN too**, if you want NetClaw Mobile to reach the Border: the enrollment socket and the Edge origin must be reachable
  from the phone ([Mobile guide, honest limits](../EDGE-MOBILE.md#honest-limits)).
- The reverse tunnel's direction is workstation to container *over the VPN*, so the workstation must stay connected while the model and CVE
  traffic flow.

### 3.4 Find the address and the credentials

Put these in a **git-ignored `.env` with mode 0600** in the repository root (the installer refuses a group- or world-readable `.env`). **Names only here; never commit values:**

| `.env` key | What it is |
|---|---|
| `C9K_HOST` | the switch's management address from your reservation |
| `C9K_USERNAME`, `C9K_PASSWORD` | the switch account DevNet gave you (privilege 15) |
| `C9K_TUNNEL_SECRET` | a random string of 32+ characters you generate; shared by the tunnel's two ends |
| `ANTHROPIC_API_KEY` | the model key the Border and members use |
| `C9K_APP_IP` | optional: the app's address on the management network (the scripts default to `10.10.20.182`) |
| `C9K_STORAGE` | optional: the SSD's file-system name if auto-detection is wrong |
| `NVD_API_KEY` | optional: without one NVD limits the CVE member to 5 requests per 30 s |
| `CISCO_PSIRT_OPENVULN_API_KEY`, `CISCO_PSIRT_OPENVULN_CLIENT_SECRET` | optional: needed for the PSIRT member |
| `NETBOX_URL`, `NETBOX_TOKEN` | optional: needed for the NetBox member |
| `JEV_API_KEY` | optional: only if you use the Jev Science Officer member |

Never put credentials in the switch configuration, in a URL, or in a chat. `.env` is read by the scripts and delivered to the app through the
encrypted SSH session as a private file (`edge.env`), not via the running config.

### 3.5 What the sandbox already has

From our preflight ([reference config, section 0](../../deploy/catalyst-edge/parent-switch-reference.cfg)): NETCONF (830), RESTCONF, HTTPS
(`ip http secure-server`), SSH v2 and a local privilege-15 user. **IOx was initially off** and is enabled by the installer; the SSD (about 101 GB
free in our run) holds the images and the app's persistent disk. IOx's quota is small and shared (about 25% CPU and 2048 MB of RAM in total).

### 3.6 The sandbox's managed security policy (what it refuses)

The sandbox enforces a managed policy. These are the refusals we hit, and what we do instead:

| The sandbox refuses | What we do |
|---|---|
| **SNMPv2c** | Link events arrive by **syslog** and **RESTCONF polling**; SNMPv3 authPriv traps are an opt-in block |
| **HTTP / TFTP / FTP file copy** to the switch (`copy http://...` is rejected: "use SFTP/HTTPS/SCP") | The image is pushed over **SCP** (`ip scp server enable`); one transfer per SSH connection |
| **Management VRF or `Gi0/0`** as a Flexible NetFlow exporter destination or source | NetFlow is exported over the **private /29 on VLAN 3999** |

### 3.7 Storage and the app's disk

The app's image tarball and persistent data live on the switch's **SSD** (the USB flash file system; its name is `usbflash0:` or `usbflash1:`
depending on the unit, and the installer detects it). The Border gets a persistent volume at `/var/lib/netclaw` (the `run-opts 1` data mount;
never replace that line if you add DNS or proxy `run-opts`). Python venvs, Node, OpenClaw and the members' homes are installed there through the
tunnel, **not baked into the image**, and they survive an app restart. The image push is slow over the VPN (about 140 KB/s measured, roughly 9 to
15 minutes).

### 3.8 If the sandbox resets your configuration (reload honesty)

Sandboxes get reset. In our one deliberate lab reload, the switch did not answer for about 7.5 hours and came back with its startup
configuration reset to the sandbox default (no `iox`, no app definition) while the SSD kept the image tars and the app's data. The reset was the
sandbox's doing, not the app's, so **we do not claim that CatClaw survives a reload**, and we advise **not reloading a DevNet sandbox**. After a
reset you replay the install; the data on the SSD usually survives, so the rebuild is much faster
(`write memory` saved the app definition after we rebuilt).

### 3.9 Lab-mode rules

- **NetClaw never issues `reload`, `write erase` or `format`.** The Border's agent and change engine refuse them.
  (One owner-run, lab-only script, `scripts/catalyst-edge/catalyst_edge_reload.py`, exists for the reload test; it refuses outside lab mode and needs an explicit approval flag. You do not need it.)
- Only touch what you installed: `netclaw_edge` (and optionally `frr_lab`). Leave other apps on the switch alone.
- Lab mode (`NETCLAW_EDGE_MODE=lab`) allows approved, audited writes. It is for the sandbox only.
- Do one `app-hosting` operation at a time and wait for it to return. If IOx stops answering for a few minutes, stop and wait instead of queueing more commands.

---

## 4. Quick start

Prerequisites on your workstation: **Python 3.12** with `paramiko scp websockets pygnmi httpx`, **Docker** (to build the image, linux/amd64, about
170 MB), `lego` only if you want a real certificate, and the `.env` from [3.4](#34-find-the-address-and-the-credentials).

```bash
git clone https://github.com/automateyournetwork/netclaw.git
cd netclaw
git checkout v2.21.0                     # NetClaw 2.2 (CatClaw Edge Border); main also has it
chmod 600 .env                           # create .env first (section 3.4); the scripts refuse a looser mode
```

> **Easiest path:** `scripts/catclaw-install.sh` walks you through everything below (sandbox or your own switch, hidden password prompts, optional FRR).
> Expect about **40 minutes** the first time: image push 9 to 15 minutes over a VPN, the Risk phase about 25 minutes; keep the VPN connected.

> **Two kinds of restart.** A *process* restart (what a code update does) does **not** re-read `edge.env`. After you change a setting in `.env`, run
> `python3 scripts/catalyst_edge.py settings`, then a **full app stop and start** (`python3 scripts/catalyst_edge.py restart`). After any restart you sign
> in again, measured on 27 December 2026 from the stop command: the page and the tunnel are back after about 3 minutes, Slack after about 3 minutes 15 seconds, and the page reports *ready* after about 4 minutes 30 seconds.

### 4.1 Build the image

```bash
deploy/catalyst-edge/build.sh            # writes a docker-archive tarball for `app-hosting install` (it never copies .env)
deploy/frr-lab/build.sh                  # optional: the FRR lab router image
```

### 4.2 Look before you touch (read-only)

```bash
python3 scripts/catalyst_edge.py preflight   # read-only: C9300? IOx? free SSD and DRAM? AAA?
python3 scripts/catalyst_edge.py manifest    # prints every config line the installer would apply, with its removal
python3 scripts/catalyst_edge_rebuild.py --dry-run   # prints the phases, touches nothing
```

### 4.3 The one-command, gated, resumable install

```bash
python3 scripts/catalyst_edge_rebuild.py                    # run every phase; stops at the first failed gate
python3 scripts/catalyst_edge_rebuild.py --from tunnel      # resume from a phase
python3 scripts/catalyst_edge_rebuild.py --only verify      # run one phase
```

The thirteen phases, in order (each ends with a check; a failure stops the run):

| # | Phase | What it does |
|---|---|---|
| 1 | `preflight` | proves it is a **C9300** (a C9200 cannot host apps) and that AppGig exists |
| 2 | `pki` | only if RESTCONF is broken: gives HTTPS its own self-signed trustpoint. A working HTTPS server is never touched |
| 3 | `base` | switch prerequisites (for example `iox`, SCP); app signature verification is only disabled when `NETCLAW_ALLOW_UNSIGNED=1` |
| 4 | `image` | pushes the image to the SSD over SCP (about 9 minutes) |
| 5 | `install` | `app-hosting install / activate / start` and the manifest |
| 6 | `settings` | delivers the private `edge.env` (egress allow-list included); credentials never touch the running config |
| 7 | `arp` | `clear arp-cache vrf Mgmt-vrf <app-ip>`: the app gets a new MAC after every restart |
| 8 | `tunnel` | starts the workstation end of the reverse tunnel |
| 9 | `health` | waits for `/healthz`: Border answers, syslog and RESTCONF feeds ok, egress up |
| 10 | `gnmi` | gNMI on a self-signed RSA trustpoint shared with HTTPS, verifying SSH and RESTCONF after every step |
| 11 | `risk` | installs the Risk runtimes on the persistent disk (about 25 minutes) and provisions the Border and members |
| 12 | `narrow` | drops the package hosts from the egress allow-list at both ends |
| 13 | `verify` | smoke test, **including** the members: each must answer a routed request |

Lessons the script has built in: PKI first, then re-verify SSH from a **fresh** connection after every crypto change; HTTPS keeps its own
self-signed trustpoint and is never re-pointed; the PKCS12 file is deleted in the same step. They exist because one run of ours left the
switch unable to complete SSH or HTTPS handshakes after a certificate import. Details: [hard-won lessons](../NETCLAW-ON-CATALYST.md#hard-won-lessons-so-you-do-not-repeat-them).

### The kit (phase 11, `risk`)

Phase 11 delivers five files to the Border: the Risk source (`risk-src.tgz`), the HUD (`hud-src.tgz`), `risk_bootstrap.py`, `risk_init.py` and `ps-shim`. They live in the folder
named by `NETCLAW_KIT` (default `~/.local/share/netclaw/catclaw-kit`). **If that folder is empty the installer builds it for you** with `python3 scripts/catalyst-edge/catclaw_kit.py`:
it packs the tracked files of this checkout (so no `.env`, keys or local state), includes the local `pyats-lite-mcp` server and fetches three upstream MCP servers by full commit id (mcp-nvd, netbox-mcp-server, subnet-calculator-mcp),
builds the HUD (Node 22+; `--no-hud` skips it) and writes `SHA256SUMS` and `manifest.json` (which repository commit it came from). Run it yourself first if you want to look at the result.

<details>
<summary><strong>Prefer to do it by hand? The installer's individual commands</strong></summary>

`scripts/catalyst_edge.py` takes: `preflight`, `install`, `status`, `remove`, `manifest`, `settings`, `restart`, `upgrade`, `cert`, `overlay`, `put`
(plus `--with-snmpv3` for the opt-in SNMPv3 trap block). Every device change is an entry in a manifest with its removal, and `remove` undoes it in reverse.

```bash
python3 scripts/catalyst_edge.py install        # app-hosting install/activate/start + manifest
python3 scripts/catalyst_edge.py settings       # deliver the private edge.env
python3 scripts/catalyst_edge.py status
python3 scripts/catalyst_edge.py restart        # restart the app (then fix ARP and restart the tunnel)
```

Start the workstation end of the tunnel yourself (the rebuild's `tunnel` phase does this for you; the two `slack.com` lines are only needed if you use [Slack](../EDGE-SLACK.md)):

```bash
python3 scripts/edge_egress_proxy.py \
  --allow-host api.anthropic.com --allow-host services.nvd.nist.gov --allow-host www.cisa.gov \
  --allow-host apix.cisco.com --allow-host id.cisco.com \
  --allow-host slack.com --allow-host '*.slack.com' \
  --route netbox.local=127.0.0.1:8000
```

Key `catalyst_edge_rebuild.py` phases can also be run alone, for example after any app restart:

```bash
python3 scripts/catalyst_edge_rebuild.py --only arp
python3 scripts/catalyst_edge_rebuild.py --only tunnel
```

</details>

### 4.4 Health check and first sign-in

```bash
curl -k https://<app-ip>:8443/healthz       # {"ok": true, "feeds": {...}, "egress": "up", ...}
```

(`-k` because a fresh Border serves a self-signed certificate; see the [reference](#10-the-reference-configuration) and the `cert` command for a real one.)
While the app is starting, `/healthz` answers `{"ok": false, "phase": "starting"}` and a browser sees a "NetClaw is starting" page that opens
your page by itself when ready (the app answers at once and builds in the background).

Open the dashboard and **sign in with the switch login** (the Border checks it against the switch; privilege 15 is the approver role):

| URL | What it is |
|---|---|
| `https://<app-ip>:8443/edge` | the dashboard |
| `https://<app-ip>:8443/chat` | chat with the Border agent |
| `https://<app-ip>:8443/chat/canvas` | the NetClaw Canvas view of the chat |
| `https://<app-ip>:8443/edge/viz` | the live telemetry visuals |

> **Warning: these URLs are not public and must not be.** Everything sits behind the switch sign-in, but treat the address as private. Do not
> expose port 8443 to the internet, and never paste a URL, cookie or token into a chat or a ticket.

---

## 5. The dashboard tour

Open `/edge`. Every card is **read-only** and reads only fixed `show` commands, RESTCONF or the Border's own stores. Two things to know about the
screen first:

- **The boot screen and the settling strip.** While the app starts you see a loading page with a timer and a checklist. After it answers, a
  strip lists what has settled (listeners and feeds, switch connection, cards, routing, members, CatClaw health, timeline). `warming` becomes
  `ready` and **latches**, so a later hiccup does not re-open the strip; after a grace period (default 300 s) anything still not ok shows as `degraded`
  with a plain-words list.
- **Why? on every card.** Each card has a **Why?** button. It shows the verdict, the reason in plain words, the checks with their real values,
  the commands that produced them and what would change the verdict. The CatClaw colour is never recomputed there. **Ask NetClaw** on a card lets you ask a question about it (needs the model).

| Card family | One honest sentence |
|---|---|
| **CatClaw health** | One red / yellow / green colour: any critical check is red, any warning is yellow, a claw that has told us nothing is never green. |
| **Routing: BGP, OSPF, IS-IS, EIGRP, LLDP** (Protocols card) | A section appears for each protocol configured on the switch, parsed from fixed `show` commands; unconfigured protocols say so instead of inventing neighbours. |
| **VRF** | Per-VRF interfaces, OSPF neighbours and route counts; fixtures-tested, **not yet run on a live switch**. |
| **CDP** | The switch's neighbours (FRR cannot speak CDP, so it never appears here). |
| **NetFlow** | What the on-Border collector has aggregated: flows per minute, top talkers, protocol/port and DSCP mix. |
| **Quality of service** | The observe-only `NC-OBSERVE` policy counts EF, AF and default traffic per class with drop percentages; it takes no action. |
| **Hardware queue statistics** | Per-port, per-queue enqueued and dropped traffic from the forwarding ASIC, even with no QoS policy (queue counters on 26.02 are bytes, and the card says so). |
| **Layer 2 stability** | Err-disabled ports with the reason, MAC flaps, spanning-tree topology and root changes, storm-control hits, port-security violations. |
| **Spanning tree and STP tree** | Mode, root per VLAN, port roles and states; the tree card is *one switch's view*, and what it cannot see it draws as "unseen". |
| **Cables, optics and power** (Layer 1) | Optics light and temperature against thresholds, ports with CRC/input errors, PoE budget and per-port draw. On a switch without transceivers or PoE loads it says "none": that is the right answer, not a fault. |
| **Diagnostics** | Ping / traceroute / lookup with a history, TDR cable-test *proposals*, optics with a low-light warning, ports ranked by errors. |
| **Control plane** | CoPP drops by class, which packet types are punted to the CPU, and how full the ACL and forwarding tables are. |
| **Identity: logins, certificates, licence** | AAA/TACACS+/RADIUS reachability, SSH version and weak algorithms, certificate expiry (flagged under 30 days), smart-licence state. |
| **Hardware** | Flash usage, power supplies, fans, temperatures, stack members. |
| **Trends** | Sparklines of CPU, memory, temperature and the busiest interfaces with an "unusual for this hour" flag, or *learning* for the first day. |
| **Time and NTP** (and the time bridge) | The switch clock, NTP state and servers, the Border's clock against the switch's, and the bridge's offset, last sync and requests served. |
| **Border container** (IOx app health) | The Border itself as a card: `show app-hosting` detail and utilization, platform resources, with one colour. |
| **Feeds, monitors and decoded traps** | Syslog, SNMP-trap, NetFlow, telemetry and RESTCONF feed status, telemetry subscriptions and decoded SNMP traps. |
| **Model** | Which LLM answers for the Border and each member; changing it is approver-only and goes through the change rules ([details](../NETCLAW-ON-CATALYST.md#the-model-card-which-llm-answers-and-changing-it)). |
| **Tokenomics** | LLM usage from the gateway and OpenClaw sessions; costs are **estimates**. |
| **Packet capture** | Stored pcaps and a capture *proposal* form (approver applies it); Analyze uses Packet Buddy/tshark. |
| **NetBox** | Compares the live switch with NetBox; **the switch wins** (push switch state to NetBox is the recommended direction). Nothing is ever deleted from NetBox. |
| **CVE, PSIRT, built-in tests, security posture** | Member-backed vulnerability checks for the running IOS XE version and on-demand health and AEtest security tests. |
| **Members and Jev** | The members' state (cold/warm/hot) and the decision-only Jev card. |
| **Timeline** | "What changed?": episodes such as *Gi1/0/3 went down, then OSPF lost a neighbour, 40 s later CPU rose to 71%*, each with evidence. |

### Live telemetry: `/edge/viz`

Same sign-in, **GET-only** (no state change anywhere). A single sampler serves every viewer and stops polling the switch after a few minutes with nobody watching.

| Visual | What it shows |
|---|---|
| **Faceplate** | A 3D switch faceplate: per-port towers (height = measured rate, colour = utilisation), a red pulsing ring for errors; overlays for spanning-tree roles or neighbour names. |
| **Flow river** | A Sankey of NetFlow: sources on the left, destinations on the right, width = bytes, colour = service class. |
| **Topology** | The switch in the centre with CDP/LLDP and routing neighbours, FRR and the Border; link style and thickness show state and traffic. |
| **QoS meters** | Live per-class bars, class share over five minutes, drop-heat tiles, a DSCP donut, hardware-queue gauges. |
| **Ribbons, pulses, tanks** | CPU, memory and temperature history as 3D ribbons on a real time axis; syslog/trap pulses by severity; memory against the container budget. |
| **STP tree** | The spanning-tree tree for one VLAN (root on top, you are here, every port out to its neighbour). Only what this one switch can see. |
| **Federation** | This Border and its peers. |

Every panel says "no data" with the reason when its source is silent, and nothing is simulated.

---

## 6. Members and memory

Members are small agents with one job and read-only tools. The Border routes a request to a member, the member answers, the Border relays it.
Full guide: [EDGE-MEMBERS.md](../EDGE-MEMBERS.md).

**The budget.** IOx gives the whole app about **2 GB**; the Border is given **1888 MB**. Measured on a C9300: the gateway and its workers use 600
to 870 MB while awake, one member's turn about 600 to 700 MB, and the protocol speakers, Edge app, MCP server and BGP daemon together about 450 to 500 MB.

| Rule | Effect |
|---|---|
| **One member at a time** (`NETCLAW_MEMBER_MAX=1`) | Others **wait for room**; they are not refused |
| **Admission needs room** (about 600 MB free plus a 10% margin) | Otherwise the check shows `member could not be woken: insufficient_memory` and is retried every 5 minutes |
| **Members shrink themselves** | `MALLOC_ARENA_MAX=2` and a Node heap cap (default 448 MB) |
| **Cold** (the default for core members) | Started for a check or request, stopped after about 10 idle minutes |
| **Warm** | Started on first use, kept until evicted or idle for an hour |
| **Hot** | Started at once and kept |
| **Gateway cold by default** (`NETCLAW_GATEWAY_MODE=cold`) | Wakes on the first message (about **50 s longer** the first time after idle; measured 46 s to start), sleeps after 5 idle minutes with a warning and a **Stay awake** button at 4. `hot` keeps it always on |

Scheduled checks (CVE and PSIRT every 6 hours, NetBox drift, pyATS health and security) wake the member they need, run one turn and let it sleep.

**Shared memory.** The Border and the members share **one memory**: the NetClaw Memory MCP in SQLite-only mode (facts, decisions, links; no embeddings, no
model download, no torch). Semantic search over past sessions is off in this mode. **Never store secrets in it.**

**The core members.**

| Member | What it does | Needs |
|---|---|---|
| `cve` | CVEs for the switch's IOS XE version from NVD (plus CISA known-exploited) | egress to `services.nvd.nist.gov`; `NVD_API_KEY` optional |
| `psirt` | Cisco PSIRT advisories with first-fixed releases | Cisco API credentials |
| `netbox` | reads NetBox and reports drift against the live switch | NetBox URL and token |
| `pyats` | lean, read-only live checks and AEtest security tests (pyATS core + AEtest + unicon) | the switch's credentials |

A member that is not enrolled shows a calm "Needs a member" state, not a failure. Member credentials live only in `<data>/secrets/<member>.env` (0600).

**Jev and remote members over NCFED.** You do not have to run everything on the switch. A federated Border can offer its own members and skills, and this
Border uses them when the peer **grants** access. The worked example is a **Jev Science Officer** member on an Itential claw on your workstation,
used by the Edge for **advisory** change review (decision-only: it cannot execute or approve). Steps: federate the two Borders (the owner approves each
side), run the capability as a member on the peer, grant this Border the skills (read class), then on the Edge open **Members, Remote members via NCFED**: each
capability shows *can use* or *cannot use* with the reason. Nothing new is opened on the switch. A standalone remote member (off by default,
`NETCLAW_REMOTE_MEMBERS=on`, one extra TLS port 5443) is also possible; see [EDGE-MEMBERS.md](../EDGE-MEMBERS.md#standalone-remote-members-opt-in).

---

## 7. VS Code and Mobile

Both clients are **candidates**. The VS Code extension 2.1.0 is on the Marketplace as a pre-release. The 2.2.0 versions of the extension and of NetClaw Mobile are in the source and are not published yet. The client-build release gate stands: nothing is published without the owner's approval.

### 7.1 CatClaw in VS Code (Edge profile)

Status: 2.1.0 is a Marketplace pre-release; 2.2.0 is unpublished. Guide: [EDGE-VSCODE.md](../EDGE-VSCODE.md).

**Connect**

1. **NetClaw: Add connection, Cloud Border**, enter `https://<your-edge-host>:8443` (a bare origin).
2. **NetClaw: Sign in to cloud Border**, choose *Named account*, enter your **switch** username and password (privilege 15 = *Administrator*, anything else = *Operator*). The password goes in one HTTPS request body and never into a URL, a log or the saved profile.
3. The **CatClaw** icon appears in the Activity Bar; run **CatClaw: What can I do here?** for a walkthrough.

**What works** (read-only; everything needs the switch sign-in): status bar colour with its reason (click = Why?), a Findings tree, the Problems
panel (source `CatClaw`), a Timeline tree, Cards (with Why? evidence and Ask NetClaw), Members (cold/warm/hot), Routing neighbours, the `@catclaw`
chat (wakes a sleeping gateway first), the parent-switch reference config and a diff against the running config (secret-bearing lines withheld), and
opening the dashboard, live telemetry, chat, timeline and Mobile enrollment pages **inside VS Code**.

**The loopback embed proxy.** The Edge refuses framing and uses a `SameSite=Strict` cookie, and we did not weaken either. So the extension host runs a tiny proxy bound to `127.0.0.1`
on a random port with a 256-bit path token, and VS Code's built-in Simple Browser shows the pages through it. The Edge cookie stays in memory on the extension-host side,
WebSockets are refused, and the proxy stops when the session ends. The threat model is in the guide.

**Limits.** The change workflow is **not** built into VS Code (use `/edge`, where it stays behind privilege 15 and a confirmation); everything else the ordinary extension offers
answers "not available on an Edge Border". Tested against the real Edge app on loopback and in a real VS Code with a throw-away certificate; **not** verified against a real
switch, a CA-signed certificate, a remote extension host, or with a live model.

### 7.2 NetClaw Mobile (CatClaw mode)

Status: **built and tested offline; not run against a real phone or a real switch.** Guide: [EDGE-MOBILE.md](../EDGE-MOBILE.md). The release process for the app is in
[MOBILE-RELEASE.md](../MOBILE-RELEASE.md); the TestFlight status of a CatClaw-capable build is in [To confirm](#13-to-confirm).

1. An operator signed in to `/edge` with **privilege 15** opens **Mobile** and presses *Create enrollment code*: a QR with a 5-minute countdown, single use, plus a text line for *Enter manually*.
2. In the app: *Scan Border QR Code*. The app shows **Sign in to \<switch\>**: the phone must sign in with the **switch login** before anything is enrolled.
3. The **Border** checks the login against the switch, reads the privilege, pins the phone's device key and discards the password. A wrong login enrolls nothing and does not spend the code.
4. The **CatClaw** area (paw icon) shows the status colour and tabs for Findings, Timeline, Cards, Members, Routing and Time & Border. A red transition posts a local notification while the app runs.

The Border enforces the host login, not the phone, so a modified app or a copied QR cannot skip it. Privilege 15 phones may resolve approvals (behind
biometrics); privilege 1 to 14 are ask-only. **The phone must be able to reach the Border**: over the DevNet VPN, plus a TLS name that verifies (a switch on a
private LAN needs a reachable name; today that means a tunnel through your workstation or a public name).

---

## 8. Safety model

| Topic | How it works |
|---|---|
| **Lab vs production** | `NETCLAW_EDGE_MODE=lab` allows approved, audited writes (the sandbox). `production` **fails writes closed** until an external change-request system approves *that exact change* |
| **Change workflow** | **propose, approve, apply, verify, roll back**: apply uses the NETCLAW candidate datastore with a confirmed commit and auto-rollback; one change in flight; a hash-chained audit log |
| **Privilege 15** | Only privilege 15 is an approver; 1 to 14 is read-only; 0 is refused. Mapped from the switch's own AAA |
| **Change-request hook** | In production, before each apply the Border POSTs the change hash (SHA-256 of the canonical change) to your CR system through the allow-listed egress proxy, HMAC-signed, and applies only on an exact signed `approved` ([hardening](../EDGE-HARDENING.md#3-production-change-request-hook)) |
| **Read-only by default** | Cards use fixed `show` commands; the policy layer allows only plain, optionally filtered `show` commands and refuses chaining and redirection |
| **Forbidden commands** | `reload`, `write erase`, `erase`, `format`, `delete /force`, `boot system`, factory reset: refused by the Border's policy and the installer's own CLI wrapper |
| **Protected targets** | `iox`, `app-hosting`, `aaa`, `username`, `ip http`, `netconf-yang`, `restconf`, VTY lines, crypto keys, `Gi0/0`, `Mgmt-vrf` and Guest Shell need extra protection from the change engine |
| **Members do the work** | The Border and dashboard hold no member credential and make no CVE, PSIRT, NetBox or device call for member work |
| **NetBox** | The switch wins; nothing is ever deleted from NetBox; writes are a hash-checked plan limited to interfaces and IP addresses |
| **Secrets** | Only in `.env` (0600) and the app's private files (`edge.env`, `<data>/secrets/*.env`, 0600); API keys are write-only in the UI; no secret is printed, logged or audited |
| **Egress** | Allow-listed at **both** ends of the tunnel; the Model card never widens it for you |
| **Sign-in** | Switch AAA (local, TACACS+ or RADIUS); rate-limited; fails closed |
| **Unauthenticated URLs** | There are none on the dashboard, but treat the app's address as private and never expose 8443 to the internet |

**Not verified:** the change engine against a production switch, TACACS+/RADIUS with real servers, a real change-request system and a real SNMPv3 sender
(see [What is verified](../EDGE-HARDENING.md#what-is-verified-and-what-is-not)).

---

## 9. Things to try

From [EDGE-PARENT-SWITCH-CONFIG.md](../EDGE-PARENT-SWITCH-CONFIG.md), all read-only unless marked:

1. **Watch a counter move.** `show policy-map interface AppGigabitEthernet1/0/1`, then open the QoS card: the same class counters.
2. **Break a link on purpose in your own lab** (`shutdown` a spare port, then `no shutdown`): the Timeline shows an episode (the interface going down, any routing change, the recovery) and Why? explains the verdict. *(Changes config: only on a lab.)*
3. **See NetFlow arrive.** `show flow exporter NC-EXPORTER statistics` (packets sent) against the NetFlow card (flows per minute).
4. **Skew the clock and fix it.** `show ntp associations`, then compare with the Time and NTP card and its time-bridge block.
5. **Change a DSCP match.** Add `match dscp cs3` to a copy of the class map and watch which class takes the packets. *(Config.)*
6. **Propose the same change through NetClaw instead:** use the change workflow (propose, approve, apply, verify, roll back) and read the audit trail. This is the safe way to do 2 and 5.
7. **Ask the chat** (`/chat`): "What changed in the last hour?", "Where does the switch get its time?", "Is anything wrong at layer 2?"
8. **Turn a feature off** with its REMOVE block, watch the card say so honestly ("CDP is not running"), then put it back.

More, all safe and read-only:

9. **Press Why? on a green card** and read the checks and the commands behind it, then run one of those `show` commands yourself and compare.
10. **Wake and sleep the gateway.** Watch the header go *asleep, waking up, ready*, press **Wake** before you chat, then leave it idle and see the 4-minute "going to sleep" warning and **Stay awake**.
11. **Run a member check on demand** (for example **Check now** on the CVE card) and watch the member wake cold, answer and go back to sleep.
12. **Open `/edge/viz`** while you generate some traffic (a ping from a lab host) and watch the faceplate tower, the flow river and the QoS meters respond.
13. **Ask a federated claw.** If you have a peer (an Itential claw with Jev), open **Members, Remote members via NCFED** and see which of its capabilities you *can use*.

---

## 10. The reference configuration

[`deploy/catalyst-edge/parent-switch-reference.cfg`](../../deploy/catalyst-edge/parent-switch-reference.cfg) is the **whole parent-switch configuration** the Edge Border needs,
section by section, each with a commented **REMOVE** block, with placeholders only (no passwords, no real site addresses). Sections: iox, scp, vtp, the private link,
the app, optional FRR, logging, (SNMPv2c not applied), opt-in SNMPv3, NTP (time bridge), CDP, NetFlow, observe-only QoS, and a note that gNMI is not used by the Border's cards.

- **How it is generated:** `python3 scripts/catalyst-edge/catalyst_edge_refconfig.py` writes it from the installer's own manifest.
  (It writes the file as soon as it runs, so only run it when you mean to regenerate.)
- **How it is drift-tested:** a test (`tests/catalyst_edge/test_refconfig.py`) fails if the file and the manifest ever differ, so what you paste is what the installer applies.
- **How to use it:** paste section by section in global configuration mode, in order, or let `scripts/catalyst_edge_rebuild.py` do it. Nothing in it needs a reload.

What each section lights up in `/edge`: see the table in [EDGE-PARENT-SWITCH-CONFIG.md](../EDGE-PARENT-SWITCH-CONFIG.md#what-each-section-gives-the-border).
DNS and proxy settings for the app, and how to apply a change to a running app: [EDGE-HOST-NETWORKING.md](../EDGE-HOST-NETWORKING.md).
Local peering (BGP, OSPFv2, IS-IS, EIGRP speakers as read-only neighbours on the private link): [EDGE-LOCAL-PEERING.md](../EDGE-LOCAL-PEERING.md).

---

## 11. Troubleshooting

| Symptom | Likely cause and what to do |
|---|---|
| **A member check fails with "Gateway state ownership renewal is overdue … `…/tmp/openclaw-10001/…lock`"** | A member's gateway stopped without releasing its lock, usually because the clock stepped or the app was restarted mid-run. If no `openclaw gateway` process is running, the lock is stale: remove the `*.lock` files under that member's `tmp/openclaw-10001/` directory (check first that no gateway process exists), then run the check again. Cold members start again on demand. |
| **OSPF and IS-IS show a yellow "flapping" warning right after a restart** | Restarting the Border daemon drops and re-forms the adjacencies, and the health check counts that as one state change inside its 10-minute window. Neighbours should show Full/UP; the warning clears by itself after about ten minutes. |
| **A card says "unknown" although the member answered** | The member's reply had no final `VERDICT: pass`, `warn` or `fail` line. The dashboard never turns a missing verdict into "healthy", so it shows "unknown" and keeps the text. Run the check again; the prompts now state the verdict rule and require the line. |
| **"The runner is missing from this workspace" on the pyATS AEtest check** | The member was told a relative path that does not exist in its workspace. The Border now passes the absolute path of `pyats_tests/run.py`. If it still happens, confirm `/var/lib/netclaw/src/deploy/catalyst-edge/pyats_tests/run.py` exists in the container. |
| **My workstation cannot reach the app after a restart** (it answers inside the container but not from your Mac) | The container got a **new MAC** and the lab gateway holds a stale ARP entry. Run `python3 scripts/catalyst_edge_rebuild.py --only arp` (it runs `clear arp-cache vrf Mgmt-vrf <app-ip>`), then `--only tunnel`. If it still fails, make the container send traffic to its gateway first, then clear the entry again |
| **Egress is down** (`/healthz` shows `"egress": "down"`; the dashboard says the model egress tunnel is down; CVE and model calls fail) | The workstation end of the tunnel is not running or not connected. Check the DevNet VPN, then run `python3 scripts/catalyst_edge_rebuild.py --only tunnel` (or start `scripts/edge_egress_proxy.py`). It reconnects by itself; Ctrl-C stops it. Make sure the tunnel's allow-list covers every host in the container's `NETCLAW_EDGE_EGRESS_ALLOW` |
| **VS Code: "did not advertise a verified cloud Border"** | The address is not an Edge, is not a bare `https://host:8443` origin, or the server mode is not what the extension accepts. The message ends with `Failed check: <stage>` naming the check that failed. An Edge that predates the profile answers without `role: "border"` |
| **The first chat message takes about a minute** | The **cold gateway** is waking (about 46 to 50 s measured). The chat and the `/edge` header show *asleep / waking up / ready*; press **Wake** first or **Stay awake** when warned. If you give the switch more memory or run no members, set `NETCLAW_GATEWAY_MODE=hot` |
| **A member says `insufficient_memory`** | Only one member fits next to the gateway. It is retried every 5 minutes; wait, or let the gateway sleep (it frees about 1 GB) |
| **NTP is unsynchronized** | Look at the **Time and NTP** card. Lab networks often block UDP 123, so the switch uses the Border's **time bridge** (`ntp server 172.31.254.2` on the private link, stratum 4, reference id HTTP). It needs egress to have a fresh offset and refuses to serve until it has one. About 1 s accuracy |
| **The sandbox reset my configuration** (no `iox`, no app definition) | The sandbox did it, not the app. The SSD usually keeps the image and the app's data. Re-run `python3 scripts/catalyst_edge_rebuild.py` (it is resumable and re-verifies each phase), then `write memory` yourself on a lab. Do not reload a sandbox |
| **The app's DNS does not resolve** | Expected on a sandbox: names resolve through the egress proxy, so `HTTPS_PROXY` is set in `edge.env`. For direct DNS see [EDGE-HOST-NETWORKING.md](../EDGE-HOST-NETWORKING.md) |
| **`app-hosting upgrade` fails with `No interface has been configured`** | The `app-hosting appid netclaw_edge` block went missing. Re-apply the manifest block, then upgrade. Never uninstall to upgrade (the MAC changes) |
| **IOx stops answering** | One `app-hosting` command at a time. If it does not return for about 3 minutes, stop and wait rather than queueing more |
| **I changed a setting in `.env` and nothing happened** | `edge.env` is read only when the app **container starts**. Run `python3 scripts/catalyst_edge.py settings` and then `python3 scripts/catalyst_edge.py restart` (a full app stop and start, about 8 minutes until every card settles). A process restart or an update does not re-read it |
| **Slack does not answer** | Check, in order: the Slack card on the dashboard (connected?); the bot is invited to the channel (`/invite @CatClaw`); the app has the `app_mentions:read`, `chat:write` scopes (plus `im:history` and the Messages tab for direct messages) and was **reinstalled** after you added a scope; your Slack user id is in `NETCLAW_EDGE_SLACK_USERS`; the tunnel client was started with `--allow-host slack.com --allow-host '*.slack.com'`; and you did a **full** app stop and start after adding the keys. The first answer after idle takes about 1.5 to 2 minutes |
| **A card says "none" or "not running"** | Read it literally: no transceivers, no PoE loads, CDP off, protocol not configured. That is the right answer, not a fault |
| **Baselines and trends say "learning"** | They need about a day of history |
| **My phone cannot reach the Border** | The **phone needs the DevNet VPN too**, and the enrollment socket and the Edge origin must be reachable from it with a TLS name that verifies ([Mobile guide](../EDGE-MOBILE.md#honest-limits)) |
| **"Gateway asleep / waking"** on a federated peer's task | Expected: the peer sees *"I was asleep, waking up now, I will respond shortly"* and then gets the real answer |

---

## 12. Honest limits and roadmap

**Limits**

- **Lab-mode release.** NetClaw 2.2. One platform tested: C9300-48T, IOS XE 26.02.01, DevNet sandbox, lab mode. **Not yet qualified for production.**
- **Survival of a reload is not claimed.** NetClaw never reloads; our one lab reload ended in a sandbox reset.
- **The IOx pool is about 2 GB**, so members take turns and the gateway sleeps. The first message after idle is slow.
- **Accuracy of the time bridge is about one second**: for sane logs and certificates, not sub-second needs. Use real NTP if you can.
- **gNMI** needs a trustpoint dance on IOS XE and was fragile; the Border's cards use RESTCONF polling, with gNMI where it works.
- **Not yet seen on a real switch:** the VRF card, the NetClaw EIGRP speaker as a neighbour (BGP, OSPF and IS-IS neighbours were seen up on the real switch on 27 Dec), TACACS+/RADIUS, the production change-request hook, the SNMPv3 feed, the NetBox push/pull card against a real NetBox.
- **Cisco CX Cloud is not part of the lab Risk** (no CX account on the sandbox); see [CX Cloud in production](../NETCLAW-ON-CATALYST.md#cx-cloud-in-production).
- **Cluster (HA) and protected-mode Borders are not covered** by Mobile host login (refused rather than skipped).
- **The deployment is as private as you keep it.** Do not publish the app's address.

**Roadmap** (only what the project's docs say; none of it is a promise)

| Item | State per the docs |
|---|---|
| **Slack for CatClaw** | Done in 2.2: see [EDGE-SLACK.md](../EDGE-SLACK.md) (direct messages and @mentions, read-only, answers cleaned) |
| **Opt-out peering model** (per-protocol toggles, default on, audited, shown on `/edge`) | Not started |
| **Routing protocols on the switch**: BGP, OSPF, EIGRP, IS-IS, LLDP, VRFs | Replayable lab script `scripts/catalyst-edge/catalyst_edge_routing_lab.py`; lab evidence exists; the Border's own BGP, OSPF and IS-IS speakers were seen as up neighbours on the real switch (27 Dec), EIGRP is open; **VXLAN was dropped** (the IOx kernel has no `vxlan` link type) |
| **NetBox first-time / missing-device handling** | Open (the sync skill is limited to interfaces and IPs) |
| **Tokenomics dashboards and viz** | Open |
| **Push notification when the colour turns red while the Mobile app is closed** | Designed, not built |
| **"Open in VS Code" deep link from the Edge pages** | Designed, not built |
| **VS Code change workflow** | Designed, not built (use `/edge`) |
| **VS Code and Mobile builds** | Candidates; any build needs the owner's approval |
| **Persist config and prove survival across a reload** | Open; lab only, on the owner's explicit instruction |

---

## 13. To confirm

Facts we **could not confirm from this repository** and therefore did not state as fact. If you can, tell us.

- The exact DevNet catalogue name of the sandbox, whether it is always-on or must be reserved, the reservation length, and the current VPN client wording.
- Whether a **TestFlight** build of NetClaw Mobile with the CatClaw area exists. [MOBILE-RELEASE.md](../MOBILE-RELEASE.md) does not mention it (it records 2.0.0 as waiting for review).
- The `name-server0` and `--dns` forms for app DNS are the documented method but **not yet confirmed** on our device ([host networking guide](../EDGE-HOST-NETWORKING.md#reference)).
- `specs/9000-edge-border-c9300/quickstart.md` refers to `scripts/catalyst-edge-install.sh`, which is not in the repository; this page uses `scripts/catalyst_edge.py` and `scripts/catalyst_edge_rebuild.py` instead.
- The Time & Border card ids in the Mobile app are matched by name, and the real ids are unverified ([EDGE-MOBILE.md](../EDGE-MOBILE.md#honest-limits)).

---

## 14. Contributing, links, specs and licence

**Documentation**

- [NETCLAW-ON-CATALYST.md](../NETCLAW-ON-CATALYST.md): hand-off and replication guide, the reverse tunnel, lessons, NetBox sync, the Model card, the roadmap table
- [EDGE-HOST-NETWORKING.md](../EDGE-HOST-NETWORKING.md): DNS, proxy and the path to the Internet
- [EDGE-MEMBERS.md](../EDGE-MEMBERS.md): members, memory, the cold gateway, NCFED, standalone members
- [EDGE-PARENT-SWITCH-CONFIG.md](../EDGE-PARENT-SWITCH-CONFIG.md) and [parent-switch-reference.cfg](../../deploy/catalyst-edge/parent-switch-reference.cfg)
- [EDGE-LOCAL-PEERING.md](../EDGE-LOCAL-PEERING.md): BGP, OSPFv2, IS-IS and EIGRP neighbours on the private link
- [EDGE-HARDENING.md](../EDGE-HARDENING.md): SNMPv3, TACACS+/RADIUS, the production change-request hook
- [EDGE-APP-SIGNING.md](../EDGE-APP-SIGNING.md): app signing
- [EDGE-VSCODE.md](../EDGE-VSCODE.md) and [EDGE-MOBILE.md](../EDGE-MOBILE.md); [MOBILE-RELEASE.md](../MOBILE-RELEASE.md)

**Spec and code**

- Spec **9000**: [`specs/9000-edge-border-c9300/`](../../specs/9000-edge-border-c9300/) (spec, plan, tasks, [verification](../../specs/9000-edge-border-c9300/verification.md), [roadmap](../../specs/9000-edge-border-c9300/ROADMAP.md))
- The Border app: [`mcp-servers/catalyst-edge-mcp/`](../../mcp-servers/catalyst-edge-mcp/); image and Risk installer: [`deploy/catalyst-edge/`](../../deploy/catalyst-edge/); FRR lab app: [`deploy/frr-lab/`](../../deploy/frr-lab/)
- Installer and operations: [`scripts/catalyst_edge.py`](../../scripts/catalyst_edge.py), [`scripts/catalyst_edge_rebuild.py`](../../scripts/catalyst_edge_rebuild.py), [`scripts/edge_egress_proxy.py`](../../scripts/edge_egress_proxy.py)
- Tests: `tests/catalyst_edge/`

**Contributing.** Questions, fixes and real-gear reports are welcome: open an issue and tag the spec number (**9000**). Please never include credentials, addresses of
real sites, or tokens in an issue.

**Licence.** NetClaw is released under the [Apache License 2.0](../../LICENSE).

[Back to the main README](../../README.md#netclaw-on-a-catalyst-9300-edge-border-under-development)
