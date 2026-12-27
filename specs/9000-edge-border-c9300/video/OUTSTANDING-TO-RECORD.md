# Outstanding to record (as of 2026-12-24, evening)

Rule: only working behaviour is recorded. Re-run each receipt the same day. LAB MODE, never reload.

## 1. Overdubs on clips already recorded (voice only, a few seconds each)
| # | Over clip | Say |
|---|---|---|
| 1 | 05 (S02) | "Correction: the AppGig VLAN is thirty-nine ninety-nine." |
| 2 | 05 (S02) | "NetClaw will never issue reload, write erase or format, no matter who asks." |
| 3 | 07 (S04) | "A model turn peaks at about four hundred and eighty megabytes, not megabits." |
| 4 | 08 (S05) | "There is no ServiceNow instance yet" (replaces the holiday-lockdown line) |
| 5 | 09 (S06) | "the Itential gateway Border" (replaces "potential border") |
| 6 | 12 (S10) | "slash edge slash viz" |

## 2. New voice-to-camera / voice-over
| Clip | ID | What | Depends on |
|---|---|---|---|
| 18 | S07-A | Routing overview: "Now the switch is a real router, and NetClaw is its neighbour." | protocols verified |
| 24 | X01 | Federation: "Two NetClaws... default deny... every call in the audit." | grants tested |
| 28-29 | T00 | Trailer lines 1-9 (cinematic, slower, lower; one per take) | record last |
| 30 | A01 | Anatomy: HEARTBEAT, SOUL, IDENTITY, USER, memory | files updated for CatClaw |
| new | S10b | Resource reality voice-over (one turn at a time, 1792 MB, warmer) | none, can record now |
| new | all | A closing "try it" line per episode (the exact command or click) | none |

## 3. Screen recordings (real system, nothing breaks)
| Clip | ID | What | Depends on |
|---|---|---|---|
| 13 | D02-C1 | `/chat`, questions 1-11 | the [V] tools confirmed; model pin supported by OpenClaw; members firing |
| 14 | D02-C2 | `/chat/canvas`, questions 12-16 | same |
| 15 | D02-C3 | Slack via Itential NetClaw, questions 17-25 | Slack tokens in `.env` (deferred by owner) |
| 16 | D03-pre | the 6:20 pre-tour file: number and copy in | none |
| 17 | M01 | extract only the clean live HUD/telemetry moments from the Local Edge take | consent, section 6 |
| 19-23 | S07-B..F | BGP, OSPF, EIGRP, IS-IS, LLDP receipts | all neighbours up; FRR image/layout settled |
| 25 | D01 | drive the HUD, approve a safe change, show audit and rollback | none |
| 26 | D03 | live four-URL tour | all cards green |
| 27 | D04 | a day of events: syslog -> event -> explain -> change -> approve -> rollback | none |
| new | S01 | DevNet portal, reservations, VPN state (real screenshots) | window on screen |
| new | S02 | Cisco App Hosting doc pages | URLs from John |
| new | S10 | one clean, all-green screenshot per URL | cards green |

## 4. New cards to build, then capture (visual cards on `/edge` and `/edge/viz`)
| Card | Why it is needed | Status |
|---|---|---|
| Protocol neighbours card (BGP / OSPF / EIGRP / IS-IS / LLDP: state, up-time, prefixes) | S07 receipts | not built |
| Per-VRF cards (RED / BLUE / GREEN) | S07, idea added by owner | needs design |
| Routing map view in `/edge/viz` (host, FRR neighbours, Border as observer) | S07 hero shot | not built |
| NetBox push card ("push intent to switch") | S09 push segment | not shipped (pull exists) |
| Tokenomics card (tokens per model, per member) | John asked for it | built (2026-12-25) |
| One-step Model box (drop-down to swap models) | John asked for it | built in lab mode (needs privilege 15) |
| Opt-out peering toggles (per protocol and overall, default on, audited) | S07 | not started |
| Chat copy/paste keys | tidy before D02 | open |

## 5. New title/explainer cards to produce (my side, not recorded)
Series title card "NetClaw 2.2: CatalystClaw" and per-episode: concept card, metaphor map table, "where the analogy stops",
"what to check" card, term-of-the-scene lower thirds (IOx, AppGig, gNMI, BGP, OSPF, IS-IS, EIGRP, LLDP, RISK, NCFED),
LIVE / IN PROGRESS / PLANNED tags, roadmap cards for S11 (VS Code), S12 (Mobile), S13 (Slack).

## 6. Not a recording, but blocking
- Written OK from Nick and the others for any of their audio or face (they are co-maintainers; reactions wanted).
- Confirm "FRR x3" means three VRFs or three apps.
- Release is held until John watches the full cut and says go.

## 7. Added 2026-12-25
New cards and views to capture: Time and NTP (and the time bridge), Border container, Timeline, Why? drawer, Layer 2 stability, Cables/optics/power, Queue statistics, Control plane, Logins/certs/licence, Trends, NetFlow/QoS cards and viz panels. See `ASTRA-VIDEO-WEB-CAPTURE-FOOTAGE.md` W17-W30 and `TRAILER-AND-TOUR-REVISION-20261225.md`.
