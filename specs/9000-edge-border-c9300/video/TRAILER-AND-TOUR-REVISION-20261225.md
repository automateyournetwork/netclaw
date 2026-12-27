# NetClaw 2.2: CatalystClaw — revised trailer and multimodal tour (2026-12-25)

Supersedes the T00 line and the status columns in `VIDEO-ROADMAP.md` where they differ. Truth rule unchanged: every claim on screen
matches a LIVE receipt. Nothing is published without John's go. Music direction stays: **theatrical, John Williams style** (brass,
strings, a recurring motif), series title card "NetClaw 2.2: CatalystClaw".

## 1. What changed since the roadmap (all LIVE on the real Catalyst 9300 unless marked)

| Area | Now true | Episode |
|---|---|---|
| Routing | BGP, OSPF, IS-IS neighbours up with FRR on the box (was PLANNED) | S07 becomes LIVE |
| CDP, NetFlow, QoS | live: CDP neighbours, real NetFlow v9 flows over the private link, observe-only QoS policy on the app port | S08, S07 |
| Time | the switch gets its clock from a **time bridge** on the Border (HTTPS dates through the egress tunnel), because lab UDP 123 is blocked | new S15 |
| Explains itself | **Timeline** panel (episodes, evidence) and **Why?** drawers on every major verdict | new S14 |
| New health cards | Layer 2 stability, cables/optics/power, control plane, logins/certs/licence, trends and baselines, IOx container, hardware queue stats | new S16 |
| Members | four core members cold, one at a time; **Jev** is a member on the Itential claw, reached over NCFED; shared memory | S04, S09, S06 |
| Cold gateway | asleep, "I'm waking up", ready, 5 min idle sleep with a warning | S10, D02 |
| CatClaws | one HUD page on the Itential claw lists every CatClaw with a red/yellow/green status; short links `/cc` | new S17 |
| `/edge/viz` | sidebar, plus new NetFlow and QoS panels | S10 |
| Still PLANNED / honest gaps | VS Code, Mobile, Slack (roadmap cards only); reload survival unproven; optics and PoE show honest "none" on this lab switch; baselines say "learning" for the first day | say it, never fake it |

## 2. New and changed episodes

| ID | Title | Length | Status | Footage |
|---|---|---|---|---|
| S14 | **The CatClaw explains itself**: Timeline, episodes, the Why? drawer, evidence, what would change the verdict | 5:00 | LIVE | ASTRA W19, W20, W30 |
| S15 | **The clock**: why time matters (logs, certificates, correlation), the lab that blocks NTP, the time bridge, the 3-minute skew it found | 4:00 | LIVE | W17, plus voice-over |
| S16 | **Layers 1 to 3 on one switch**: L2 stability, cables, optics, power, queues, control plane, identity, trends | 6:00 | LIVE | W18, W21-W26 |
| S17 | **Many CatClaws, one HUD**: the Itential CatClaws page, colours, short links | 3:00 | LIVE (not yet seen rendering; shoot after sign-in) | W14, W15 |
| S07 | status moves from PLANNED to **LIVE** (BGP, OSPF, IS-IS; EIGRP/LLDP still to confirm) | 6:00 | LIVE | W06, W27 |
| S08 | add CDP, NetFlow and QoS segments | 5:00 | LIVE | W07, W27 |
| S10 | add the viz NetFlow and QoS panels | 4:30 | LIVE | W13, W28 |

New totals: 24 pieces, about 1 h 55 min finished, about 230 h production (S14-S17 add about 30 h).

## 3. The theatrical trailer, rebuilt (T00, 3:30 to 4:30, 2.39:1 letterbox in a 1920x1080 master)

Rule: every shot is real footage or a Blender scene built from real data. Narration by John (cinematic read, lower, slower),
Kokoro only for connective lines. Cut to the score.

