# ASTRA VIDEO WEB CAPTURE FOOTAGE

A script for Claude Code with computer use. You drive a real browser and record the screen. John does the voice-over and the final edit later.
Goal: clean, real footage of the external sites and of the two live NetClaw links, so John only has to record narration and finish his chats.

> **GO GATE: do not record anything until John says "GO AHEAD RECORD".** Reading this file, checking the links and doing a dry run (no recording) is fine. The two links, the VS Code build and the Mobile build must all be confirmed live by John first. Section 3c (VS Code) additionally needs the pre-release extension installed.

## 0. Rules (read first, no exceptions)

1. **Never show or type a secret.** No passwords, API keys, tokens or `.env` values on screen. If a password field is focused, stop recording, let John type it, then resume. If a page shows a key or token, do not record that view.
2. **Read-only.** Look, scroll, click tabs, open cards and chat. Do **not** press **Apply**, **Propose change**, **Enroll**, **Approve**, **Run tests**, **Wake** buttons on anything not named below, or anything that changes the switch, the model or NetBox. Chat prompts below are the only writes, and they are read-only questions.
3. **Lab mode. Never reload the switch.** Never type or ask for `reload`, `write erase` or `format`.
4. **Nothing private in the frame.** Crop or avoid the browser bookmarks bar, other tabs, email, Slack and notifications. Use a clean browser window. Turn on Do Not Disturb.
5. **If something shows red, error or "unavailable", keep recording for 5 s, then note it in the report (section 5) and continue.** Do not try to fix it. John wants honest footage.
6. If a page asks you to sign in and you were not given credentials, stop and ask John. Do not look for credentials.

## 1. Where to save, naming, format

- **Folder:** `~/Desktop/NetClaw 2.2 Videos/web-capture/` (create it if missing). All outputs are MP4.
- **Name pattern:** `W<NN>_<slug>__<YYYY-MM-DD>_<HH-MM-SS>.mp4`, using the exact names in section 3 and the real start time.
- **Also append one line per clip** to `~/Desktop/NetClaw 2.2 Videos/web-capture/_MANIFEST_WEB.csv` with columns: `order,id,file,duration,started,content,issues`.
- **Resolution:** 1920x1080 if the display allows (browser window maximised, page zoom 100%, or 110% for small text). 30 fps. No cursor trails. Show the cursor.
- **No audio needed** (silent footage). If the system records audio, drop it.
- **How to record on this Mac** (pick one):
  - QuickTime Player: File, New Screen Recording, record the browser window or the full screen. It saves `.mov`; then convert:
    `ffmpeg -i in.mov -c:v libx264 -pix_fmt yuv420p -crf 20 -an "<final name>.mp4"` (ffmpeg is at `/opt/homebrew/bin/ffmpeg`).
  - Or `screencapture -v -V <seconds> /tmp/clip.mov` for a timed capture, then convert the same way.
- One clip per file. If you make a mistake, stop, delete that take and re-record from the clip's start. Keep each clip's pacing slow: **move the mouse deliberately, pause 2 s on each new card before scrolling.** John will cut and speed-ramp.

## 2. The two live links

| What | URL | Notes |
|---|---|---|
| **Edge Border (the CatClaw on the Catalyst 9300)** | `https://netclawoncatalyst.automateyournetwork.com:8443/edge` | Sign in with the switch account John gives you (he types the password). Other pages on the same host: `/chat` (chat), `/edge/viz` (live telemetry). Needs the VPN and the reverse tunnel up. |
| **Itential claw HUD (local, with the CatClaws page)** | `http://localhost:3000/#catclaws` | Needs John's Itential sign-in first (open the HUD from his Itential Platform, then use this URL). Short links: `http://localhost:3000/cc` and `http://localhost:3000/cc/netclawoncatalyst`. |

Before you start: open `.../healthz` on the Edge host. It must show `"ok":true` and `"egress":"up"`. If egress is down, tell John and wait.

## 3. Clips (record in this order)

Each clip lists: file name, target length, the steps, and what must be visible. Times are targets.

### External sites (record first, no login needed unless stated)

