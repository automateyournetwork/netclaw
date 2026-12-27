# NetClaw on an Itential Gateway (NetClaw 2.1, experimental)

> Experimental. Spec 222 is the foundation of the 2.1 series. Interfaces may change.

A NetClaw image built **from the Itential Gateway 5 image**. One container runs:

- the unmodified Itential gateway (`iagctl server`), registered to an Itential Platform as its own cluster;
- a **fresh NetClaw Border** (mesh daemon, OpenClaw agent, HUD), always on;
- the Border's **Risk members** (NetBox, pyATS, CML and Itential by default), bound to loopback only;
- `netclaw-border-mcp`, which the gateway registers as its `netclaw-border` MCP server.

```
Itential Platform ──(gateway connection, outbound from the gateway)── gateway (cluster NetClaw)
                                                                         │ mcp_servers: netclaw-border
                                                                         ▼
                                       netclaw-border-mcp ── Border (daemon + agent + HUD) ── NCFED ── other Borders
                                                                │ loopback iN2N
                                                ┌─────────┬─────┴─────┬──────────┐
                                             netbox     pyats        cml      itential   (members: never visible to the Platform)
```

## What the Platform sees

Only the Border. Workflows and FlowAI agents call `border_status`, `risk_members`,
`member_capabilities`, `ask`, `delegate`, `job_result` and `audit_lookup`. In the Platform's
tool list these appear as `netclaw-border_<tool>` on the gateway's cluster.

Each member also appears as one Border-fronted tool, `netclaw-border_member_<name>` (for example
`netclaw-border_member_pyats`). Its input is a capability chosen from that member's list (an
enum) and a plain-words request. The tool calls the Border's `delegate`; it never reaches the
member directly. Member work always goes through the Border's own routing and delegation. Change-shaped capabilities
are refused until the Work Center approvals bridge (the 2.1 approvals spec). Every call is audited in
the Border home with the Platform job or session reference.

The image also ships gateway services the Platform can run directly:

| Service | Type | Purpose |
|---------|------|---------|
| `netclaw-netbox-query` | Python | Read-only NetBox queries |
| `netclaw-netbox-tofu-sites` | OpenTofu | NetBox sites through the OpenTofu provider |
| `netclaw-device-show` | Ansible | `show` commands only, on a lab device |

Their secrets are created **encrypted** on the gateway at start-up. Secrets imported
through the Platform's configuration import are stored unencrypted and fail at run time,
so this image never uses that path.

## Build

```bash
export GATEWAY5_IMAGE=<registry>/automation-gateway5:5.5.5-amd64
deploy/itential-gateway/build.sh          # needs ~6 GB free in Docker; never prunes
```

The build context contains only git-tracked files, so no local secrets or state can enter the image.

## Run

1. In Gateway Manager, attach an **endpoint certificate** (`CA:FALSE`) and create the gateway cluster.
2. Copy `deploy/itential-gateway/compose.example.yml` to a private folder with:
   - `certificates/`: `gw-manager.pem`, `gw-manager-key.pem`, `secrets.key`
   - `secrets/` (all files `0600`):
     - `border.env`: `OPENROUTER_API_KEY`, or `ANTHROPIC_API_KEY`
     - `netbox.env`: `NETBOX_URL`, `NETBOX_TOKEN`
     - `pyats.env`, plus `testbed.yaml`: device credentials as `%ENV{...}` references
     - `cml.env`: `CML_URL`, `CML_USERNAME`, `CML_PASSWORD`
     - `lab.env`: `DEVICE_USERNAME`, `DEVICE_PASSWORD`
     - `itential.env`: `ITENTIAL_MCP_PLATFORM_HOST`, `ITENTIAL_MCP_PLATFORM_PORT`,
       `ITENTIAL_MCP_PLATFORM_CLIENT_ID`, `ITENTIAL_MCP_PLATFORM_CLIENT_SECRET` (a Platform
       service account; used by the Itential member and to check HUD sign-ins)
     - `slack.env` (optional): `SLACK_APP_TOKEN`, `SLACK_BOT_TOKEN`
   - `gateway.env`: `GATEWAY_CONNECT_HOSTS=<platform host>:443`
