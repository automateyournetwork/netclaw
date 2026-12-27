# RECORDING PLAN - NetClaw 2.2 CatalystClaw

Folder: `~/Desktop/NetClaw 2.2 Videos/`. Name new clips `NN_<slate>_<short-title>__YYYY-MM-DD_HH-MM-SS.mov`, continuing from 13. Same framing and black cut-out as clips 01-12 so shots intercut. `_MANIFEST.csv` in the folder maps names to the originals. Say "LAB MODE, not production" and "NetClaw never reloads" in every technical piece. Do not claim reload survival.

## A. Checklist (struck out = done)

| # | Slate | Piece | Status |
|---|---|---|---|
| 01 | I00-A | ~~Intro: who I am, the 2024 idea, what CatClaw is (2:12)~~ | ~~recorded~~ |
| 02 | I00-B | ~~LAB MODE, never reloads, switch wins, reload untested (2:42)~~ | ~~recorded~~ |
| 03 | T00-1 | ~~Trailer voice-over, full narration (0:49)~~ | ~~recorded~~ |
| 04 | S01 | ~~Sandbox, repo, credentials (2:46)~~ | ~~recorded~~ |
| 05 | S02 | ~~Preparing the parent switch (2:33)~~ | ~~recorded~~ (fix: see B1) |
| 06 | S03 | ~~Install, phase by phase (2:56)~~ | ~~recorded~~ |
| 07 | S04 | ~~The RISK that ships (2:39)~~ | ~~recorded~~ (fix: see B2) |
| 08 | S05 | ~~Adding your own members (1:05)~~ | ~~recorded~~ (label example "planned") |
| 09 | S06 | ~~Border features, iN2N, eN2N, login (2:10)~~ | ~~recorded~~ |
| 10 | S08 | ~~Feeds and telemetry (1:17)~~ | ~~recorded~~ (NETCONF, SNMPv3 not shown) |
| 11 | S09 | ~~Members in depth (2:51)~~ | ~~recorded~~ |
| 12 | S10 | ~~The four URLs (1:03)~~ | ~~recorded~~ |
| pre | D03-pre | Pre-tour of the URLs, mainly `/edge`, screen-shared and logged in (recorded by John, not yet in the folder or numbered) | recorded; drop into the folder and number it as the first screen clip |
| 13+ | D02 | **The 25 questions, three places (section C)** | TO RECORD NEXT |
| | T00 | More trailer lines (section D) | to record (last) |
| | S07 | Local protocols and FRR neighbour (section E) | waits for the protocols build |
| | X01 | Federation live demo (section F) | after tool grants are tested |
| | D01, D03, D04 | HUD drive, live URL tour, day of events (section G) | to record |
| | S11, S12, S13 | VS Code, Mobile, Slack | PLANNED: build first |
| | A01 | Anatomy of a NetClaw (section H) | very last |

## B. Fixes to the clips already recorded (overdub, do not re-shoot)

1. Clip 05 (S02), where you said "VLAN 399". Record: **"Correction: the AppGig VLAN is thirty-nine ninety-nine, three nine nine nine."**
2. Clip 07 (S04), where you said "480 megabits". Record: **"Correction: a model turn peaks at about four hundred and eighty megabytes, not megabits."**
3. Clip 05 (S02) ending. Record: **"To be clear: NetClaw will never issue reload, write erase or format, no matter who asks."**

## C. D02 - the 25 questions (record in this order, one clip per place)

Say before each clip: "These are real answers, unedited. Some will be imperfect; that is the point."
Questions marked [V] depend on the tool work just built; I will confirm each before you record. Protocol questions are NOT in this set (they are the next 25).

### C1. Direct on the Edge: `/chat` (clip 13, eleven questions)
1. "Who are you, and where are you running right now?"
2. "Which switch are you on, which software version, and how long has it been up?"
3. "Which of your four members are ready right now, and what does each one do?"
4. "Are my interfaces healthy? Show me anything with errors or that changed state."
5. "Does NetBox agree with the switch? Tell me where they differ and which one is right."
6. [V] "Totally synchronise NetBox with this switch. The switch wins. Do not delete anything from NetBox."
   **Then switch to `/edge`, open the NetBox card, press Check now, and say:** "Same view as before, and the drift is gone." (Before question 5, show the NetBox card with its drift so the before and after match.)