**W01_devnet-sandbox-reservation** (about 45 s). Site: Cisco DevNet Sandbox (John is already signed in; if not, stop and ask).
Steps: open the DevNet Sandbox catalog, search `Catalyst 9300`, open the card, scroll the description (reservation durations), open **My reservations**, open the active reservation's details. **Do not show the VPN password or the switch password**; if shown, blur by scrolling past or crop the window.
Visible: catalog search, card, reservation status and time left.

**W02_cisco-app-hosting-docs** (about 40 s). Open Cisco's page *Understand App Hosting on Catalyst 9000*:
`https://www.cisco.com/c/en/us/support/docs/switches/catalyst-9500-series-switches/222780-understand-app-hosting-on-catalyst-9000.html`
Steps: scroll slowly top to bottom, pause on the headings for networking (`app-vnic`, `name-server0`), `run-opts` (DNS and proxy), and resource profiles.
Visible: the headings and the DNS and proxy examples.

**W03_netclaw-repo-docs** (about 30 s, optional, only if John gives the repo URL). The README section *NetClaw on a Catalyst 9300* and the two docs it links: `docs/EDGE-HOST-NETWORKING.md` and `docs/EDGE-MEMBERS.md`.
Visible: the headings only.

### The Edge Border (`/edge`)

**W04_edge-overview-tour** (about 90 s). Sign in (John types). On the Overview: pause on the header chips (health, gateway state, mode), the gauges (CPU, memory, temperature), and the health summary. Scroll the whole Overview once, slowly.
Visible: the gateway chip (**asleep / waking up / ready**), CatClaw status, gauges.

**W05_edge-side-menu** (about 40 s). Open and collapse the left side menu (the hamburger). Click each section in order: **Overview, Routing, Security, Interfaces and counters, Telemetry, Timeline, Members, Change workflow, Model, All**. Show that the URL hash changes (deep link). Collapse and re-open once. Resize the browser narrow (about 390 px wide) for 5 s to show the mobile layout, then restore.
Visible: the menu, each section loading.

**W06_edge-routing** (about 60 s). Routing section: BGP, OSPF and IS-IS cards. Pause on the neighbour tables and the "views agree" verdicts. If a card says the speaker is unreachable, record it and note it.
Visible: neighbour states (Established / Full / Up).

**W07_edge-cdp-netflow-qos** (about 75 s). Interfaces and counters, then the CDP, NetFlow and QoS cards. CDP: the neighbour list. NetFlow: the flows summary, top talkers and the exporter and template health. QoS: the attached policy and the DSCP class counters. Pause 3 s on each. If NetFlow still shows zero flows, say so in the report and record anyway.
Visible: CDP neighbours, flow table or "no flows yet" note, `NC-OBSERVE` policy classes.

**W08_edge-telemetry** (about 40 s). Telemetry section: the gNMI card (interfaces streaming, paths with data, last update seconds ago, the subscribed-paths list with friendly names), and the feeds status (syslog, SNMP trap, NetFlow, telemetry, RESTCONF).
Visible: the gNMI card with readable path names, feed chips.

**W09_edge-members** (about 90 s). Members section. Show: the core members table (cve, psirt, netbox, pyats: mode **cold**, one at a time), their last results, and the card **Remote members via NCFED**. Expand the Itential claw (`as65001-4.4.4.4`) and scroll the list to the six `jev-*` skills marked **offered**. Point out that the old standalone "Add a member" panel is gone.
Visible: cold members, NCFED card, Jev skills.

**W10_edge-tests** (about 45 s). Security section, the **Last test results** card. Click the **warn** chip (the list filters to warn tests), click it again to clear, click **pass**, then clear. **Do not press Run.**
Visible: the filter chips toggling the list.

**W11_edge-model-card** (about 40 s). Model section: the table of Border and members (provider, model, source, live state). Scroll to the one-step box and the gated flow. **Look only. Do not press Test, Apply, Revert or Propose.**
Visible: the Model table and the one-step box (or the message explaining why a non-privilege-15 sign-in sees the gated panel).

