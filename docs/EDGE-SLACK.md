# Direct Slack to CatClaw (Edge Border)

Talk to the Border's own agent from Slack, with no other claw in between. A small relay inside the web app (`slack_relay.py`, about 30 MB, no extra process)
keeps one outbound Slack Socket Mode connection and, for each direct message or @mention from an allowed person, does what the dashboard chat does:
wakes the Border agent's gateway if it is asleep, asks it, and posts the answer in the thread.

**Same limits as the dashboard chat.** The agent can read and propose; approving and applying a change stays a human act on the dashboard.
**Model link down:** it says so within seconds ("CatClaw can't reach its AI model at the moment...") and sends nothing; nothing is queued or resent.

## 1. Create the Slack app (once, about 5 minutes)
1. https://api.slack.com/apps -> Create New App -> From scratch (a NEW app for CatClaw, not the one the Itential claw uses).
2. Socket Mode -> turn on -> create an App-Level Token with scope `connections:write` -> this is `SLACK_APP_TOKEN` (`xapp-...`).
3. OAuth & Permissions -> Bot Token Scopes: `app_mentions:read`, `chat:write` (add `im:history`, `im:read`, `im:write` only if you switch direct messages on) -> Install to Workspace -> `SLACK_BOT_TOKEN` (`xoxb-...`).
4. Event Subscriptions -> on -> Subscribe to bot events: `app_mention` (and `message.im` only for direct messages). Scope `reactions:write` too, for the instant emoji (an eyes reaction when it picks the question up, a check mark when done, a warning on failure); without it the text line still works.
6. Your own Slack user id: profile -> three dots -> Copy member ID (`U...`).

## 2. Put the names in the Mac `.env` (values never in chat or in a command line)
`SLACK_APP_TOKEN`, `SLACK_BOT_TOKEN`, `NETCLAW_EDGE_SLACK_USERS` (comma separated Slack user ids; nobody may ask while it is empty),
optional `NETCLAW_EDGE_SLACK_CHANNELS` (channel ids where @mentions are accepted; direct messages work for listed users anyway),
optional `NETCLAW_EDGE_SLACK_PER_MIN` (default 6 questions a minute per person).

## 3. Let the tunnel carry Slack
Slack is outside the switch's network, so it goes through the same egress tunnel as the model. Two lists must allow it:
* the container's list: `python3 scripts/catalyst_edge.py settings` adds `slack.com,*.slack.com` to `NETCLAW_EDGE_EGRESS_ALLOW` when both tokens are present;
* the workstation client: restart it with `--allow-host slack.com --allow-host '*.slack.com'` added (it reconnects by itself).
`*.slack.com` means any subdomain of slack.com (Socket Mode uses `wss-primary.slack.com` and friends); the bare `slack.com` needs its own entry; port 443 only.

## 4. Deliver and restart
`python3 scripts/catalyst_edge.py settings`, then restart the app (members idle). The Slack card (Members section) shows "Connected to Slack".
Then message the app in Slack. The first answer after the gateway slept takes up to a minute ("On it..." is posted at once).

## What it does not do
No file uploads, no slash commands, no channel history reading, no messages the agent starts by itself. Tokens are never logged or audited; every question
is audited (who, where, length) as `slack.message`. Turn it off by removing `SLACK_APP_TOKEN` from `.env`, re-running `settings`, and restarting the app.

## Limits enforced in code (public-room safe)
* **Channels:** answers only in the channel ids in `NETCLAW_EDGE_SLACK_CHANNELS`; empty means no channel at all. Other channels are ignored silently.
* **Direct messages:** off unless `NETCLAW_EDGE_SLACK_DMS=1`.
* **People:** only `NETCLAW_EDGE_SLACK_USERS`. Anyone else in the allowed channel gets "Sorry, only John can ask me things here at the moment." (once per person per 10 minutes; no ids, no setting names).
* **Read only:** while a Slack question is in flight the loopback bridge refuses `propose`, `capture_propose` and `tdr_propose` (HTTP 403 `read_only_slack`); `NETCLAW_EDGE_SLACK_READONLY=0` lifts it. There is no approve/apply route from Slack at all.
* **Clean answers:** `clean_answer()` replaces IPv4/IPv6/MAC addresses, serial numbers, AS numbers, change ids, e-mail addresses, internal host names, names in `NETCLAW_EDGE_SLACK_REDACT_NAMES` (plus `developer`) and configuration (fenced blocks and config-looking lines) before anything is posted. It replaces, never withholds; the audit records only how many replacements.
