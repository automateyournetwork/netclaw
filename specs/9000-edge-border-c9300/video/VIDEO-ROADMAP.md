# NetClaw 2.2: CatalystClaw — video series roadmap and estimate

Status: **plan, 2026-12-24**. Nothing here is rendered yet. Estimates assume the Network Quest pipeline
(`~/Movies/Network Quest Trailers/Studio`): captured gameplay/screen footage, Blender, three.js scenes,
local Kokoro narration, music/SFX mix, FFmpeg masters at 1920x1080, 30 fps, stereo.

> **2026-12-25 revision:** new episodes S14-S17, the rebuilt theatrical trailer, the Blender asset list and the multimodal tour are in
> `TRAILER-AND-TOUR-REVISION-20261225.md`. Where it differs from this file, it wins.

## 0. What you asked, and the short answers

| Question | Answer |
|---|---|
| Can John's recordings be woven in, not just inserted? | Yes. Plan in section 3: John's audio drives the edit (voice-led pacing), his image is keyed off the green screen and placed *inside* the 3D/three.js scenes, his words become on-screen callouts and chapter cards, and Kokoro narration only fills what he does not say. |
| Does a green screen help? | Yes, for episodes where John is composited into scenes (trailer, intro, anatomy, roadmap bumpers). It is not needed for screen-driving demos. Files are on the Desktop: `NetClaw-GreenScreen-4K.png` (virtual/flat background, chroma green #00B140) and `NetClaw-GreenScreen-FramingGuide.png` (framing guide). Notes on lighting in the scripts file. |
| Trailer 3-4.5 min, intro 5-7 min, series parts 3-6 min each? | Yes: section 2 lists 1 trailer, 1 intro, 13 series parts, 4 demo/real-driving videos and 1 anatomy video, with durations and effort. |
| Scripts and recording guide? | `JOHN-RECORDINGS-SCRIPTS.md` (same folder): slate IDs, what to say, must-say facts, clarifications, what to show. |

## 1. Truth rule for every video

Each episode carries a status tag, and the narration must match it:

* **LIVE** = built and verified against the real Catalyst 9300 (C9300-48T, IOS-XE 26.02.01) on 2026-12-24.
* **IN PROGRESS** = being built or verified now (federation).
* **PLANNED / TBD** = not built (protocols, VS Code, Mobile, Slack). Show a roadmap card, never a fake demo.

Not claimed anywhere: *survives a reload*. The reload test was not completed: the DevNet sandbox reset the switch
configuration itself, so the claim is unproven. Say what happened (section 5 of the scripts file).

## 2. The programme

Duration targets are finished-cut lengths. "Eff" = estimated production effort once footage exists
(capture + edit + voice + mix + QA), in hours. "Dep" = what must be true before it can be shot.

### 2a. Headline pieces

| ID | Title | Length | Status of subject | Eff | Dep |
|---|---|---|---|---|---|
| T00 | **Trailer: CatalystClaw** (theatrical) | 3:00-4:30 | mixed | 22 | needs best shots from every part; shoot last |
| I00 | **NetClaw today** (standalone intro) | 5:00-7:00 | LIVE | 16 | none beyond recorded footage |

### 2b. The blow-by-blow series (3-6 min each)

| ID | Title | Length | Status | Eff | Dep |
|---|---|---|---|---|---|
| S01 | The sandbox, the repo, the credentials (clone, `.env`, DevNet Catalyst reservation) | 4:00 | LIVE | 8 | none |
| S02 | Preparing the parent switch (IOx, app-hosting, AppGig VLAN, Guest Shell, SSH/RESTCONF, signature verification, certificates, time) | 6:00 | LIVE | 12 | none |
| S03 | The Catalyst install, phase by phase (`catalyst_edge_rebuild.py`: preflight, base, image, install, settings, arp, tunnel, health, gnmi, risk, narrow, verify) | 6:00 | LIVE | 12 | none |
| S04 | The RISK that ships with it (Border + CVE, PSIRT, NetBox, pyATS members; the 1792 MB budget; one-at-a-time buttons) | 5:00 | LIVE | 10 | none |
| S05 | Adding your own member claws (limits, admission, the process; example: a ServiceNow member) | 5:00 | LIVE process, example PLANNED | 10 | build the example or show it as a worked template |
| S06 | Border features: iN2N, eN2N federation, login (local, TACACS+, RADIUS), the URLs (brief) | 5:00 | iN2N LIVE, eN2N IN PROGRESS, TACACS+/RADIUS code present (show config only) | 10 | federation result |
| S07 | Local protocols on the parent: autodetect, peer, twin/mirror (BGP, OSPF, IS-IS, EIGRP, VXLAN; FRR as the neighbour) | 6:00 | BGP, OSPF, IS-IS LIVE (2026-12-25); EIGRP, VXLAN, LLDP to confirm | 16 | confirm remaining protocols |
| S08 | Feeds and telemetry: syslog, gNMI, RESTCONF, NETCONF, SNMPv3 | 5:00 | syslog, SNMP traps, RESTCONF, gNMI LIVE; NETCONF and SNMPv3 to be confirmed in the demo | 10 | confirm NETCONF/SNMPv3 before shooting |
| S09 | The members in depth: pyATS (limited), CVE, PSIRT, NetBox (switch is authority; push/pull) | 6:00 | LIVE (NetBox push/pull card not yet shipped: show pull via change engine, push as TBD) | 12 | NetBox card push |
| S10 | The four URLs: /edge, /chat, /chat/canvas, /edge/viz | 4:30 | LIVE | 8 | none |
| S11 | VS Code | 3:00 | PLANNED | 6 | build |
| S12 | Mobile | 3:00 | PLANNED | 6 | build |
| S13 | Slack (needs egress approval first) | 3:00 | PLANNED | 6 | owner approval of egress widening + build |

### 2c. Real, unscripted "watch me drive it" videos

Real screen recordings of the primary NetClaw being driven; no composited actors, minimal edit.

| ID | Title | Length | Status | Eff | Dep |
|---|---|---|---|---|---|
| D01 | Driving NetClaw from the HUD | 5:00 | LIVE | 6 | none |
| D02 | Driving NetClaw from /chat (the 25 questions) | 6:00 | LIVE | 8 | the 25 questions run and logged |
| D03 | Exploring the four URLs live | 5:00 | LIVE | 6 | none |
| D04 | A day of events: syslog to alert to GAIT to rollback | 5:00 | LIVE | 6 | none |

### 2d. Anatomy

| ID | Title | Length | Status | Eff | Dep |
|---|---|---|---|---|---|
| A01 | **Anatomy of a NetClaw**: heartbeat, soul, memory, skills, identity (`HEARTBEAT.md`, `SOUL.md`, `IDENTITY.md`, `USER.md`, memory MCP) | 6:00 | LIVE | 12 | **re-shoot / refresh at the very end** (see 4) |

### 2e. Totals

| Group | Count | Finished runtime | Effort (h) |
|---|---|---|---|
| Headline (T00, I00) | 2 | 8:00 - 11:30 | 38 |
| Series S01-S13 | 13 | about 62:30 | 126 |
| Demos D01-D04 | 4 | about 21:00 | 26 |
| Anatomy A01 | 1 | 6:00 | 12 |
| **Total** | **20** | **about 1 h 40 min** | **about 200 h of production** |

Effort is dominated by capture and QA, not by rendering. About 60% of it can run in parallel (Blender and Kokoro
renders overnight). Realistic calendar: 3 weeks for LIVE items, with PLANNED items released as the features ship.

## 3. How John's footage becomes part of the film

1. **Voice-led edit.** Transcribe every take (local Whisper), cut to the sentence level, build the timeline on John's
   words; the music is ducked under him; Kokoro only narrates connective tissue John did not say.
2. **Key him into the scenes.** Chroma-key against the green screen and place him *in* the three.js `/edge/viz` scenes,
   on the Blender "switch in a rack" set, and beside the live HUD, with matched colour grade and a soft shadow.
   A few shots use him as a half-transparent presence over the packet flow.
3. **Words become picture.** Pull key phrases from the transcript as animated callouts; numbers (1792 MB, 4 members, 486 YANG
   models) become kinetic type; every technical claim gets an on-screen receipt (the command output or the HUD card).
4. **Match cuts.** End on a gesture or a word and start the next shot on the same beat in a different place (John points, the
   camera in the three.js scene points the same way).
5. **Layered audio.** John's voice (cleaned), room tone, UI SFX on real clicks (taken from the captured sessions), a restrained score;
   trailer uses stings and risers; the series uses a lighter bed.
6. **Receipts.** The same rule as Network Quest: captions burned in, SRT beside, SHA256 list, QR checks on end cards.

Technical fit: record John at 4K 30 fps (downscale to the 1080p masters), 48 kHz mono audio on a close mic, a 10 s room-tone
clip at the start of every session, a clap or slate-name sync at the head of every take.

## 4. Closing the loop: update the anatomy at the very end

The main work loop ends with a **refresh of the NetClaw self-description** so the final videos match the final product:

1. update `HEARTBEAT.md`, `SOUL.md`, `IDENTITY.md`, `USER.md` (and the memory index) with the Catalyst Edge Border facts;
2. re-capture A01 (and the S10 URL tour) from the finished system;
3. rebuild the trailer last so every shot is from the final build.

Task ids are in `tasks.md` (T098, T099).

## 5. Build order and what blocks what

```
LIVE now: I00, S01-S04, S08(parts), S09(parts), S10, D01-D04, A01
After federation (in progress): S06 eN2N segment
After protocols are built: S07
After NetBox card push: S09 push segment
After owner decisions + builds: S05 example member, S11, S12, S13
Last: A01 refresh, T00 trailer
```

## 6. Open questions for John

1. Is the footage already recorded? If yes, give me the folder and I will map each take to a slate ID; the scripts file works as a
   shot list either way. If not, record in the order in the scripts file (LIVE items first).

   they will be on desktop/NetClaw_Videos

2. Music: continue with the Network Quest score and Kokoro voice, or a different bed for NetClaw?
More theatrical John Williams style but yes 

3. Branding: use "NetClaw 2.2: CatalystClaw" as the series title card?
Yes please 

4. Publishing: nothing is uploaded or published without your explicit go-ahead (release gate).
agred but you will make a new NetClaw 2.2: CatalystClaw playlist and such and populate it with the finals

## Recording status

See `RECORDING-PLAN.md`.