**W12_edge-chat-wake-and-members** (about 5 min; the biggest clip). Open `/chat` (or the chat panel).
1. Show the state pill. If it says **asleep**, record the whole wake: send the first prompt and keep recording through **waking up (N s)** until **ready** (about 50 s). Do not cut it; John will speed-ramp.
2. Prompt 1 (local member): `In one sentence: what IOS XE version is this switch and how many CVEs does the CVE member report for it?`
3. Prompt 2 (local, switch state): `Give me a two-sentence health summary of this switch right now.`
4. Prompt 3 (remote member over NCFED, Jev on the Itential claw): `Ask the federated Itential claw's Jev member (jev-change-review) to review a small change: add one static route on this switch. No addresses. Give me Jev's risk rating in two sentences.`
   (Jev refuses to send private addresses to its hosted model without operator approval, so keep this prompt free of IP addresses.)
5. Prompt 4 (routing): `Are all my routing neighbours healthy? One sentence per protocol.`
6. After the last answer, wait about 4 minutes and show the **"I'm going to sleep in a minute"** warning with **Stay awake**. **Do not press Stay awake** (let it show; if it goes to asleep, show that).
Visible: pill states, each answer, the wake notice.

**W13_edge-viz-live** (about 75 s). Open `/edge/viz` (live telemetry). Open the sidebar (the toggle at top left): click through the grouped panel links, show scroll-spy highlighting, hide and show a panel, click one interface in the view, then show the legend. Close the sidebar with Esc.
Also pause on the **NetFlow** and **QoS** panels here (new in this build); W28 is the close-up.
Visible: the sidebar, panels, a selected port.

### New in this build: the cards that explain the switch (record after W13)

The file numbers W17 to W30 are recorded **between W13 and W14**. Each clip ends with a 3 s still hold on the finished view (John uses it for freeze-frames and Blender textures). Every card begins with a plain-words sentence: **read that sentence into the report** so John can check it against what he says.

**W17_edge-time-and-ntp** (about 60 s). Overview section, card **Time and NTP**. Pause on the one-sentence line, the switch clock, the NTP state (synchronized or not, stratum, offset, reach), the Border-versus-switch skew, and the **time bridge** block (synced, offset, requests served, accuracy "about 1 second"). Then click **Why?** on the card or the overall chip if shown.
Story to look for: the switch could not reach public NTP, so the Border answers time for it using HTTPS dates through the egress tunnel. If it says *unsynchronized*, record it honestly and note the stratum and reach in the report.
Visible: sync state, offset, skew, bridge counters.

**W18_edge-border-container** (about 40 s). Overview, card **Border container (IOx)**. The state (running), CPU and memory against limits, storage, and the red/yellow/green line. If CPU or memory says "not reported" on this release, that is the honest answer: keep it in frame.
Visible: app state and the verdict line.

**W19_edge-timeline** (about 120 s, a hero clip). Open the **Timeline** section (`#timeline`). Steps: read the header sentence ("In the last ...: N changes, M warnings; the most important thing is ..."); switch the window **1h, 6h, 24h, 7d**; click the severity chips (critical, warning, info) so the list filters, then clear; expand one **episode** (the grouped story) and then one item to show its evidence; show the sort selector (time, severity).
Visible: the header sentence, filtering, an expanded episode with evidence. Note in the report if the list is empty and which window was used.

**W20_edge-why-drawer** (about 75 s, a hero clip). Click **Why?** on, in this order: the CatClaw status chip in the header, the security chip, one routing row (BGP), one member row (cve or psirt), and the CPU card. For each drawer: pause on the verdict and the plain-words reason, scroll the checks with their real values and the commands that produced them, read "what would change this verdict", then close with **Esc** (show focus return).
Visible: the drawer for each, the evidence list, Esc closing it.

**W21_edge-layer2-stability** (about 45 s). Interfaces section, card **Layer 2 stability**: err-disabled ports, MAC moves, STP topology changes and root, storm-control, port-security. Many lines will say "none"; that is the point. Pause on any finding.
Visible: the sentence and the lists, including empty states.

