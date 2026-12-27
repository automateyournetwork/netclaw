# JOHN RECORDINGS SCRIPTS — NetClaw 2.2: CatalystClaw

Suggested words, not a teleprompter: say it your way, keep the **MUST SAY** facts exact. Each take starts with the slate
name spoken aloud ("Slate S02, take one"), a clap, then a two-second pause. Pick-ups are welcome: repeat any sentence.
Status tags: **LIVE** (verified on the real C9300 today), **IN PROGRESS**, **PLANNED**. For PLANNED items, say it is planned.

## 0. Setup

| Item | Setting |
|---|---|
| Background | Desktop `NetClaw-GreenScreen-4K.png` is a flat green image for a display or projector; a real cloth or paper screen is better. Colour: chroma green. Use `NetClaw-GreenScreen-FramingGuide.png` to frame: yellow box = head and shoulders, white box = title safe. |
| Light | Two soft lights at 45 degrees on you, a third lighting the screen evenly (no shadows, no hotspots), a rim light behind you in a warm colour. No green clothing, no glasses glare. Stay 1.5 m in front of the screen. |
| Camera | 4K, 30 fps, locked exposure and white balance, shoot slightly wider than needed. Eye line just above the lens. |
| Audio | Close mic, 48 kHz, peaks under -6 dB. Record **10 seconds of room tone** at the start of the session. Phone on silent. |
| Per take | Slate name aloud, clap, 2 s pause, speak, 2 s pause. Blooper? Say "pickup" and repeat the sentence. |
| Screen recordings | Record separately at 1920x1080, 30 fps, cursor visible, system sounds ON, and say what you click as you click it. |

## 1. Rules for what you say

1. **LAB MODE, not PROD MODE.** The switch is a DevNet sandbox Catalyst 9300. Say it each time you change something.
2. **NetClaw never reloads or erases a device.** The only reload is a separate owner-run script. Say this plainly.
3. **The real device state is the winner.** For NetBox, the switch is the authority; NetBox is corrected to match, or you choose to push intent.
4. **Do not claim "it survives a reload."** The reload test was not completed: after the reload the sandbox came back with its configuration reset to default on its own, so the result is unproven. Say that honestly (clip S02-C).
5. **Nothing leaves without approval:** egress is five hosts only; every change goes through approval and audit with rollback.
6. **No secrets on camera.** Never show `.env`, tokens or the tunnel secret. Blur or crop if they appear.

---

## 2. Headline pieces

### I00 — NetClaw today (5-7 min, standalone) — LIVE

Take list: I00-A hook (20 s), I00-B what it is (60 s), I00-C what changed today (90 s), I00-D what is inside (90 s),
I00-E how you use it (60 s), I00-F the roadmap in one breath (45 s), I00-G call to action (20 s).

**I00-A hook.** "I put an AI agent *inside* a network switch. Not a chatbot looking at a switch. The agent lives in the switch."

**I00-B what it is.** NetClaw is an AI network engineer: skills, MCP tools, memory, a soul, a heartbeat, and it speaks to
other NetClaws. **MUST SAY:** "NetClaw 2.2, CatalystClaw, runs as a container on a real Cisco Catalyst 9300 (C9300-48T, IOS-XE 26.02.01)."

**I00-C what changed today.**
* "In 2024 I ran a *model* on a Catalyst 9300. Now I bring the *agent*."
* It listens to the switch's own syslog, SNMP traps, gNMI streaming telemetry and RESTCONF.
* It can change the switch, with approval, an audit trail and a rollback.
* **MUST SAY:** "It runs inside the switch's app-hosting container: 1792 MB of memory, two vCPUs, within a 25% CPU quota."

**I00-D what is inside.** A **Border** (the front door) plus four **members** that specialize: **CVE**, **PSIRT**, **NetBox**, **pyATS**.
Together they are a **RISK**. "iN2N is how they talk inside the RISK. eN2N, over NCFED, is how my NetClaw talks to your NetClaw."
Clarify: "pyATS here is limited to health and a few tests; it is not the full pyATS toolbox."

**I00-E how you use it.** Four URLs on the switch: the dashboard (`/edge`), chat (`/chat`), the canvas (`/chat/canvas`) and live
telemetry (`/edge/viz`). Sign in with the switch's own accounts.