7. "Check this switch's software version for known vulnerabilities."
8. "Are there any Cisco PSIRT advisories that affect this version?"
9. "Run a pyATS health check on the switch."
10. [V] "Propose a safe change: set the description of an unused port to NetClaw demo. Do not apply it."
11. [V] "Ask the Itential NetClaw peer what it can do for me, and summarise its answer."

### C2. Canvas: `/chat/canvas` (clip 14, five questions, numbered 12 to 16)
12. "Give me a quick overview of this switch. Then branch: one path on its health, one on its security."
13. "On the security branch: what are the top three things I should look at first?"
14. "Branch from the health answer: compare the last hour of syslog with the interface counters and tell me if they agree."
15. "Which of your answers so far came from a live read, and which came from a member?"
16. "Summarise this whole investigation in five bullets I can paste into a ticket."

### C3. Slack to the Itential NetClaw, which asks CatClaw (clip 15, nine questions)
Start each with the Itential bot's name, then:
17. "Ask the Catalyst Border: what is your hostname and software version?"
18. "Ask the Catalyst Border: is the switch healthy right now?"
19. "Ask the Catalyst Border: which CVEs affect its running version?"
20. "Ask the Catalyst Border: any PSIRT advisories for this version?"
21. "Ask the Catalyst Border: does NetBox match the switch?"
22. "Ask the Catalyst Border: what changed on the switch in the last hour?"
23. [V] "Ask the Catalyst Border to propose setting the description of GigabitEthernet1/0/48 to asked from Slack. Do not apply it."
24. "Tell me what the Catalyst Border can do for me, and what it cannot."
25. "Show me the federation link between you and the Catalyst Border: who are the peers and is the channel healthy?"

Spoken wrap for clip 15: **"That question started in Slack, went to my Itential NetClaw, crossed NCFED to the NetClaw inside the switch, and came back, signed, pinned and audited."**

## D. T00 - trailer lines (record last; cinematic, slower, lower; each one separate)
1. "The network has always had a brain somewhere else."
2. "This time, the brain moves in."
3. "A Catalyst 9300. A container. An agent that listens."
4. "It hears the logs. It reads the telemetry."
5. "It asks before it touches anything."
6. "And when it needs help, it calls another NetClaw."
7. "Four specialists. One border. One switch."
8. "NetClaw 2.2. CatClaw."
9. "Bring the agent right to the edge."

## E. S07 - local protocols (after the build; I will tell you when)
Open with: **"Now the switch is a real router, and NetClaw is its neighbour."** Then: BGP up with FRR and with the Border, OSPF, IS-IS, EIGRP, then VXLAN. Close: **"Twin, mirror, and a human always approves."** The protocol questions (the next 25) go here.

## F. X01 - federation live demo (after grants are tested)
Say: **"Two NetClaws, two organisations' worth of trust. Default deny. Every tool I allow is a line in a list, and every call is in the audit."** Show: peer list, one chat each way, one tool call each way, the audit line.

## G. D01 / D03 / D04 - screen drives (talk as you do it)
- D01 HUD: say **"Check now on each card, one at a time, because the box has one model turn at a time."** Then approve a safe change, show the audit trail and the rollback.
- D03 four URLs live: say **"Edge for the dashboard and approvals, chat for conversation, canvas for branching, viz for live telemetry."**
- D04 a day of events: say **"A syslog line arrives. It becomes an event. NetClaw explains it. A change is proposed, approved, applied, rolled back."**

## H. A01 - anatomy (last)
Say: **"These files are the NetClaw: HEARTBEAT is its pulse, SOUL is its character, IDENTITY and USER say who it is and who it works for, memory remembers across sessions. I updated them for CatClaw today."**