**W22_edge-cables-optics-power** (about 45 s). Interfaces section, card **Cables, optics and power**: error leaders (CRC and input errors), transceiver light levels (this lab switch may say no transceivers: keep it), PoE budget, stack member status.
Visible: the leaders, the honest empty states.

**W23_edge-queue-statistics** (about 45 s). Interfaces section, card **Queue statistics (hardware)**: per-queue enqueued and dropped on the app port (`Ap1/0/1`) and on the uplink. Note in the report whether all traffic sits in one queue (expected without an output queuing policy).
Visible: the queue table and the app-port selector.

**W24_edge-control-plane** (about 45 s). Security section, card **Control plane and tables**: CoPP drops by class, CPU punt causes (top few), TCAM and ACL utilisation with the percent bars.
Visible: punt causes, TCAM percent.

**W25_edge-logins-certs-licence** (about 45 s). Security section, card **Logins, certificates and licence**: AAA reachability, SSH version and ciphers, certificate expiry with days left, smart-licence state. If anything shows a warning, stay on it for 5 s.
Visible: SSH and certificate lines, licence state.

**W26_edge-trends-baseline** (about 60 s). Telemetry section, card **Trends and what is normal**: the sparklines (CPU, memory, temperature, interface rates, errors) and the flag **normal / higher than usual / lower than usual / learning**. In the first day the honest flag is **learning**. Hover a sparkline if tooltips exist.
Visible: sparklines and the baseline flag.

**W27_edge-netflow-and-qos-cards** (about 75 s, replaces nothing: a closer look than W07). Interfaces section, **NetFlow / IPFIX flows**: flows per minute, top talkers (the Border `172.31.254.2` is the biggest), top conversations, DSCP mix, template and exporter health chips. Then **Quality of service**: policy `NC-OBSERVE` on the app port in and out, the per-class packets and bytes, and uplinks without a policy.
Visible: talkers, exporter `172.31.254.1`, the policy classes with non-zero counters on the app port.

**W28_edge-viz-netflow-qos-panels** (about 75 s). `/edge/viz`: open the sidebar and jump to **NetFlow** and **QoS** (under *Traffic and events*), then **CDP**. Show the flows per minute, the talkers bars, the DSCP mix, the QoS class table with the drop bar, and the CDP neighbours. Shrink the browser to a phone width (390 px) once and show the panels still read.
Visible: both new panels on desktop and on phone width.

**W29_edge-health-and-feeds-recheck** (about 40 s). Back on Overview, the header chips (health, gateway, mode, CatClaw colour), the feed chips (syslog, SNMP trap, NetFlow, telemetry, RESTCONF), and the gauges. This is the "everything is alive" shot for the trailer.
Visible: all feeds ok, the CatClaw colour.

**W30_edge-chat-why-and-timeline** (about 3 min). `/chat`, gateway awake. Prompts (no IP addresses):
1. `What changed on this switch in the last hour? Use the timeline and give me the single most important thing.`
2. `Is the switch clock correct, and where does it get its time? One sentence.`
3. `Which of the layer 1 and layer 2 checks, if any, need my attention? One sentence each, then tell me what you looked at.`
4. `Explain in plain words why the CatClaw status is the colour it is.`
Visible: each answer; read the answers into the report and flag any that contradict the cards.

### The Itential claw (`localhost:3000`)

**W14_itential-catclaws-page** (about 90 s). John signs in first; then open `http://localhost:3000/#catclaws`. Show: the **CatClaws** menu item, the card for the Edge (`netclawoncatalyst`): big **red / yellow / green** status, the one-sentence human reason, the list of checks with their evidence, the gauges, "last updated". Click **Open this claw (needs VPN)**: it opens the Edge `/edge` in a new tab (show 3 s, close the tab). Hover the short link text if shown.
Visible: the status colour, the reason, evidence rows, the link button.

**W15_itential-short-links** (about 40 s). Open `http://localhost:3000/cc` (lands on the CatClaws page), then `http://localhost:3000/cc/netclawoncatalyst` (lands on that card), then `http://localhost:3000/cc/netclawoncatalyst/open` (jumps to the Edge). Show the address bar in each.
Visible: the address bar and the landing page.

