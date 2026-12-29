# NAVIGATOR change control (spec 204)

[NAVIGATOR](https://github.com/sriatom/navigator-mcp) (`navigator-mcp` on PyPI, Apache-2.0) is an MCP
server that sits between the agent and the devices. It holds the inventory and the encrypted device
credentials, runs allowlisted reads, and changes a device **only after a person approves the exact diff out
of band**:

```
agent: change action=propose  ->  dry-run diff + one-time code sent to the APPROVAL channel (another bot)
person: /pushok CODE          ->  NAVIGATOR checks the config has not drifted, applies with a commit timer
                                  or checkpoint, verifies, rolls back on failure, posts the result once
```

Only a person approves: the agent has no tool that can approve and never sees the code. The approval is bound to the devices, the lines, the
diffs and the baseline hashes, so a different change cannot ride on it.

NetClaw's part is small: this guide, the `navigator` skill and `scripts/integrations/navigator-enable.sh`, which writes
the MCP registration and checks the setup. NAVIGATOR is installed and set up by its own tools; NetClaw does
not install it, read its credentials or approve anything.

| | |
|---|---|
| Runs on | the Linux host that reaches your devices (Python 3.11+, systemd user services) |
| Platforms | Arista EOS, Cisco IOS / IOS-XE / NX-OS, PAN-OS; reads also over pyATS / netmiko |
| Approval channels | Telegram or Slack through a separate Hermes approval bot; any other host through `rudder-approve` |
| Full documentation | <https://navigator.atomidea.com> |

## 1. Install NAVIGATOR

On the device host, as your user (no sudo). Read the script first:

```bash
curl -fsSL https://navigator.atomidea.com/install.sh -o navigator-install.sh
less navigator-install.sh
bash navigator-install.sh --version 0.4.1
```

It makes `~/navigator/.venv`, installs `navigator-mcp`, fetches the Hermes plugins of the same version into
`~/navigator/integrations`, runs the setup interview (step 2) and starts two user services: `atlas-link`
(the credential store) and `rudder-scheduler` (applies approved changes). Running it again upgrades in place.

## 2. Set it up

`navigator-setup` asks for the project folder, the approval method and channel, who may approve, and
optional extras (HTTPS, ServiceNow, change validation). Then add the devices:

```bash
navigator-setup                                   # the interview; run it again any time
atlas-interview run inventory_new                 # an inventory (lab or production)
atlas-interview run record_add                    # a device (or bulk_import, or source_import from NetBox / Nautobot / CloudVision / NetBrain)
atlas-interview run credential_new                # a credential tag
atlas-interview secret <draft> LOGIN_PASSWORD     # its password, asked without echo
atlas-interview run consumer_access --consumer <consumer name>   # which agent may use which inventories
navigator-setup test-approval                     # sends a test code the configured way; approve it there
```

Mark production devices `PRODUCTION: true`. Changes to them take the same approval path as any other change, and
the approval request flags them, so the approver sees it.
Credentials are typed into NAVIGATOR's own prompts and stored encrypted. Never put them in NetClaw's
`.env`, a chat or a command line.

## 3. Register it with NetClaw

**OpenClaw runtime** (`~/.openclaw/openclaw.json`, or `$OPENCLAW_HOME`):

```bash
scripts/integrations/navigator-enable.sh enable --dry-run    # shows the entry
scripts/integrations/navigator-enable.sh enable              # writes it (backup first); then restart the gateway
```

The entry is a stdio server named `navigator`: `command` = the absolute path of `navigator-mcp`, `env` =
`NAVIGATOR_BOOTSTRAP` (the settings file, default `~/.config/navigator/navigator.yml`). No secret is
written.

**Hermes profile** (`~/.hermes/profiles/<name>`): NAVIGATOR's own `navigator-setup connect hermes` adds
the server, the `navigator-guard` and `navigator-reply` plugins (they fill who asked and where to post the
result), keeps the profile's `SOUL.md` (NAVIGATOR's rules go in `SOUL.navigator.md` to merge), and makes the
separate approval profile:

```bash
scripts/integrations/navigator-enable.sh hermes --profile <netclaw chat profile> --approvals <approval bot profile>
```

Only Hermes profiles under `profiles/<name>` are set up this way. A claw with its own isolated `HERMES_HOME`
(spec 153) is not registered automatically: NetClaw leaves its configuration alone.

**Optional: who is asking.** In a shared chat, NAVIGATOR can link Slack and Telegram accounts to its own users and
give each one `NONE`, `RO`, `RW` or `FULL` per inventory. It starts in `log` mode, which records and limits nothing:

```bash
navigator-setup user add alice --role engineer
navigator-setup user chat alice --slack <Slack user ID>
navigator-setup user access alice LAB=RW --default NONE
navigator-setup connect hermes --profile <netclaw chat profile> --chat-identity enforce
```

Details: [Chat users](https://github.com/sriatom/navigator-mcp/blob/main/docs/CHAT_USERS.md).

Give the agent **only** `navigator` for the devices NAVIGATOR manages: keep NetClaw's other device servers
(pyATS, multivendor CLI, gNMI...) for other devices, or the approval can be bypassed.

## 4. The approval bot

A separate Slack app or Telegram bot, in its own Hermes profile with only the `push-approve` plugin and no
agent tools. Its token goes into that profile's `.env` by hand. Then on the NAVIGATOR host:

```bash
navigator-setup set APPROVAL.METHOD slack APPROVAL.BOT <approval bot profile> APPROVAL.CHANNEL '#approvals'
navigator-setup test-approval
```

The new setting is saved only after a test code sent the new way was approved there.

## 5. Check

```bash
scripts/integrations/navigator-enable.sh status
scripts/integrations/navigator-enable.sh diagnose --live
scripts/integrations/navigator-enable.sh diagnose --hermes-profile <chat profile> --approvals <approval bot profile>
```

`diagnose --live` starts the registered server, lists its tools, and fails if `change`, `device` or
`inventory` is missing or if any tool name looks like an approval. With Hermes profiles it also fails if
the chat profile has `push-approve` enabled, or the approval profile does not, or both are the same profile.

## 6. First read, first change

On a lab device:

> show me the version of LEAF1 in inventory LAB

> add Loopback10 with description netclaw-test on LEAF1 in LAB, and verify it

The agent proposes; the approval channel shows the devices, the diff and a code; you answer `/pushok CODE`
there; NAVIGATOR applies, verifies and posts the result in the chat. `/pushno CODE` rejects. Without an
answer the change expires (30 min by default, `APPROVAL.TTL_MIN`) and nothing changes.

## 7. Turn it off

```bash
scripts/integrations/navigator-enable.sh disable     # removes the openclaw.json entry; NAVIGATOR is untouched
```

For a Hermes profile, remove `navigator` from its `mcp_servers` and the two plugins from `plugins.enabled`.
NAVIGATOR itself: stop the two user services and remove `~/navigator`; its data folders are listed in its
backup guide.

## Troubleshooting

| Symptom | Check |
|---|---|
| `navigator` tools do not appear | `diagnose --live`; restart the gateway after `enable` |
| `navigator-mcp not found` | step 1, or `enable --command /abs/path/navigator-mcp` |
| no approval message arrives | `navigator-setup test-approval` on the NAVIGATOR host; the approval bot's gateway is running |
| change `expired` | nobody approved within the wait; nothing changed |
| change refused: drift | someone changed the device after the approval; propose again |
| result not posted in the chat | Hermes: `navigator-reply` enabled and the profile in `APPROVAL.REPLY_PROFILES` |

## What NetClaw does not verify

NAVIGATOR's behaviour (approval binding, drift check, rollback) is NAVIGATOR's, tested in its own repository.
NetClaw's tests cover the registration, the checks and the documents offline; `diagnose --live` is opt-in.