3. Set the HUD and Slack options in the compose file (see [HUD](#hud) and [Slack](#slack)).
4. Run `docker compose up -d`. The first start provisions the Border and members into
   the `netclaw-data` volume. Later starts reuse it. It refuses to adopt a volume it did not create.

Checks:

```bash
docker exec netclaw-gateway python3 /opt/netclaw/source/deploy/itential-gateway/netclaw_gateway_init.py health
```

The member `.env` files and the encrypted gateway secrets are rebuilt from `secrets/` on every
start. To rotate a token (a demo NetBox resets its tokens regularly), update the file and run
`docker restart netclaw-gateway`.

After a restart, the Platform can report *No connection found to Gateway* for about
30–40 seconds while the gateway re-establishes its connection. It recovers by itself.

### Upgrading an existing Compose deployment

The example drops all Linux capabilities and disables privilege escalation.
For an existing deployment, add `cap_drop: [ALL]` and
`security_opt: ["no-new-privileges:true"]` to the gateway service in your
private Compose file. Preserve the image's `itential` user, the read-only
secret mounts, loopback port bindings, project name and existing data volumes.
Review any custom services that rely on setuid programs before upgrading.

Back up the current configuration and persistent state. During a maintenance
window, run `docker compose config --quiet` and recreate the service with
`docker compose up -d --force-recreate netclaw-gateway`. Restarting an existing
container alone does not apply the new security settings. Check gateway
health as above and confirm Platform reconnection. If a required workflow
fails, restore the previous private Compose file and recreate the service
using the same volumes. Do not remove the volumes.

## The itential member is read-only

Until Work Center approvals reach NetClaw, the itential member cannot change the Platform. That is
enforced in three places:

1. **Platform:** give the member its own service account in a group that holds only read roles
   (`apiread` and the `…:read` roles). This is the strongest layer; set it up in the Platform's
   account management.
2. **Member:** its only tools are `read` (its skill files) and the Itential MCP's `get_…`,
   `describe_…` and `export_…` tools. It has no shell, web or file-write tool, so it cannot send its
   own API calls.
3. **Border:** capabilities that can change the Platform (`admin-config`, `admin-platform`,
   `builder-agent`, `flowagent`, `flowagent-skill-builder`, `iag`, `itential-devices`,
   `itential-golden-config`, `itential-inventory`, `itential-json-forms`, `itential-lcm`,
   `itential-mop`, `operator`, `qa-agent`) are not in the member's scope, and the Border refuses
   them by name. A restart removes them from a member enrolled by an older image.

## Models

The Platform's Model Registry is the list of approved models: an OpenRouter profile. NetClaw is
never added to it as a model. Each NetClaw role picks a model from that profile:

| Setting | Meaning |
|---|---|
| `NETCLAW_BORDER_MODEL_PROFILE`, `NETCLAW_MEMBER_MODEL_PROFILE` | Registry profile name (usually the same OpenRouter profile) |
| `NETCLAW_BORDER_MODEL`, `NETCLAW_MEMBER_MODEL` | Model within it, for example `openrouter/openai/gpt-6-astra`; must be enabled there |

The registry never returns a profile's key, so the gateway uses its own `OPENROUTER_API_KEY`
(`secrets/border.env`). If the Platform is unreachable at start-up, the last resolution is reused.
Without the profile settings, `NETCLAW_BORDER_MODEL` and `NETCLAW_MEMBER_MODEL` are used directly.

## HUD

The live HUD is served at `http://localhost:3000` on the host. Sign-in goes through the Itential
Platform only: the HUD has no password of its own, and local one-time links are turned off
(`NETCLAW_HUD_AUTH=itential`).

**Set up once** on the Platform: a workflow and automation named **NetClaw HUD** with three tasks:

1. `runService` on the gateway's cluster, service `netclaw-border_hud_signin`, params
   `{"platform_ref": "$var.job._id"}`;
2. `query` with `result.json.data.html`;
3. `ViewHTML` showing that HTML (button "Done").

Set `NETCLAW_HUD_SIGNIN_URL` to that automation's page in Operations Manager
(`https://<platform>/operations-manager/#/automations/<automation id>`), so a signed-out visit
to the HUD goes straight there.

**Sign in:**

1. In Operations Manager, open **NetClaw HUD** and click **Run**, then open the job's task.
2. Right-click **Open the live NetClaw HUD** and choose **Open link in new tab** (or Cmd/Ctrl-click).
   The Platform does not let pages open inside Work Center, so a plain click is blocked.
3. Do it within 2 minutes. The HUD shows **Signed in as *you* · Itential · *groups*** with a
   **Sign out** button. The session lasts 8 hours.

**How the identity is checked.** The Border does not trust the caller's word. It reads the job
back from the Platform and takes the account that started it from the Platform's own record. It
then requires:

- a job of the NetClaw HUD workflow, still running, started within the last 10 minutes;
- an active account that is a person, not a service account;
- membership of a group in `NETCLAW_HUD_ALLOWED_GROUPS` (default `admins`).

The link it returns works once, for 2 minutes, only on this HUD. It carries the person's name,
groups and role, signed with the HUD's own key. Every sign-in, allowed or refused, is in the
Border's audit with the Platform username.

The HUD accepts a request from another site only on its sign-in path, and only as a top-level
page load with no Origin header; every other cross-site request is refused.

Set `NETCLAW_HUD_PUBLISHED_PORT` when the HUD is published on another host port. The Platform
cannot proxy the HUD, because the gateway connection is outbound only, so the browser must be able
to reach the HUD's address.

## Slack

One Slack app per Border, in Socket Mode, so no inbound port is needed.

1. Create the app, enable Socket Mode, add bot scopes (for example
   `app_mentions:read`, `chat:write`, `channels:history`, `im:history`), and install it.
2. Put `SLACK_APP_TOKEN` (`xapp-…`) and `SLACK_BOT_TOKEN` (`xoxb-…`) in `secrets/slack.env` (`0600`).
3. Invite the bot to a channel and set `NETCLAW_SLACK_CHANNELS` to its channel ID (`C…`).
4. Restart the container.

Slack is turned on only for the Border, and only when both tokens are present. In channels the
Border answers only when mentioned. Direct messages need pairing first.

### Request NetClaw Network Ops from Slack

This optional Border integration lets one Slack operator request a report from one saved
**NetClaw Network Ops** agent. A private plugin handles explicit mentions before model dispatch.
The general Itential member keeps its read-only tools. The plugin cannot issue a general
automation trigger, change a device, claim a task or submit a review.

#### Prepare the binding

1. Use a gateway built with the [Network Ops integration](../specs/230-slack-network-ops/quickstart.md).
   Confirm that ordinary Slack mentions work. The bot needs channel history for the selected
   conversation, including thread replies, and permission to post replies. Use an internal
   channel whose participants may see a session reference and a Work Center link.
2. Review the parent and both children in Itential. The parent must take one required string
   named `request`, call two agent children, and present a Work Center interactive HTML view.
   Verify that the child instructions, Border services, credentials and underlying member grants
   restrict both children to read-only work. The integration accepts the Border delegation,
   job result, member list and member capability tools. It checks the reviewed definitions
   again before each launch. Keep the review and decision with a human in Work Center.
3. For a dedicated operator account, put `ITENTIAL_MCP_PLATFORM_HOST`, `ITENTIAL_MCP_PLATFORM_PORT`,
   `ITENTIAL_MCP_PLATFORM_CLIENT_ID` and `ITENTIAL_MCP_PLATFORM_CLIENT_SECRET` in
   `secrets/network-ops.env` (`0600`). The client needs OAuth client credentials, read access
   to the three agent definitions, session start and status, and Work Center history and item
   access. Use verified HTTPS. If the file is absent the integration uses `itential.env`.
   Keep the member account read-only when provisioning a separate operator. No one needs to
   grant NetClaw permission to approve work.
4. Create `secrets/network-ops.json` (`0600`) in the mounted secrets directory. Replace these
   sample IDs with the Slack workspace ID, allowed channel ID, operator's Slack user ID,
   bot **user** ID and saved Itential agent UUID. The channel must already appear in
   `NETCLAW_SLACK_CHANNELS`. Use this placeholder for the initial fingerprint only.

```json
{
  "team": "T00000001",
  "channel": "C00000001",
  "owner": "U00000001",
  "bot": "U00000002",
  "agent": "00000000-0000-4000-8000-000000000001",
  "review": "0000000000000000000000000000000000000000000000000000000000000000",
  "inventory_default": false
}
```

5. Run the first command below in the configured gateway. After reviewing the definitions
   and destination, set `review` to the printed SHA-256 fingerprint. Run the second command
   to verify the bot identity, workspace, fingerprint, Platform operator method and Work Center
   route. Both checks are read-only. They leave the files untouched and start no session.

```bash
worker=/opt/netclaw/source/mcp-servers/netclaw-border-mcp/slack_ops/server.py
docker exec netclaw-gateway /opt/netclaw/venvs/n2n/bin/python -B "$worker" --review
docker exec netclaw-gateway /opt/netclaw/venvs/n2n/bin/python -B "$worker" --check
```

6. Restart this gateway during a maintenance window to load the reviewed settings. Recheck
   the gateway health and Slack connection. Repeat the review before accepting changes to
   the saved agent or either child. To disable, move only `network-ops.json` outside the
   mount and restart this gateway. Preserve the data volume and follow any open sessions
   directly in Itential. Restore the previous image selection if reverting the image.

#### Request and review a report

In the configured channel, explicitly mention the bot at the beginning of a new message.

> @NetClaw run NetClaw Network Ops for a read-only summary of lab inventory counts

For a request without a subject the bot asks what to investigate. If the operator sets
`inventory_default` to `true`, a bare request such as **@NetClaw run NetClaw Network Ops**
requests NetBox device counts and CML lab counts only. Explicit requests may include a
short read-only subject of up to 600 characters. Keep credentials, change requests, links
and approval instructions out of the message.

The bot verifies the original human message in Slack. It accepts a fresh, unedited mention
for up to five minutes. Direct messages, bot messages and bundled messages cannot start a run.
It records a request before making one session start attempt. It replies in that same thread
with the session reference and a link for each visible pending work item. The link uses
`/work-center/#/<work-item-id>` on the reviewed host. Report content and reviewer comments
stay in Itential. Sign in to review and make the decision there. A finished session alone
does not tell you the decision.

To look up the current report, reply in **that thread** with the following message.

> @NetClaw NetClaw Network Ops status

A second run request in a busy thread returns status. If the start is uncertain, check
Agent Sessions before making a new request. A gateway restart resumes checks on confirmed
sessions without replaying a start. A missing history before the first manual step is normal.
After two minutes of continuous errors the bot can post a warning and keep checking.
Monitoring lasts up to 24 hours per report, with less frequent checks for long waits.
Receipts are retained for seven days in a private SQLite file under
`/var/lib/netclaw/slack-network-ops/`. They include identifiers and delivery state only.
Use the status command to recover a notice whose Slack delivery could not be confirmed.

## VS Code

VS Code signs in with the same Itential identity as the HUD; the HUD's local key is not used.

1. Sign in to the HUD through the Platform (see [HUD](#hud)).
2. Click **Connect VS Code** on the signed-in badge. The HUD opens
   `vscode://netclaw.netclaw/itential?...` with a one-time code (single use, 2 minutes).
3. VS Code asks to confirm, trades the code for its own session (up to 8 hours, never longer than
   the HUD session it came from) and saves a connection for the HUD.

Only VS Code can redeem the code: requests that carry a browser Origin or Fetch Metadata are
refused. The HUD address in the link must be host-local (`http://127.0.0.1:<port>`).

## Mobile

The NetClaw app pairs with the Border by QR code and then connects to its phone listener over
secure WebSockets. The app accepts only a publicly trusted certificate for a DNS name it can
resolve, so the listener needs:

1. A DNS name that resolves to the host's address on the phone's network (an A record to a
   private LAN address works for a phone on the same Wi-Fi).
2. A certificate for that name from a public CA (for example by ACME DNS-01), saved as
   `secrets/mobile.crt` (full chain) and `secrets/mobile.key` (`0600`).
3. In the compose file: `NETCLAW_MOBILE_DOMAIN=<name>`, `NETCLAW_MOBILE_PORT=8443`, and the port
   published with the same number on the host's LAN address only, for example
   `"192.0.2.10:8443:8443"`. The QR code advertises that port.

Without both certificate files the listener stays off. To pair, sign in to the HUD through the
Platform, open **Mobile**, generate a QR code (single use, 2 minutes) and scan it in the app.
Renew the certificate before it expires (90 days) and restart the container.

## FlowAI skill

`itential/agent-skills/network-agent-delegation` is a FlowAI skill (Agent Skills format) that
teaches an agent to use a Border's tools: pick a member and a read capability, delegate, poll
`job_result`, and report the answer unchanged. It has one guide per member, listing each
capability and marking the write capabilities the Border refuses.

Import it with `POST /agent-project-service/skills/import` and attach it to agents that hold the
`netclaw-border_*` tools. Pin a version on agents that must not change underneath you. In a test
session, the agent calls `loadSkill`, then `loadSkillResource` for the member guide, before
delegating.

Skills written for agents that call NetBox, pyATS or CML directly do not fit these agents: they
reach those systems only through the Border.

## Limits (this spec)

- Read-only member work. Writes need the approvals bridge (the 2.1 approvals spec).
- Itential identity for VS Code, Mobile and Slack, and NetClaw roles derived from Platform
  groups, are the 2.1 identity spec. The HUD's Itential sign-in is in place.
- Platform → NetClaw over A2A and integration models is the 2.1 Platform-to-NetClaw spec.