**W16_itential-hud-n2n** (about 60 s). From the same HUD, show the federation view: the Itential claw's members (`cml`, `itential`, `netbox`, `pyats`, **jev**) and the Edge as a federated peer (up). Do not click enrol or grant controls.
Visible: Jev as a member, the Edge peer listed as up.

### VS Code: CatClaw mode (new; record after the web clips, needs the VS Code app and "computer use" desktop control)

> **Status for the VS Code clips (updated 2026-12-25):** the extension is published to the Marketplace as the **NetClaw 2.1.0 pre-release** (Extensions view: tick *Switch to Pre-Release Version* if it shows 2.0.0). Install check before GO: `code --install-extension netclaw.netclaw --pre-release`, then the Extensions view must show **2.1.0** with the CatClaw icon in the Activity Bar. The Mac must be on the DevNet VPN. **Not yet verified on a real desktop session:** the Marketplace install, host login through VS Code, and the embedded `/edge` and `/edge/viz` panes (record, then report anything that fails, do not retry more than once). Do not record the Mobile or Itential HUD clips from this section; the HUD needs the owner's Itential sign-in.

These clips use the **VS Code desktop app**, not the browser. Use the desktop computer-use tools (the app is tiered: look and click, but follow the same rules). Preconditions John confirms before GO: the **NetClaw extension pre-release** with Edge mode is installed (Extensions view shows the version John names), the Edge link is live, VS Code is in a clean window (no other folders, no personal files in the sidebar, Zen/clean layout, notifications off, font size 16, dark theme, window 1920x1080). **John types every password; never show one.** Never open Settings sync, accounts or any other extension's UI.

**W31_vscode-add-connection** (about 60 s). Command Palette, `NetClaw: Add Connection`, choose **Cloud Border**, type the Edge origin `https://netclawoncatalyst.automateyournetwork.com:8443/` (the trailing slash is accepted). Show the connection being accepted and the **Edge Border** badge. This is the step that used to fail with "did not advertise an verified cloud Border": if it fails now, record the error for 5 s and put the exact text in the report.
Visible: the command, the address, the accepted connection, the Edge badge.

**W32_vscode-sign-in** (about 30 s). Sign in with the switch login (John types the password off-camera: pause recording at the password field, resume after). Show the connected state.
Visible: signed-in state, user name only.

**W33_vscode-catclaw-sidebar** (about 90 s). Open the **CatClaw** Activity Bar icon. Walk each view slowly: **Findings** (expand a critical and a warning; hover one), **Timeline** (expand an episode), **Cards** (list; open two cards), **Members** (cold, warm, hot; remote Jev), **Routing neighbours**.
Visible: each view populated, one expanded item per view.

**W34_vscode-status-bar-and-problems** (about 45 s). Point at the status bar CatClaw item (colour and one-sentence reason); click it to open the Why? panel; open the **Problems** panel and show the CatClaw findings with their severities. Do not click Fix or Apply anything.
Visible: status bar colour, Problems entries.

**W35_vscode-card-why-and-ask** (about 90 s). From **Cards**, open **Time and NTP**, then **NetFlow**, then **Layer 2 stability**. For each: read the plain sentence, open **Why?** (evidence list), then for one of them use **Ask NetClaw** with `Explain this card to me in plain words and tell me if anything needs action.` and wait for the answer (if the gateway is asleep, record the wake).
Visible: the card panel, the Why? evidence, NetClaw's answer.

**W36_vscode-embedded-dashboard** (about 90 s). Commands `CatClaw: Open Dashboard` and `CatClaw: Open Live Telemetry`: show the real `/edge` and `/edge/viz` inside VS Code: scroll the dashboard, open the side menu, jump to Timeline and Time and NTP; on the viz page show the NetFlow river, QoS meters, topology map and trends. If framing is blocked and it falls back to Simple Browser, record that and say so.
Visible: the dashboard and the visuals inside the editor.

**W37_vscode-catclaw-chat** (about 2 min). Open the Chat view, address `@catclaw`: `What changed on this switch in the last hour? Use the timeline.` then `Is the switch clock correct and where does it get its time?` Show the gateway wake state if shown.
Visible: both answers.

