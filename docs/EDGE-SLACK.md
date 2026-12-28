# Talk to CatClaw from Slack

Ask your switch a question in Slack and get the answer in the same thread. No other claw is needed in between.

```text
You:      @CatClaw how warm is the switch, and are its routing neighbors up?
CatClaw:  👀  Got it, hang on. I'm working on it. ...
CatClaw:  The hotspot sensor reads 55 °C, status normal. All routing neighbors are up. ...
CatClaw:  ✅
```

**What you need:** a running CatClaw ([start here](catclaw/README.md)), a Slack workspace where you may install an app, and about 15 minutes.

**How it works:** a small relay inside CatClaw's own app keeps one *outgoing* connection to Slack (Slack calls this Socket Mode). The switch needs no
inbound port and no public address. For each question the relay wakes the agent if it is asleep, asks it, removes private details from the answer, and
posts it in the thread.

**What it can't do:** approve or apply a change. That is always a person's decision on the dashboard. By default a question from Slack can't even *propose* one.

> There is a second way: ask your **main NetClaw** in Slack, and it asks CatClaw over federation (NCFED). You need no extra Slack app for CatClaw then.
> See [how claws federate](N2N-RISK.md). This page is about the direct way.

---

## Step 1. Create the Slack app

Use a **new** app for CatClaw. Two claws can't share one app: Slack would hand each question to only one of them.

1. Open <https://api.slack.com/apps>, choose **Create New App**, then **From scratch**. Name it `CatClaw` and choose your workspace.
2. **Socket Mode**: turn it on. Slack asks you to create an app-level token. Give it the scope `connections:write`.
   The token starts with `xapp-`. This is your `SLACK_APP_TOKEN`.
3. **OAuth & Permissions**, section **Bot Token Scopes**. Add:

   | Scope | Why |
   |---|---|
   | `app_mentions:read` | sees messages that mention CatClaw |
   | `chat:write` | posts the answers |
   | `reactions:write` | the instant 👀, then ✅ or ⚠️ (optional, answers work without it) |
   | `im:history`, `im:read`, `im:write` | only if you want direct messages |

4. **Event Subscriptions**: turn it on. Under **Subscribe to bot events** add `app_mention`, and `message.im` if you want direct messages. **Save Changes.**
5. For direct messages only: **App Home**, section **Show Tabs**. Turn on the **Messages Tab** and tick
   **Allow users to send Slash commands and messages from the messages tab**. Without this, Slack says that sending messages to this app is turned off.
6. **Install App**: install it to your workspace. The **Bot User OAuth Token** starts with `xoxb-`. This is your `SLACK_BOT_TOKEN`.

> **Changed a scope or an event later?** Slack applies it only after you install the app again (**Install App**, **Reinstall to Workspace**).
> If the bot token changes, update your `.env` and repeat step 4 below.

## Step 2. Invite CatClaw and collect two ids

1. In the channel, type `/invite @CatClaw`. CatClaw only sees channels it has been invited to.
2. **Channel id:** click the channel's name and scroll to the bottom of **About**. It starts with `C`.
3. **Your member id:** your profile, the three dots, **Copy member ID**. It starts with `U`.

## Step 3. Fill in your `.env`

Put these in the `.env` file at the top of the repository. Never paste the tokens into a chat or a command line.

```bash
SLACK_APP_TOKEN=xapp-...
SLACK_BOT_TOKEN=xoxb-...
NETCLAW_EDGE_SLACK_USERS=U0123456789        # you, the owner. Several ids: separate them with commas
NETCLAW_EDGE_SLACK_CHANNELS=C0123456789     # where CatClaw listens at all
NETCLAW_EDGE_SLACK_DMS=1                    # optional: the owners may also send direct messages
```

Then make sure only you can read the file: `chmod 600 .env`

## Step 4. Let the tunnel carry Slack, then restart the app

Slack is on the internet, and the switch may have no internet of its own. CatClaw reaches Slack through the same outgoing tunnel as its AI model,
and that tunnel carries only the hosts you allow. There is one list at each end:

1. **CatClaw's end:** `python3 scripts/catalyst_edge.py settings` sends the settings and adds `slack.com` and `*.slack.com` for you when both tokens are there.
2. **Your workstation's end:** add `--allow-host slack.com --allow-host '*.slack.com'` to the tunnel command
   ([the full command](catclaw/README.md)) and start it again. Only port 443 is allowed.
3. **Restart CatClaw's app** so it reads the new settings, then bring its network path back:

   ```bash
   python3 scripts/catalyst_edge.py restart
   python3 scripts/catalyst_edge_rebuild.py --only arp
   python3 scripts/catalyst_edge_rebuild.py --only tunnel
   ```

> ⚠️ This stops and starts **CatClaw's app only**. Never use `reload` on the switch for this. Everyone who was signed in to the dashboard has to sign in again.