**I00-F roadmap.** "Next: routing protocols on the switch itself (BGP, OSPF, IS-IS, EIGRP, VXLAN), with a NetClaw twin that peers with
it; then VS Code, a mobile app and Slack. Those are planned, not shipped."

**I00-G call to action.** "Clone the repo, grab a DevNet Catalyst sandbox, and follow the series."

### T00 — Trailer (3-4.5 min) — mixed. Record these as *separate short lines* (each 5-15 s, cinematic delivery, slower, lower)

1. "The network has always had a brain somewhere else." (beat)
2. "This time the brain moves in."
3. "A Catalyst 9300. A container. An agent that watches, listens, and acts."
4. "It hears the logs. It reads the telemetry. It asks before it touches anything."
5. "Four specialists. One border. One RISK."
6. "And when it needs help, it calls another NetClaw."
7. "NetClaw 2.2. CatalystClaw."
8. Closing line, warm and quiet: "Bring the agent to the edge."

Also record: three **reaction beats** with no words (look at the screen, small smile, nod) and one **walk-in** from off-camera.

---

## 3. The series

### S01 — The sandbox, the repo, the credentials (4 min) — LIVE

* **Say:** "Get a DevNet Catalyst 9300 sandbox. The switch is at your reservation address; you sign in with the sandbox account."
* Clone: `git clone https://github.com/automateyournetwork/netclaw` and check out the branch for this spec.
* **MUST SAY:** "Credentials live only in `.env`, mode 0600, git-ignored. They are never in the image, never in the repo, never in logs."
* Names only, never values: `C9K_HOST`, `C9K_USERNAME`, `C9K_PASSWORD`, `C9K_TUNNEL_SECRET`.
* **Clarify:** "A sandbox can be reset by DevNet. It is a lab, not production."
* Show: terminal clone, `.env` with values hidden, the VPN connecting, a ping to the switch.

### S02 — Preparing the parent switch (6 min) — LIVE

* **Say:** "Before the agent, the switch needs a few things enabled."
* Walk through (one line each, show the command): `iox`, SSD as the app working directory, app-hosting on the AppGig trunk (VLAN 3999, a /29: SVI .1, NetClaw .2),
  management network for the container, Guest Shell optional, SSH and RESTCONF reachable, signature verification (sandbox: disabled for our own signed image),
  clock and DNS.
* Clip **S02-B certificates:** "HTTPS and gNMI both need a certificate. On this release we use a self-signed RSA trustpoint that both share."
  **Clarify:** "I tried a real Let's Encrypt certificate for gNMI. Its key type made the SSH server stop completing handshakes and crashed the gNMI process.
  So the Border keeps its real certificate for its own HTTPS, and the switch uses a self-signed one."
  "Gotcha: this switch deletes a self-signed trustpoint nothing is bound to."
* Clip **S02-C honesty on reload:** "I also tried to prove it survives a reload. The sandbox came back with its configuration reset, so I cannot claim that.
  What I can say: after `write memory`, the config is saved; I would run the reload test on a switch I own."
* **MUST SAY:** "NetClaw itself never issues reload, write erase or format."

### S03 — The Catalyst install, phase by phase (6 min) — LIVE

* **Say:** "One resumable script does the install. It stops at the first failed gate and you resume from there."
* The phases, one sentence each: preflight (is it really a C9300), pki, base, image (push the container to the SSD), install (deploy, activate, start),
  settings (private `edge.env`), arp, tunnel, health, gnmi, risk, narrow, verify.
* **Clarify arp and tunnel:** "Each restart gives the container a new MAC address, so we clear the ARP entry and bring up the reverse tunnel."
  "The tunnel is how the container reaches the five hosts it is allowed to talk to."
* **MUST SAY:** "Egress is an allow-list of five hosts: the model API, NVD, CISA, and two Cisco API hosts."
* Show: the script output with every gate going green; `show app-hosting list` = RUNNING.

### S04 — The RISK that ships with it (5 min) — LIVE

* **Say:** "A RISK is a Border plus members. The members are NetClaw instances with one job each."
* **MUST SAY:** "The container has 1792 MB. A model turn can peak near 480 MB, so only one turn runs at a time, and a warmer admits members by memory."
* Show the Members card and the Warmer states (hot, warm, cold).
* **Clarify:** "On-demand buttons run one at a time on purpose: it protects the container from running out of memory."

### S05 — Adding your own members (5 min) — LIVE process, example PLANNED