| # | Time | Beat | Picture | Sound |
|---|---|---|---|---|
| 1 | 0:00 | Cold open | black; a single amber LED blinks in a dark rack; the camera pushes into a Catalyst 9300 (**Blender**) | low strings, room tone |
| 2 | 0:15 | The 2024 callback | still of the Ollama-on-a-switch article, then the line "In 2024 we put a model on this switch. Now we bring the agent." | motif enters (solo horn) |
| 3 | 0:35 | The box wakes | green screen John steps in front of the rack, keyed into the Blender set; AppGig lights ripple down the ports | rising strings |
| 4 | 0:55 | It speaks | `/edge` overview tour (W04), chips and gauges, CatClaw goes green | full theme, brass |
| 5 | 1:20 | It routes | **Blender** flythrough of the switch becoming a router: BGP/OSPF/IS-IS lines drawn between FRR neighbours (data from W06) | percussion |
| 6 | 1:45 | It sees | `/edge/viz` live: flows, NetFlow talkers, QoS bars, CDP (W28, W13); packets as light | ostinato |
| 7 | 2:10 | It remembers and explains | **Timeline** episode opens, **Why?** drawer lists evidence (W19, W20); a typed question in `/chat` is answered (W30) | breath, one sustained chord |
| 8 | 2:40 | It is not alone | the Itential claw HUD, CatClaws page, Jev answers over NCFED (W14, W12); two claws as two lit constellations linked by a thread (**Blender or three.js**) | choir pad |
| 9 | 3:10 | Honesty beat | on-screen receipts: "1792 MB", "cold, one member at a time", "never issues reload"; the **clock** card (W17): "we found our own clock 3 minutes wrong" | music thins |
| 10 | 3:30 | Rack to cloud | pull-back: switch, claw, claw, phone, watch (roadmap cards marked *planned*) | swell |
| 11 | 3:55 | Title | "NetClaw 2.2: CatalystClaw" burned in, SRT beside; end card with the three live links as QR | final chord, sting |

Voice lines (record last, one per take, cinematic): lines 1 to 9 from `JOHN-RECORDINGS-SCRIPTS.md` T00 stay; add two:
"It does not just tell you what is wrong. It tells you why, and shows you the proof." and "A claw on every switch. One voice across all of them."

## 4. Blender and three.js shot list (assets to build)

| Asset | Source of truth | Used in |
|---|---|---|
| **B1** Catalyst 9300 in a rack, LEDs, AppGig port glow | a photo/render of the sandbox model; real port count (48) | beats 1, 3, 10 |
| **B2** Router transformation: ports emit coloured lines per protocol | neighbour tables from `/edge/api/routing` (stills S03) | beat 5 |
| **B3** Flow river: NetFlow talkers as particle lanes, DSCP colours | NetFlow card JSON (real talkers, bytes) | beat 6 |
| **B4** Two-claw constellation: nodes are members, link is NCFED, Jev lit | `/api/n2n` data for the Itential claw | beat 8 |
| **B5** Clock dial: switch hand vs Border hand converge when the bridge syncs | Time card (offset, skew) | beat 9 |
| **B6** Timeline ribbon: events as beads, an episode glows together | Timeline JSON (real episode) | beat 7 |
| **B7** Title-sequence glass monolith with the logo | brand assets | beat 11 |

Pipeline: capture JSON from the live Edge (read-only) into `workspace/output/trailer/data/`, drive Blender with Python from those
files (so numbers on screen are real), render EEVEE for previews and Cycles for masters, composite with the keyed John footage and
the screen captures in FFmpeg. Three.js scenes (B4, B6) reuse `ui/netclaw-visual` and are screen-captured.

## 5. Multimodal tour (the long companion, about 8 to 10 min, "Take the tour")

One continuous piece that moves between media on purpose, each stop with the same four layers: **picture, voice, caption, receipt**.

1. Terminal: `show app-hosting list` (the box).
2. Browser: `/edge` overview, then the left menu walking every section including Timeline.
3. Blender: pull back from the Overview into the rack, push into the section being discussed.
4. Browser: a Why? drawer; the evidence list becomes the Blender B6 ribbon for 5 seconds.
5. `/chat` Q and A (cold wake shown speed-ramped, then a real answer).
6. Itential CatClaws page and NCFED Jev (B4).
7. Mobile and VS Code as roadmap cards only, until built.
Audio: John's voice leads; chapter stings per section; burned captions plus SRT; chapter markers in the MP4.

## 6. Screenshot and capture dependencies

Everything in `ASTRA-VIDEO-WEB-CAPTURE-FOOTAGE.md` (clips W01-W30, stills S01-S30) maps to a beat above. Missing and to be filled by John:
green-screen takes for beats 3 and 11, the cinematic voice lines, the Blender set approval, and the music pass.

## 7. Order of work

1. ASTRA captures W01-W30 and stills (read-only, no changes to the switch).
2. John re-records his chats and voice-over on the final UI.
3. Build B1-B7 from the captured JSON.
4. Assemble S14-S17 first (shortest), then the series, then the trailer last.
5. A01 anatomy refresh at the very end; release held until John says go.