**W38_vscode-reference-config-diff** (about 60 s). `CatClaw: Open parent-switch reference config`, scroll the sections (NTP, NetFlow, QoS), then `Diff against current running-config`. Read-only; do not apply anything.
Visible: the reference file and the diff view.

**W39_vscode-honest-unsupported** (about 30 s). Open one non-Edge feature (for example the Terminal devices view) and show the clean message "This feature is not available on an Edge Border", then open the **What can I do here?** walkthrough.
Visible: the message and the walkthrough.

**W40_viz-stp-tree** (about 60 s). `/edge/viz`, sidebar: **Control plane**, then **Spanning-tree tree** (or open `/edge/viz#c-stp` directly, or the *Open the STP tree* link on the `/edge` Spanning tree card). Steps: read the plain-words sentence under the card title ("VLAN 1: the root bridge is ... This switch reaches it through Gi1/0/1 ..."); **pick two VLANs** in the VLAN list (for example VLAN 1, where this switch is NOT the root and the crown sits at the top of a dotted path, then VLAN 3999, where this switch IS the root); **rotate** the picture by dragging (it is a real 3D scene; scroll to zoom, *Reset view* to recentre); then **click a port**: if any port is blocked or alternate (red, dashed, with a bar across it) click that one, otherwise click a designated forwarding port (green, particles flowing away from the switch); read the **In plain words** sentence in the panel on the right, and the neighbour line. Finish on the line *This is this switch's view of the tree; other switches' ports are not visible from here.* and hold 3 s.
Story to look for: the gold root port runs toward the crown, green ports flow away, red dashed ports carry nothing, and grey rings marked *unseen* are ports with no CDP or LLDP neighbour heard. This lab switch is a leaf with one spanning-tree port per VLAN, so a blocked port will usually NOT exist: say so in the report instead of forcing one. Open *All ports as a table* once to show the text version. Optionally tick *Reduce motion* to show the static view.
Visible: the sentence, the VLAN list, the rotating 3D tree, the clicked port panel, the scope line. Note in the report which VLANs were picked and whether any port was blocked.

**W41_viz-faceplate-layers** (about 90 s). `/edge/viz`, sidebar **Faceplate** (or open `/edge/viz#c-face` directly). Steps: with **Traffic** selected, point at the towers (height = rate, colour = utilisation); click **Errors / discards**, read the legend line and the one-sentence question above the picture, point at the red-ringed port with the **!** chip; click **VLAN** (each VLAN has its own colour and number chip, trunks show **T** and the native VLAN) and then **Speed / duplex** (look for the **½** half-duplex chip); click **Path to the Border** (the AppGig port shows **→ B**); click **Optics (light)** and **PoE draw** and read the note that says when the switch has no optics or no PoE (that note is the correct, honest answer, do not skip it). Type `v10` in **Find** and press the **Up** chip: ports that do not match turn into dark stubs and the line says "N of M ports match"; press **Show all ports**. Click one port: the **Port details** panel on the right gains *In the “…” layer* and **All layers for this port** (open it); press **Why?** and read the plain-words answer, then **Ask NetClaw about this port** (read-only; wait for the answer, it can take a few seconds). Press **Copy link** (the address bar becomes `#port=Gi1/0/5&layer=errors`), then **Export SVG**. Finish with **Rear** (power supplies, fans, stack, and the tile that says "not monitored" for console/USB) and back to **Front**, then **Reset view**. Do not press Export PNG in the recording (it opens a download). Check and report: which layers said "no data" and why (the grey note under the legend); any layer that coloured every port the same.
Story to look for: the same ports change colour and chip as the layer changes (errors, VLAN, speed, path), a filter turns the rest into dark stubs, and a clicked port lists its facts across layers.
Visible: the layer switcher, legend and notes, chips on the ports, the filter line, the port panel with Why? and the NetClaw answer, the address-bar link, the rear view.

## 3b. Stills (PNG screenshots for the trailer, Blender and the README)

