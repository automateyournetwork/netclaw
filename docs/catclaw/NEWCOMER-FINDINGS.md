# Newcomer read-through, 27 December 2026 (findings only, nothing applied)

Read: `docs/catclaw/README.md`, `docs/EDGE-SLACK.md`. Order: most important first. "Evidence" says why; please check before changing.

## A. Out of date or wrong
| # | Where | Finding | Suggested change |
|---|---|---|---|
| 1 | README, roadmap (line 599) | "Slack for CatClaw: Deferred by the owner" | It runs: direct questions and answers in Slack on 27 Dec 2026. Move to "What you get" (Verified live) and link EDGE-SLACK.md |
| 2 | README, line 26 | "Screenshots coming with the 2.2 recording pass" | Replace with the video playlist and a link to VIDEOS.md |
| 3 | README, lines 66 and 590 | NetBox push/pull "mostly offline-tested", "not yet seen against a real NetBox" | 26 Dec: 11 differences pushed to a real NetBox, then one push and one pull (Episode 8). Check and update both lines |
| 4 | README, lines 65 and 511 | Change workflow verified on the "first sandbox" | Propose, approve, apply, verify and roll back also ran on this switch on 27 Dec (Episode 19) |
| 5 | README, lines 71 and 474 | VS Code "not verified against a real switch or with a live model" | Compare with the recordings for Episode 16, then update |
| 6 | README, lines 60, 61, 62 | Why?, Ask, Timeline and health colour: "built, tested offline" | All of them were filmed on the live page (Episodes 11, 13, 17). Check and update |
| 7 | README, line 245 | `git checkout 9000-edge-border-c9300` | Wrong as soon as 2.2 is on main. Use the release tag |
| 8 | README, lines 10, 13, 585 | "NetClaw 2.2 candidate" | Decide the wording on release day. Keep "one platform, lab mode, not yet qualified for production" |
| 9 | README, line 619 | quickstart.md names an install script that does not exist | Fix quickstart.md instead of explaining it here |

## B. A newcomer gets stuck here
| # | Where | Finding | Suggested change |
|---|---|---|---|
| 10 | README 4 | No sign of how long it all takes | Add one line: image push 9 to 15 minutes, Risk phase about 25 minutes, plus the VPN must stay connected |
| 11 | README 4 | `.env` is needed before the first command, but there is no example file | Add a ready example with names and empty values |
| 12 | README 4 | "Python 3.12 with paramiko scp ..." has no command | Give the two commands: make a virtual environment, install the packages |
| 13 | README 4.3 | Which model and which key? The tunnel example allows only `api.anthropic.com` | Say what to add for another provider, at both ends |
| 14 | README 3.4 | `.env` table lacks the Slack names | Add them, or link to EDGE-SLACK.md |
| 15 | README 4 | Two kinds of restart are not told apart | A PROCESS restart does not read `edge.env` again; a full app stop and start does. This cost an hour on 27 Dec. State it wherever a setting changes |
| 16 | README 4.4 | After every app restart people must sign in again and the page needs a few minutes to settle | Say so, with the measured times |
| 17 | README 11 | No row for "I changed a setting and nothing happened" | Add it (see 15) |
| 18 | README 11 | No row for "Slack does not answer" | Messages tab on? bot invited? full restart after new keys? tunnel allows Slack? |

## C. EDGE-SLACK.md (rewrite proposed; the author of this list will write it once the open-channel setting exists)
| # | Finding |
|---|---|
| 19 | Step 5 is missing (the list jumps from 4 to 6) |
| 20 | App Home, Messages tab: "Allow users to send messages from the messages tab" is not mentioned. Without it a direct message cannot be typed |
| 21 | `/invite @CatClaw` in the channel is not mentioned |
| 22 | "Direct messages work for listed users anyway" contradicts "off unless `NETCLAW_EDGE_SLACK_DMS=1`" |
| 23 | "The agent can read and propose" contradicts "Read only: refuses propose" |
| 24 | After adding a scope or event the app must be reinstalled to the workspace; not mentioned |
| 25 | "The first answer takes up to a minute": measured on 27 Dec about 94 s (complete answer, 11:05 local) and about two minutes for the first direct message |
| 26 | "On it..." is no longer the text that is posted |

## D. Privacy, please decide
| # | Finding |
|---|---|
| 27 | README line 149 prints the lab addresses. They are private DevNet addresses, but the release notes ask people not to publish addresses. Placeholders would be consistent |
