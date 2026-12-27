# Ready-to-record check (run when John says the new image is up)

Read-only. Nothing is changed, restarted or approved to run this check. Verdict is **READY** only if every row passes on the first
launch of the new image, with no manual nudging. Any fail = **NOT READY**, with the row, the evidence and the owner of the fix.

| # | Check | Pass means | How (read-only) |
|---|---|---|---|
| 1 | Fresh launch | uptime of the app is minutes, not hours; no restart loop | `show app-hosting list` and `detail`; process uptime on `/edge` |
| 2 | Parent healthy | IOx services Running; no stuck IOxman | `show iox` |
| 3 | `/edge` loads, signed in with switch credentials | page renders, no error banner | HTTPS GET + screenshot |
| 4 | Every card green on first load, no "unknown" | zero red/amber/unknown across feeds, security, interfaces, events | read card state API or screenshot |
| 5 | Four members present, reporting, responding | CVE, PSIRT, NetBox, pyATS each show last-run time, a real result, and hot/warm state; none "unknown" | `/edge` members card + one Check now per member, one at a time |
| 6 | Feeds live | syslog, traps, RESTCONF, gNMI each show recent data | feeds card |
| 7 | Federation up | Itential peer up and pinned, tools as granted | federation card |
| 8 | Model config valid | border and members use models OpenClaw supports; no "rejected" | models card |
| 9 | Chat tested | the 25 questions (or a signed-off subset) each return a real answer on first try, from the right source, in `/chat` and `/chat/canvas` | scripted run, answers saved to a log |
| 10 | Protocol cards (if included) | neighbours Established/Full, per-protocol | protocol card + `show` receipts |
| 11 | No errors anywhere | no error lines in the Border and member logs since launch | log scan |
| 12 | Rules intact | egress allow list = five hosts; no reload/erase/format path; approval and rollback present | config read |
| 13 | Capture hygiene | no secrets on screen; windows clean; resolution fixed | visual check |

Output: a one-page table, PASS/FAIL per row, with timestamps, saved beside this file as `READY-<date>-<time>.md`.
I will not click approve, run a change, restart an app or touch the sandbox as part of this check.