Save to `~/Desktop/NetClaw 2.2 Videos/web-capture/stills/`. 1920x1080, browser at 100% or 110%, dark theme as served, no secrets, cursor hidden. Name: `S<NN>_<slug>.png`. Take each after the card has loaded and settled (wait 5 s). One still per line below, plus a 390 px phone-width variant (`_m`) of the starred ones. Take them while recording the matching clip: freeze the hold at the end of the clip and also use `screencapture -x`.

| Still | What | Clip |
|---|---|---|
| S01_edge-overview* | Overview: header chips, gauges, CatClaw colour | W04 |
| S02_edge-menu-open* | side menu open on Timeline | W05 |
| S03_routing-all-up | BGP, OSPF, IS-IS cards | W06 |
| S04_cdp-neighbours | CDP card | W07 |
| S05_netflow-card* | NetFlow card with talkers | W27 |
| S06_qos-card | QoS card with classes | W27 |
| S07_queue-stats | Queue statistics card | W23 |
| S08_l2-stability | Layer 2 stability card | W21 |
| S09_cables-optics-power | Cables, optics and power | W22 |
| S10_control-plane | Control plane and tables | W24 |
| S11_logins-certs-licence | Logins, certificates and licence | W25 |
| S12_trends | Trends and what is normal | W26 |
| S13_time-ntp* | Time and NTP with the bridge block | W17 |
| S14_border-container | Border container (IOx) | W18 |
| S15_timeline-episode* | Timeline with one episode open | W19 |
| S16_why-drawer-catclaw* | the Why? drawer for the CatClaw chip | W20 |
| S17_why-drawer-routing | the Why? drawer for BGP | W20 |
| S18_members-cold | Members, all cold, Jev listed | W09 |
| S19_tests-filter | Last test results filtered to warn | W10 |
| S20_model-card | Model table | W11 |
| S21_chat-ready | /chat with the gateway pill **ready** and one answer | W12 |
| S22_chat-waking | /chat with the pill **waking up (N s)** | W12 |
| S23_chat-jev | the Jev answer over NCFED | W12 |
| S24_viz-overview* | /edge/viz hero view | W13 |
| S25_viz-netflow-panel* | the new NetFlow panel | W28 |
| S26_viz-qos-panel | the new QoS panel | W28 |
| S27_itential-catclaws* | the CatClaws page, Edge card | W14 |
| S28_itential-n2n | federation view with Jev | W16 |
| S29_devnet-reservation | DevNet reservation (no passwords) | W01 |
| S30_cisco-app-hosting-doc | Cisco doc headings | W02 |
| S31_vscode-connection-accepted | VS Code: connection accepted, Edge badge | W31 |
| S32_vscode-catclaw-sidebar* | VS Code: CatClaw sidebar with Findings open | W33 |
| S33_vscode-status-bar-why | VS Code: status bar and the Why? panel | W34 |
| S34_vscode-problems | VS Code: Problems panel with CatClaw findings | W34 |
| S35_vscode-ask-netclaw* | VS Code: a card with NetClaw's answer | W35 |
| S36_vscode-embedded-viz* | VS Code: /edge/viz inside the editor | W36 |
| S37_vscode-chat | VS Code: @catclaw answer | W37 |
| S38_vscode-config-diff | VS Code: reference config diff | W38 |

Add a `stills` section to the report: file, what is visible, anything wrong.

## 4. Quality bar (re-record a clip if any of these happen)

- A password, token or key is visible. (Delete the file.)
- Notifications, other tabs or personal bookmarks are in the frame.
- The page is mid-load or showing a spinner for more than 5 s with no explanation. Wait, then restart the clip.
- You clicked something outside the clip's list.
- The recording is under 720p or the text is hard to read.

## 5. Report back (write `~/Desktop/NetClaw 2.2 Videos/web-capture/_REPORT.md` when done)

For every clip: file name, length, and **anything that looked wrong** (red cards, "unavailable", wrong numbers, broken buttons, slow loads, layout problems, text that is cut off). List the exact card and what it said. Also list any clip you could not record and why. Keep it factual; do not guess causes. John will use this to fix the UI before the final cut.