* **Say:** "Add a member when you want a new specialist, for example a ServiceNow member."
* Process: scope the member's tools (default deny), give it its own credentials file, register it with the Border, check the memory budget.
* **Watch the limits:** "Every member costs memory when it runs. The budget caps how many are hot at once."
* **Clarify:** "The ServiceNow member is an example of the process; it is not built yet."

### S06 — Border features, briefly (5 min) — iN2N LIVE, eN2N IN PROGRESS

* iN2N: members enrol with the Border, keys are pinned, calls are audited.
* eN2N: NCFED, TLS with pinned keys, identities are `as<ASN>-<router-id>`. **MUST SAY:** "This Border is `as65010-10.10.20.182`. My other NetClaw is `as65001-4.4.4.4`."
* **Clarify:** "Two Borders cannot share one identity, so I gave the switch its own."
* Trust: "Default deny. Per peer, I choose which tools and skills the other side may call, and whether each needs my approval."
* Login: "Local device accounts today. TACACS+ and RADIUS are supported by the Border when configured." (Say you are showing the config only.)
* **Do not** claim federation works until the result is in `verification.md`.

### S07 — Local protocols on the parent (6 min) — PLANNED

Record the intro and the "why" only: "A switch runs routing protocols. NetClaw will auto-detect what is running, peer with it as a real neighbour,
and mirror the topology as a twin: BGP, OSPF, IS-IS, EIGRP and VXLAN. FRR runs as a separate app as the neighbour." Say "planned".

### S08 — Feeds and telemetry (5 min) — LIVE (confirm NETCONF and SNMPv3 before shooting)

* **Say:** "The switch talks to the agent four ways: syslog, SNMP traps, gNMI streaming and RESTCONF."
* **MUST SAY:** "gNMI streams interface counters, CPU, memory and temperature. The subscription uses the `rfc7951` origin and the native IOS XE models."
* **Clarify:** "The list-wide interface statistics path is closed by the switch; the wildcard-keyed path works."
* Show: the Feeds card (all green), then `/edge/viz`.

### S09 — The members in depth (6 min) — LIVE

* **CVE:** known vulnerabilities for this software version (NVD, CISA). **PSIRT:** Cisco advisories for it.
* **NetBox:** "The switch is the authority. If NetBox is wrong, I choose to *pull* the switch state into NetBox, or *push* my intent to the switch."
  Say NetBox push is the planned card; pull via the change engine is live.
* **pyATS:** health and a few tests, limited. "Not the full pyATS."

### S10 — The four URLs (4.5 min) — LIVE

`/edge` (dashboard and approvals), `/chat` (talk to it), `/chat/canvas` (visual canvas), `/edge/viz` (live telemetry in three.js). Say each one's job in a sentence.

### S11 VS Code, S12 Mobile, S13 Slack — PLANNED

One short take each: "This is planned. Here is what it will do and why." S13: "Slack needs a decision from me first: it widens the egress allow-list, which I have to approve."

---

## 4. Real demos (screen recordings; talk as you do it)

* **D01 HUD:** open `/edge`, click Check now on each card, approve a safe change, show the audit trail and the rollback.
* **D02 Chat:** ask your 25 questions in `/chat`; keep every real answer, including the weird ones.
* **D03 Four URLs:** tour all four, say what each is for.
* **D04 A day of events:** a syslog line arrives, it becomes an event, NetClaw explains it, the change is proposed, approved, applied, rolled back.

## 5. A01 — Anatomy of a NetClaw (6 min) — LIVE (re-record at the very end)

* **Heartbeat:** `HEARTBEAT.md` is its pulse, what it checks on a schedule.
* **Soul:** `SOUL.md` is its character, rules and judgement ("I would rather ask than assume").
* **Identity and user:** `IDENTITY.md`, `USER.md` say who it is and who it works for.
* **Memory:** the memory service remembers facts and decisions across sessions.
* **Skills and tools:** what it can do. Show one skill file.
* Say: "These files are the NetClaw. I update them as the product grows; I will update them again at the end of this series."

## 6. After you record

Send me the folder (or tell me where it is). I map takes to slate IDs, transcribe, cut, key you into the scenes, add the
Blender and three.js shots, narration where needed, music and captions, then render masters with checksums.
I will not upload or publish anything without your go-ahead.


## 7. Recording status

Moved to `RECORDING-PLAN.md` (checklist with done items struck out, and the exact phrases to record, in order).