## Step 5. Try it

1. On the dashboard, open **Members**. The Slack card says **Connected to Slack**.
2. In your channel: `@CatClaw how is the switch doing?`
3. You see 👀 and a "hang on" line quickly. If the agent was asleep it wakes first, so the first answer can take a minute.
   A question that needs one of the specialists can take a few minutes, and CatClaw says so while it works.

Ask a follow-up in the **same thread** and mention CatClaw again: the thread is one conversation.

---

## Who may ask

| Who | Where | Setting |
|---|---|---|
| **Owners** | in the listed channels | `NETCLAW_EDGE_SLACK_USERS`, `NETCLAW_EDGE_SLACK_CHANNELS` |
| **Owners** | in direct messages | plus `NETCLAW_EDGE_SLACK_DMS=1` |
| **Everybody in a channel** | in the open channels, with a mention | `NETCLAW_EDGE_SLACK_OPEN_CHANNELS` |
| Everybody else | nowhere | they get one polite refusal, at most every 10 minutes |

### What guests and the owner can ask (2.2.1)

- **Guests** (everybody in an open channel) get read-only answers built from a short fact sheet (`edge_facts`): model, software version, uptime, interface counts,
  VLANs, EVPN, routing neighbors, load, temperature, transceivers. They cannot ask for members, logs, audit or changes. Owners can test the guest view by
  starting a message with `guest:`.
- **NetBox from Slack** is only the read-only check. The member receives a fixed read-only request, not your words, so wording cannot turn it into a write.
- **Greetings and waiting.** CatClaw answers at once with 👀 and a line that says whether it is awake or waking ("a minute or two" from asleep). Questions queue, run one at a time,
  and the gateway stays awake about 5 minutes after the last one (`NETCLAW_EDGE_SLACK_AWAKE_S`). A question cut off by a restart gets one honest line.
- **Specialists from Slack (owner only).** When you ask for a fresh check ("does NetBox match the switch?", "run the health checks", "any new CVEs for this release?", "Cisco advisories?"),
  CatClaw leaves a request during its turn. Right after the turn the relay says "I'm sending my specialist", lets the agent go to sleep, runs the real member
  (the same fixed, read-only request as the dashboard buttons), then asks CatClaw a short second question with the result and answers in the same thread. It takes a few minutes. If the
  specialist cannot finish in time you get the last saved result with its age and a ⚠️ instead of the ✅. Guests cannot start a specialist. NetBox is only the read-only drift check.
  A person's request goes before scheduled checks: they pause while it runs, an idle specialist is put to sleep for it, a working one never is.
- **CatClaw speaks up (2.2.2).** Off by default; `NETCLAW_EDGE_SLACK_HEARTBEAT=dm` sends everything to the owner's direct message (test phase), `channel` posts the status
  update and urgent alerts in the channel. No model and no member run: fixed sentences built from the same facts guests get.
  - *Status update* every two hours from 08:00 to 22:00 (`NETCLAW_EDGE_SLACK_HEARTBEAT_TZ`, default America/Toronto; `_START`, `_END`, `_EVERY_H`). One post per slot, also after a
    restart; a missed slot is skipped, not posted late; it waits while a question is running; it never reports from stale or unreadable data.
  - *Urgent alerts* at any hour: a routing neighbor down, a port that was up goes down, a power supply or fan not OK, temperature over the switch's own limit, a silent data feed, or
    CatClaw unable to read the switch. A problem must show in two readings in a row, one alert per problem, one all-clear in the alert's thread when two readings are good again.
    At most 2 an hour and 6 a day (the owner is told once when the limit holds one back). Messages carry numbers only: no addresses, names or configuration. Security findings are
    not part of this; they would only ever go to the owner's DM.
  - *Normal here* (owner, in the direct message): `normal here power supply: <reason>` (also fans, interfaces, routing, temperature, feeds), `normal here list`, `normal here remove <n>`.
    It is tied to the exact state; if it gets worse or changes it is reported again. It shows as "Known, normal here", never as OK.
    Other owner commands: `pause updates`, `resume updates`, `heartbeat now`. A guest cannot set any of this.
  - *Unanswered questions*: a question that failed is kept for 7 days in a private file. `answer unanswered` shows the list (nothing is posted), `send unanswered` answers each once in its own
    thread with an @mention. After a restart or a lost connection the app reads the missed messages (needs the `channels:history` and `im:history` rights): messages up to one hour old are
    answered once, older ones go to the list.
  - Catch-up limits: it reads the channel and DM history, not replies inside threads (an @mention inside a thread that came in during an outage is not caught up). At most 8 messages are
    answered by themselves; the rest goes to the list. Commands from the outage (pause updates, send, normal here ...) are never run later. A question that fails again goes back to
    the list; after 3 tries it stays listed with a note.
  - Not included in 2.2.2: security findings to the DM, and the permanent tool server.
