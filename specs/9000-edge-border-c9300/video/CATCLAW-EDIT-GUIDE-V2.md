# CatClaw story videos, edit guide v2 (educate first)

Status: **plan, 2026-12-24.** Replaces the "celebrate" framing in `VIDEO-ROADMAP.md`. Scope: CatClaw (NetClaw 2.2) only.
Transcripts of every clip and of the Nick Byrne meeting are in `~/.local/share/netclaw/video-work/transcripts/` (outside the repo,
mode 0700; the meeting file is marked PRIVATE because it contains other people's speech).

## 1. The teaching contract (every episode, no exceptions)

A viewer finishes an episode able to **explain one thing to a colleague**. Each episode must carry all six:

| # | Element | Rule |
|---|---|---|
| 1 | **One concept** | Said in one sentence on the opening card and again on the closing card. |
| 2 | **One metaphor** | From the metaphor bible (section 3). Introduced early, mapped on screen as a two-column table, then *broken honestly* ("where the analogy stops"). |
| 3 | **One diagram that builds** | Drawn in three.js/Blender step by step in time with the words. Never a finished picture dropped in. |
| 4 | **One table** | A comparison or a limits table (for example members vs border, protocol vs what it carries). Held on screen long enough to read. |
| 5 | **One receipt** | The real command output, HUD card or log line that proves the claim. Captured from the real switch, tagged LIVE / IN PROGRESS / PLANNED. |
| 6 | **One "try it"** | The exact command or click the viewer can repeat, plus a static "what to check" card (text only, no failure shown). |

Celebration is allowed only as a single closing sentence. **Nothing that breaks appears in any video or clip (John, 2026-12-24).** Stated limits
(reload untested, one turn at a time, 1792 MB, pyATS limited) are said in words over a working picture; no error, crash, failed answer or
stalled card is shown. If a feature does not work yet, it is left out or shown as a roadmap card, never faked.

Visual density target: a new visual idea every 8-12 seconds; no talking head longer than 20 seconds without a diagram, table or screen under it.

## 2. What to cut

| Cut | Where | Why |
|---|---|---|
| Holidays, "Merry Christmas", year-in-review, Boston/workshop/game-workshop plans | meeting 2141-2260 | not CatClaw |
| Fortinet/Poland video chat | meeting 166-238 | social, not NetClaw 2.2 |
| "holiday lockdown" as the reason ServiceNow is not built | clip 08 | say "no ServiceNow instance yet" |
| Desktop / Local Edge Studio app talk, distribution-app idea | meeting 1395-1580 | NetClaw Desktop is out of scope; log it as a roadmap idea only |
| Remarks about Cisco's own HTTPS server | meeting 908-920 | off-message; also unverifiable |
| Profanity | meeting 1904 | clean take only |
| Meeting logistics ("do you see my screen", echo, link not live) | meeting 3-130, 248-340, 978, 1745-1862 | noise |
| Other people's voices | whole meeting | Nick and the others are NetClaw co-maintainers and their reactions are wanted (John, 2026-12-24). Keep their **reactions and questions about CatClaw**; cut small talk. Before anything is published, John gets a one-line OK from each person in writing; until then it stays an internal cut |

## 3. Metaphor bible (one per episode, reuse the Network Quest city look)

| Concept | Metaphor | Where the analogy stops |
|---|---|---|
| Parent (host) switch / Border / Members | **A building**: the switch is the building and its plumbing; the Border is the front desk; members are specialists in locked rooms who only speak to the desk | rooms can be made hot or cold; real buildings do not |
| Members never talk to each other, outsiders never reach members | **Reception rule**: visitors only ever see the desk; the desk walks messages between rooms | the desk is also an AI |
| RISK = Border + members | **A department** with one front office | |
| iN2N vs eN2N (NCFED) | **Internal mail vs a diplomatic pouch**: pinned seals (keys), a list of what each embassy may request, every pouch logged | |
| 1792 MB budget, one turn at a time | **One kitchen, one cook**: the warmer is the head chef calling the next dish; a model turn is a big pan | a pan can overflow in real life, here the warmer refuses |
| Warmer (hot/warm/cold) | **Burners**: only so many fit; the next one lights when one cools | |
| Approval + audit + rollback | **Change at the counter with a receipt**: ask, sign, get a copy, can return it | |
| Switch is the winner (NetBox sync) | **Court of record**: the building's own meter beats the paperwork | |
| Telemetry feeds (syslog, traps, gNMI, RESTCONF) | **Four senses**: ears (syslog), alarm bell (traps), heartbeat monitor (gNMI stream), a polite question (RESTCONF) | |
| "A harness, not a model" (John, meeting 1729-1745) | **Racing car vs the engine**: the model is the engine; skills, MCP, memory, approval are the car | |
| Routing protocols | **Neighbours comparing maps**: OSPF = neighbours on one street sharing street plans; IS-IS = the same by a different dialect; EIGRP = a courier who only reports changes; BGP = diplomats between countries who agree borders by treaty (policy) | |

Rule: a metaphor appears on screen as a labelled table first, so nobody has to guess the mapping.

## 4. The series, on the ORIGINAL timeline (IDs and clip numbers kept, then expanded)

The original IDs from `VIDEO-ROADMAP.md` stay (T00, I00, S01-S13, D01-D04, A01). New material gets **sub-letters** (S07a...) or new
IDs (X, R, M) so nothing already referenced moves. "Clip" = the numbered files in `~/Desktop/NetClaw 2.2 Videos/`.

### 4a. Clip register (existing 01-12 unchanged; 13+ expanded)

| Clip | Slate | Content | State |
|---|---|---|---|
| 01-12 | I00-A ... S10 | as in `_MANIFEST.csv` | recorded |
| 13 | D02-C1 | 25 questions, `/chat`, Q1-11 | reserved by RECORDING-PLAN, to record |
| 14 | D02-C2 | 25 questions, `/chat/canvas`, Q12-16 | to record |
| 15 | D02-C3 | 25 questions, Slack via Itential NetClaw, Q17-25 | to record |
| 16 | D03-pre | pre-tour of `/edge`, `/chat`, viz (the 6:20 file `Movies/2026-12-24 13-13-42.mov`) | recorded, to number and copy in |
| 17 | M01 | Local Edge take: screen share of the live HUD and first chat (extracts only, see section 2) | recorded, extracts only |
| 18 | S07-A | routing: host/FRR/NetClaw overview voice | to record after protocols are verified |
| 19-23 | S07-B..F | routing receipts, one per protocol: BGP, OSPF, EIGRP, IS-IS, LLDP (screen drives) | to record |
| 24 | X01 | federation live demo | to record |
| 25-27 | D01, D03, D04 | HUD drive, live URL tour, day of events | to record |
| 28-29 | T00-2..3 | trailer lines (RECORDING-PLAN section D) | to record last |
| 30 | A01 | anatomy | last |
| 31+ | R- / P- | new pick-ups, overdubs (naming `31_OD-S02_vlan-3999`) | as needed |

### 4b. Episodes keyed to the original IDs

| Original ID | Title | Teach in one line | John's audio (clip) | New visuals to build | Status |
|---|---|---|---|---|---|
| **T00** | Trailer | The brain moves in | 03 + lines in 28-29 | cinematic C9300 rack, container lighting up, Border opening | mixed |
| **I00-A/B** | NetClaw today | An *agent* lives in the switch; ground rules | 01, 02 | 2024 -> 2026 timeline, model-vs-agent loop (reason, act, observe); three forbidden verbs; who-wins table | LIVE |
| **S01** | Sandbox, repo, credentials | Reserve, VPN, clone, `.env` names only | 04 | real DevNet screenshots (`SHOT-LIST.md` A, C), flow diagram | LIVE |
| **S02** | Prepare the parent switch | What the host must offer | 05 + overdubs | **App Hosting diagrams**: IOx, AppGig trunk, vNIC, SSD, SVI .1 / container .2, VLAN **3999** /29; checklist with the `show` for each | LIVE |
| **S03** | Install phase by phase | One resumable script, stops at the first failed gate | 06 | phase rail, 5-host egress allow list path | LIVE |
| **S04** | The RISK that ships | Who does what, who may talk to whom | 07 + meeting 347-380 | building metaphor, members table, memory bar | LIVE |
| **S05** | Add your own member | Five-step process | 08 | process diagram, budget calculator; ServiceNow labelled PLANNED | LIVE process |
| **S06** | Border features | iN2N inside, eN2N (NCFED) outside, login | 09 | pouch metaphor, identity format `AS<asn>-<router-id>`, grants table | iN2N LIVE, eN2N IN PROGRESS |
| **S07** (expanded) | Local protocols | The switch becomes a router, NetClaw its neighbour | clips 18-23 | section 5 | IN PROGRESS |
| **S08** | Feeds and telemetry | Four senses | 10 + meeting 425-435 | four-channel diagram, gNMI paths table | LIVE (NETCONF, SNMPv3 not shown) |
| **S09** | Members in depth | Why four small specialists | 11 + meeting 450-545 | question -> source -> answer strips, NetBox before/after table | LIVE |
| **S10** | The four URLs | Four windows, one agent | 12 + 16 + 17 | annotated screenshots, which-URL-for-which-job table | LIVE |
| **S10b** (new) | Resource reality | Why one turn at a time | 07 pieces + 17 | HUD memory chart (pyATS 33%, peak 595) against the 1792 MB line | LIVE |
| **X01** (new) | Federation live demo | Default deny, every call audited | 24 | peer list, one call each way, the audit line | after grants tested |
| **D01-D04** | Drives | Real, unscripted | 25-27, 13-15 | minimal edit | LIVE |
| **D02** | The 25 questions | Real answers, each tagged with its source | 13-15 | colour tag per answer: live read vs member | to record |
| **S11-S13** | VS Code, Mobile, Slack | roadmap cards only | none | roadmap card, never a demo | PLANNED |
| **A01** | Anatomy of a NetClaw | HEARTBEAT, SOUL, IDENTITY, USER, memory | 30 | file-to-organ diagram | last |

**Excluded (they break):** the chat that was blocked by an unsupported model pin (meeting 880-1060), the pyATS member not firing
(2122-2139), the "rejected" moment (878), stalled cards and the missing Tokenomics section. Use only takes where the answer lands.
The first working answer is meeting ~1886-1960 (and only if that clip is clean); otherwise re-record after the fixes.

### Reaction cutaways (co-maintainers)
Short (3-8 s), placed right after a receipt lands (HUD live data, first real answer), never as applause: the reaction must *add* a
question or a point ("what about X?"). Candidate moments from the transcript: the HUD/telemetry reveal (meeting ~387-760), the
"harness, not a model" framing (~1729-1745), and the first real chat answer (~1886-1912). Face and voice per person need written OK.

## 5. S07 expanded: routing simulation, FRR x3 <-> Host <-> CatClaw

Reality check from the repo and the live session (do not narrate beyond this until verified):

* Host (parent) = Catalyst 9300, AS **65020**, link subnet **172.31.254.0/29** on VLAN **3999**, switch **.1**.
* NetClaw Border = **.2**, AS **65010**, read-only neighbour speakers (BGP, OSPFv2, IS-IS, EIGRP), never installs routes, never redistributes.
* **Open point:** the repo handoff describes one `frr_lab` app with VRFs RED/BLUE/GREEN, while a live session was splitting it into three apps (one per protocol). Confirm which one "FRR x3" means before storyboarding S07a.
* FRR: the earlier single `frr_lab` (AS 65100, .3) is being split into **three** FRR apps, one per protocol (`frr_ospf`, `frr_eigrp`, `frr_isis`)
  with BGP neighbours planned as **65101 (.3), 65102 (.4), 65103 (.5)**. This is being built by another session right now: tag **IN PROGRESS**.
* Already proven (2026-12-24, `PROTOCOL-EVIDENCE-BGP-OSPF.md`): BGP Established and OSPF FULL between switch and the single FRR; data plane ping 100%.
* Dropped: VXLAN (kernel on this switch has no `vxlan` link type). Say so in one honest line.
* Not shown until verified: NetClaw Border adjacencies, EIGRP, IS-IS neighbours, VRF-per-protocol.

| ID | Title | Teach | Visual build (three.js + Blender) | Receipt to capture |
|---|---|---|---|---|
| S07a | One link, four conversations | A router is neighbours + maps + a decision rule | top-down map: three FRR "towns" around the host "crossing", NetClaw as an observer on a balcony; packets as lanterns | `show ip bgp summary`, `show ip ospf neighbor` |
| S07b | Underlay and overlay | OSPF finds each other; BGP agrees what to announce | two layers lifted apart; OSPF floods LSAs (ripples), BGP sends UPDATEs (letters) | Evidence file sections, Established timers |
| S07c | Who wins a route | Administrative distance | tug-of-war bar: connected 0, EIGRP 90, OSPF 110, IS-IS 115, eBGP 20 shown in a table; one prefix per protocol so none can hide | RIB showing `B>*` vs `O` for the same prefix |
| S07d | NetClaw as neighbour | Passive collector, never injects | the observer reads, the write tools greyed out; a "what NetClaw may do on this link" table | `protocol_summary`, `bgp_get_peers` |


## 5b. Quality gate: nothing that breaks

Content: every receipt is re-run on the live system the day of capture; a clip with an error line, a spinner that never resolves, a red
card, an empty panel or a failed answer is not used. Take again, or cut to the diagram.
Technical (checked by script before any master is accepted): plays end to end; no frozen or dropped frames; audio peaks under -1 dBFS,
no clipping, no gaps over 250 ms; captions in sync with the SRT; no black frames outside intentional fades; correct 1920x1080/30 fps
stereo; SHA256 recorded; and a full watch-through by John before release. Nothing is published without his go-ahead.

## 6. Production kit (reuse, do not reinvent)

* Voice: Kokoro (`af_heart`) via `Studio/narrate.py`, connective tissue only; John's voice leads.
* Mix: `Studio/mix.py` and `audio_finish.py`; duck music under voice; UI SFX from the real clicks in the recordings.
* Picture: `Studio/picture.py`, `master.sh` (1920x1080, 30 fps, stereo, captions burned in, SRT beside, SHA256 list).
* Blender: one `.blend` per scene in `Studio/blender/` style (new names `K01...`); three.js scenes extend `/edge/viz` assets.
* Score: **original** orchestral, John Williams-*style* (leitmotif for CatClaw, brass fanfare for the trailer). I will not use his music or sound-alikes of a specific piece; I can write cues as MIDI/score and render with free soundfonts, or you supply a licensed bed.
* Captions + a "term of the scene" lower third (first use of each acronym: BGP, OSPF, IOx, gNMI, RISK).

## 7. Overdub and fix list (add to `RECORDING-PLAN.md` section B)

| Clip | Heard | Fix |
|---|---|---|
| 05 | "VLAN 399" | "3999" (already planned) |
| 07 | "480 megabits" | "480 megabytes" (already planned) |
| 05 | "Pi ETS", "RESTCOMP", "Net conference conf" (ASR errors, not John) | none, check captions by hand |
| 08 | "holiday lockdown" | re-say: "there is no ServiceNow instance yet" |
| 09 | "potential border" | say "the Itential gateway border" |
| 12 | "ed slash vis" | "slash edge slash viz" (captions must read `/edge/viz`) |
| 04 | "Net claw 2.2 branch" | confirm which branch is public before saying it |

## 8. What I need from you

1. **Reactions**: you said the co-maintainers' reactions are welcome. I need to hear the meeting audio to find them (my transcript mostly caught you), so tell me roughly where the best reactions are, or I will mark candidates by loudness/turn-taking for you to approve. Ask each person for a written OK before release.
2. **Screenshots**: see `SHOT-LIST.md` (DevNet, App Hosting docs, setup). I can only capture a window you have put on screen.
3. **Which page of Cisco's App Hosting docs** you want shown (I will not guess URLs).
4. (Dropped: no break-it-on-purpose episode.)
5. Score: decided, no score exists, so I compose an **original** orchestral score (theatrical, leitmotif-driven, not a copy of any existing piece). You approve cues by ear before any is used.

## 9. Score toolchain (installed 2026-12-24)
fluidsynth 2.6.4 (Homebrew) + GeneralUser GS v2.0.3 at `~/.local/share/netclaw/video-work/soundfonts/gugs/` (licence file and SHA256 beside it;
free for private and commercial music; the author cannot fully vouch for the origin of every sample, noted for release review).
Cues are written as MIDI (mido, in a venv) and rendered to 48 kHz WAV, then mixed by `Studio/mix.py`. Honest limit: a general-MIDI bank
sounds like a good demo, not a recorded orchestra. For the final trailer, a better sample library or live players can replace it without
changing the cues.