- **Audit outcomes** (no question text is stored): `asked`, `answered`, `answered_limited`, `failed`, `retry`, `refused`, `ignored`, with a reason code.

An empty list means *nobody*, never *everybody*. In channels that are not listed CatClaw stays silent.

### Opening a channel to everybody

```bash
NETCLAW_EDGE_SLACK_OPEN_CHANNELS=C0123456789   # must also be in NETCLAW_EDGE_SLACK_CHANNELS
```

Send the settings and restart the app as in step 4. What changes for guests:

- **They get less.** Guests get the general state of the switch: health, temperature, interfaces, routing neighbors. Not the events and logs,
  not the configuration, not the security findings, and not the list of changes. They can't propose anything.
- **They wait their turn.** CatClaw answers one question at a time, and owners go first. A guest reads
  "Got it. I'm answering somebody else first, you are number 2."
- **They have limits**, so one busy afternoon can't use up your AI budget (see the table below).
- **Each guest has a conversation of their own**, even inside somebody else's thread.
- People from other companies in a shared (Slack Connect) channel are not included.

**Think about this before you open a channel:**

- Every question costs money at your AI provider. The daily limit counts *questions*, not dollars, and one question can cost more than another.
- Addresses and names are removed from the answers by a filter. Filters are good, not perfect. Open only a channel whose members may know how this switch is doing.
- People will try to talk CatClaw into saying silly things, and sometimes they will succeed. They can't make it *change* anything.
- An answer in a public channel can't be taken back.

**To close it again:** empty the setting, send the settings and restart the app.

## All settings

| Setting | Default | Meaning |
|---|---|---|
| `SLACK_APP_TOKEN` | none | app-level token, `xapp-...` |
| `SLACK_BOT_TOKEN` | none | bot token, `xoxb-...` |
| `NETCLAW_EDGE_SLACK_USERS` | empty = nobody | member ids of the owners |
| `NETCLAW_EDGE_SLACK_CHANNELS` | empty = no channel | channel ids where CatClaw listens |
| `NETCLAW_EDGE_SLACK_DMS` | `0` | `1` = owners may send direct messages |
| `NETCLAW_EDGE_SLACK_OWNER_NAME` | `my owner` | the name guests are told to ask ("ask Ana") in refusals and limit messages |
| `NETCLAW_EDGE_SLACK_PER_MIN` | `6` | questions a minute for each owner |
| `NETCLAW_EDGE_SLACK_OPEN_CHANNELS` | empty = no guests | channels where everybody may ask |
| `NETCLAW_EDGE_SLACK_OPEN_PER_10MIN` | `3` | questions in 10 minutes for each guest |
| `NETCLAW_EDGE_SLACK_DAILY_MAX` | `100` | questions a day from all guests together (UTC day; starts again at zero after a restart of the app) |
| `NETCLAW_EDGE_SLACK_QUEUE_MAX` | `5` | how many questions may wait in line |
| `NETCLAW_EDGE_SLACK_READONLY` | `1` | `0` = owners may *propose* a change from Slack. Approving always happens on the dashboard |
| `NETCLAW_EDGE_SLACK_REDACT_NAMES` | empty | more names to remove from answers, separated by commas |

## What is private

- **Removed from every answer:** IP and MAC addresses, serial numbers, AS numbers, change ids, e-mail addresses, internal host names, configuration
  lines, and the names you list.
- **Audited:** who asked, where, and how long the question was. The tokens are never written to a log.
- **Not included:** no file uploads, no slash commands, no reading of older channel messages, and CatClaw never starts a conversation by itself.

## When something doesn't work

| What you see | What to do |
|---|---|
| "Sending messages to this app has been turned off" | Step 1, point 5 (Messages Tab), then reload Slack |
| No reaction at all in a channel | Is CatClaw invited? Is the channel id in `NETCLAW_EDGE_SLACK_CHANNELS`? Did you mention it? |
| No reaction to a direct message | `NETCLAW_EDGE_SLACK_DMS=1`, event `message.im`, the `im:` scopes, and install the app again |
| Answers, but no 👀 | Add the scope `reactions:write` and install the app again |
| The Slack card doesn't say "Connected to Slack" | Both ends of the tunnel must allow Slack (step 4). Is the tunnel running? |
| A new setting has no effect | Send the settings **and** restart the app (step 4) |
| "CatClaw can't reach its AI model at the moment" | The tunnel or the AI provider is down. Nothing was sent, so ask again later |
| "I am still working on the previous question in this thread" | Wait for the answer, or start a new thread |

**Turn Slack off:** remove `SLACK_APP_TOKEN` from `.env`, send the settings and restart the app.
