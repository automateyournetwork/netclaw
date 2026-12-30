# UniFi Network (spec 305)

NetClaw can read a UniFi Network controller through [rustunifimcp](https://github.com/mechubsec/rustunifimcp), an
external MIT-licensed server. Questions about sites, devices, clients, networks, firewall policy, statistics, site
health, topology and traffic flows then get live answers instead of guesses. It is optional and off by default.

This build supports **read-only** (default), **lab** write mode (section 8) and **two-person** (section 9, needs the
system unit). Without the system form `UNIFI_WRITE_MODE=two-person` exits 6. Direct-commit (section 10) is a separate
opt-in on top of lab or two-person.

```
NetClaw --(Bearer, http://127.0.0.1:30033/mcp)--> rustunifimcp --(API key, HTTPS)--> UniFi Network controller
```

| | |
|---|---|
| Needs | Linux x86_64 (WSL2 x86_64 included; no macOS or arm64 build upstream), `curl`, `tar`, `sha256sum`, `systemd --user` |
| Controller | UniFi Network 10.5.67 or later (or UniFi OS Server 5.1.37 or later) with a certificate that verifies |
| Server | rustunifimcp 0.10.1, pinned in `config/external-binaries.json` |
| Skill | `unifi-ops` |
| Transport | streamable HTTP on loopback, `UNIFI_MCP_PORT` (default 30033), bearer `UNIFI_MCP_TOKEN` |
| Tools | 13 in the read-only agent view, 20 in lab and two-person, 21 with direct-commit (sections 3, 8 and 10) |

## 1. On the controller: an API key

Create a local API key for NetClaw in the controller, following UniFi's own documentation, with the least access that
meets your goal. Never reuse a super-admin credential. The key is shown once.

TLS to the controller cannot be disabled. A controller with a private CA needs its CA certificate saved as PEM and set in
`UNIFI_CA_PATH`; the certificate's names must match the address in `UNIFI_ENDPOINT`.

## 2. Install and enable

```bash
./scripts/install.sh --add "unifi"      # verified binary only; nothing started
```

Put these in the runtime `.env` (names are in `.env.example`). The runtime home is OpenClaw's (`~/.openclaw`) or
Hermes' (`~/.hermes`), resolved like `install.sh` does (`NETCLAW_RUNTIME`, `HERMES_HOME`); `RUNTIME_HOME` overrides it:

```
UNIFI_ENDPOINT=https://unifi.example.org
UNIFI_API_KEY=<key>
```

```bash
./scripts/integrations/unifi-enable.sh enable            # render files, mint the agent token, write the user unit, start
./scripts/integrations/unifi-enable.sh diagnose --live   # initialize + tools/list + unifimcp_status over loopback with the agent token
```

`enable` writes the key to a 0600 file under `<runtime-home>/unifi/secrets/`, renders `controllers.json` (which holds
no key, only the path to it) and the unit, and writes `UNIFI_MCP_TOKEN` to `.env`. Restart the gateway so the
`unifi-mcp` registration is picked up. Then ask: "UniFi status", "list my UniFi sites", "devices on site default",
"site health report".

**Several controllers:** set `UNIFI_CONTROLLERS_FILE` to an absolute path of a file shaped
`{"version":1,"devices":{"<name>":{"endpoint":"https://...","site":"default","api_key_file":"/abs/path","ca_pem_path":"/abs/path"}}}`.
It overrides the single-controller variables. Every controller must use `api_key_file` with an absolute path: inline
keys and `api_key_env` are refused. Every tool call then names its controller.

**WSL2:** `systemd --user` is needed. Add `[boot]` and `systemd=true` to `/etc/wsl.conf`, run `wsl --shutdown`, reopen
the shell and run `loginctl enable-linger $USER`. Without it the script exits 4 and prints this fix.

**User-unit sandbox:** the user unit carries, verbatim from the release's unit, the seccomp and no-new-privileges
directives a user manager enforces: `NoNewPrivileges`, `SystemCallFilter=@system-service` and
`~@privileged @obsolete @mount @swap @reboot @module`, `SystemCallArchitectures=native`, `RestrictAddressFamilies`,
`MemoryDenyWriteExecute`, `LockPersonality`, `RestrictNamespaces`, `RestrictRealtime`, `RestrictSUIDSGID`, `UMask=0077`.
`PrivateTmp=yes` is kept but needs a mount namespace: on Ubuntu with `kernel.apparmor_restrict_unprivileged_userns=1`
it is accepted and does nothing, as are `ProtectSystem`, `ProtectProc` and `IPAddress*`, which are left out.
`PrivateDevices`, `CapabilityBoundingSet=`, `ProtectKernelModules`, `ProtectKernelLogs` and `ProtectClock` refuse to
start under a user manager. Two-person's system unit has the release's full sandbox.

## 3. Tools by tier

The agent token is read-only. The server's `*` scope means its 11 read tools; NetClaw adds the two operational tools by
name (they are never reached by `*`), so the agent sees 13.

| Group | Tools |
|---|---|
| Server and inventory | `unifimcp_status`, `unifi_list_controllers`, `unifi_list_sites` |
| Resources | `unifi_list_resources`, `unifi_get_resource`, `unifi_search` |
| Statistics | `unifi_query_stats` |
| Workflows | `unifi_site_health_report`, `unifi_topology_report`, `unifi_traffic_flow_report`, `unifi_client_troubleshoot` |
| Operational | `unifi_device_action`, `unifi_backup_action` |

`unifimcp_status` returns the server version, `lab_mode`, tool counts and, per controller, `reachable` and
`controller_version` (the UniFi Network version). A controller below 10.5.67 halts the work.

## 4. The private API: what read-only loses without it

`UNIFI_ALLOW_PRIVATE_API` is empty by default, which means **off** in read-only: the server uses only UniFi's
supported Integration API. Without it these are unavailable, and NetClaw says which instead of failing mysteriously:

- `unifi_list_resources` and `unifi_get_resource` for every kind except `device` and `station` (clients): networks,
  WLANs, port profiles, DHCP reservations, firewall groups, RADIUS profiles, firewall rules, port-forwards, static
  routes, firewall policies and zones, traffic routes;
- `unifi_query_stats` for every subject;
- the sections of the four workflow reports that read those, which come back with an `omitted` note;
- `unifi_device_action` `locate` and `unifi_backup_action` (`trigger`, `list`).

Still available: status, sites, controllers, devices, clients, and the workflows' device and client sections.

To get the rest without enabling writes, set it explicitly and re-run `configure`:

```
UNIFI_ALLOW_PRIVATE_API=true
```

With `UNIFI_CONTROLLERS_FILE`, `configure` uses your file as it is and this variable has no effect: set
`"allow_private_api": true` on each controller entry that needs it, then re-run `configure`.

The private routes are not a documented, supported UniFi API and can change with a controller release. An explicit
`false` is honoured. `status` shows the effective value.

`locate` and backups change no configuration and need no direct-commit flag, only the private API. The other device
actions (`restart`, `adopt`, `upgrade`, `port_action`) are refused by the server unless `UNIFI_ALLOW_DIRECT_COMMIT=true`
(section 10).

## 5. Variables

| Variable | Default | Meaning |
|---|---|---|
| `UNIFI_ENDPOINT` | none | `https://` URL of the controller; no credentials in the URL |
| `UNIFI_API_KEY` | none | controller API key; rendered to a 0600 file, never printed |
| `UNIFI_CONTROLLER_NAME` | `unifi` | the name used as `controller` in every tool call |
| `UNIFI_SITE` | `default` | default site of the controller |
| `UNIFI_CA_PATH` | empty | PEM trust anchor for a private CA; there is no skip-verify option |
| `UNIFI_ALLOW_PRIVATE_API` | empty | `true` or `false`; empty is off in read-only and on in lab and two-person (sections 4, 8 and 9) |
| `UNIFI_CONTROLLERS_FILE` | empty | absolute path of a multi-controller file (section 2) |
| `UNIFI_WRITE_MODE` | `read-only` | `read-only`, `lab` (section 8) or `two-person` (section 9) |
| `UNIFI_ALLOW_DIRECT_COMMIT` | `false` | `true` adds `--allow-direct-commit` and `unifi_client_action` to the agent token (lab and two-person; ignored in read-only); section 10 |
| `UNIFI_AGENT_SITES` | empty | comma-separated sites for the operational tools (token `--sites`: device and backup actions, which must then name `site`); does **not** limit change sets, which are scoped by controller; empty means no site restriction |
| `UNIFI_APPROVAL_TIMEOUT_SECS` | 900 | always passed to the server (upstream default is 300); in lab and two-person, the stage-to-apply deadline (sections 8, 9) |
| `UNIFI_MCP_PORT` | 30033 | loopback port |
| `UNIFI_MCP_TOKEN` | generated | agent bearer, written to `.env` by `configure` |
| `UNIFI_MCP_BIN` | empty | absolute path of an operator-supplied server binary |

`UNIFI_APPROVER_*` variables are refused: an approver credential never belongs in the agent's environment.

## 6. Transport

The server listens on `127.0.0.1` only, with bearer authentication. NetClaw never passes `--allow-no-auth`,
`--allow-insecure-bind`, `--allowed-host`, `--allowed-origin` or TLS flags, and `diagnose` fails if any of them appears
in the unit or on the running server's command line. Credential and state files are mode 0600 in a 0700 directory.

## 7. Diagnose, exit codes, and failure

`diagnose` checks file modes, the unit, the forbidden flags and the pinned install offline; `diagnose --live` also
connects as the agent and checks the tool list, `lab_mode` and each controller's reachability and version. A refused
key (401), an unreachable controller or an old controller halts the work and is reported as it came back. Exit codes:
0 ok, 2 usage or configuration, 4 service manager unavailable, 5 diagnose failure, 6 two-person requested without the
system unit (run `migrate-system`).

## 8. Lab write mode

`UNIFI_WRITE_MODE=lab` starts the server with `--lab-mode`: "run without two-person approval; lifts no other guard".
Use it on **lab controllers only**.

- **What it waives:** only the second approver. Staging approves the change set as a recorded waiver (approver null,
  `approval_waiver` `lab-mode`); there is no approve call, and the agent token never holds `unifi_approve_change_set` or
  `unifi_add_controller`. UniFi has no protected-object feature, so there is nothing else to waive and nothing that
  protects a production-critical object: point lab mode at a lab controller.
- **Agent tools (20):** the 13 read-only tools plus `unifi_create_change_set`, `unifi_stage_change`,
  `unifi_diff_change_set`, `unifi_validate_change_set`, `unifi_apply_change_set`, `unifi_get_change_set` and
  `unifi_cancel_change_set`.
- **Versions:** writes need server 0.9.1 (an older server is refused for writes; reads still work) and controller
  UniFi Network 10.5.67 or later.
- **`UNIFI_AGENT_SITES`:** comma-separated sites the operational tools (device and backup actions) may act on; those
  calls must then name `site`. It does **not** restrict change sets: staging and applying are scoped by controller
  only, so a lab token can change any site on its controllers. Empty means no site restriction.
- **Private API:** change sets on private-surface kinds (networks, WLANs, firewall and so on) need it. Unset
  `UNIFI_ALLOW_PRIVATE_API` derives to `true` in lab and two-person (`false` in read-only); an explicit `false` wins and `configure`
  warns that those change sets will be refused (the server says "surface PrivateV1 requires allow_private_api").
  With `UNIFI_CONTROLLERS_FILE` your file is used as it is: set `"allow_private_api": true` on the entry.
- **Window:** `UNIFI_APPROVAL_TIMEOUT_SECS` (default 900) runs from the moment something is staged. In lab it is the
  stage-to-apply deadline and the maximum age of the pre-image the plan was built against; the waiver does not restart
  it. An expired change set cannot be applied: create a new one.
- **Apply is not atomic.** UniFi has no candidate, commit or dry run; apply is a sequence of live writes, and the
  server's stored preview says so. NetClaw shows the diff and the stored preview, including that statement, before it
  applies. `validate` is client-side only.
- **Outcomes:** `applied`, `partial`, `partial_rollback_failed`, `applied_unverified`, `refused_stale` (the object
  changed after staging) and expiry. NetClaw verifies with a fresh read, reports from it, never retries blindly, and
  undoes only through a planned rollback change set through the same steps.
- **Record:** every write is GAIT-logged (baseline, plan, waiver, outcome, verification, rollback). Lab needs no
  ServiceNow change request; two-person production changes do (`servicenow-change-workflow`).

## 9. Two-person mode (production)

Lab waives the second approver. Two-person keeps it: the agent plans, **a human approves with their own token**, the
agent applies and verifies. That only means something if the agent's OS account cannot read or edit the token store,
replace the binary or signal the service, so two-person **needs the system form**: `rustunifimcp.service` runs under the
dedicated `unifimcp` user, not as a `systemd --user` unit. Without it, `configure`, `enable`, `start` and `restart` exit
6 and name `migrate-system`.

```
UNIFI_WRITE_MODE=two-person
```

```bash
./scripts/integrations/unifi-enable.sh migrate-system    # one sudo session; runs diagnose at the end
./scripts/integrations/unifi-enable.sh migrate-user      # reverses it
```

`migrate-system` stops the user unit, creates the `unifimcp` user and directories (`/etc/unifimcp`, `/var/lib/unifimcp`,
owned by it), installs the binary root-owned at `/usr/local/bin/rustunifimcp`, and renders `rustunifimcp.service` whole
from the release's own unit (upstream's full sandbox), with NetClaw's flags added. **Only `audit.jsonl` is carried
over.** You get a fresh `tokens.json` with a new agent token (written to `.env` as `UNIFI_MCP_TOKEN`) and an empty
`changesets.json`: open change sets are not carried, because the agent's account could have written them, so re-plan
them. `UNIFI_API_KEY` is blanked in `.env` (the key now lives only under `/etc/unifimcp`). **Restart the gateway**: it
still holds the old bearer. A failed run can be repeated.

**Agent token:** the 13 read tools plus seven change-set tools (create, stage, diff, validate, apply, get, cancel). It
can never approve. The owner of a set cannot approve it in any mode, and approval requires an `actor_type` of `human`.

**Mint an approver token** (a person, never the agent; the secret is printed once, so copy it to your password manager
from your own terminal and never into a NetClaw directory, `.env` or a command argument NetClaw runs):

```bash
sudo -u unifimcp /usr/local/bin/rustunifimcp token add --tokens-file /var/lib/unifimcp/tokens.json \
  --name approver-<you> --devices <controller> --actor-type human \
  --tools unifi_get_change_set,unifi_approve_change_set
sudo systemctl kill -s HUP rustunifimcp.service
```

Never use `--allow-self-approval`. Later token changes need the same `sudo` plus the signal.

**Approve a change set.** NetClaw plans (after an approved ServiceNow CR) and gives you the set id, controller and
expiry; you run the helper at your own terminal:

```bash
./scripts/integrations/unifi-approve.sh [--url URL] [--token-stdin] <controller> <change_set_id>
```

It asks for the approver token on a hidden prompt (or one line on stdin with `--token-stdin`), prints the stored preview
verbatim (including that apply is **not atomic**), then asks you to type `approve <change_set_id>` on the controlling
terminal, and approves with the plan digest it showed, so a set that has moved on is refused. Exit codes: 0 approved,
1 cancelled, 2 usage or connection error, 3 refused before approving (state, expiry, no preview, no terminal),
4 outcome unknown (read the set and decide; never retried), 5 server refused. The helper is operator-only; the agent
never runs it. Tell NetClaw when it is done and it applies, verifies and records the outcome in GAIT.

**Window:** `UNIFI_APPROVAL_TIMEOUT_SECS` (default 900) runs from staging and covers your review **and** the apply.
Approving does not restart it. If it expires first, apply is refused ("the approval window closed ... nothing was
written") and the set must be re-planned, so approve promptly.

**`IPAddressAllow`:** the shipped unit allows loopback, link-local and RFC 1918 only. A controller outside those ranges
is unreachable under the system unit (`diagnose --live` reports it). `IPAddress*` is not enforced in a user manager or
an unprivileged LXC.

**What the separation covers:** the agent's user cannot read `tokens.json` or `changesets.json`, cannot replace the
binary, and holds no controller key. **What it does not:** a human with `sudo` (the agent's account must not have
passwordless sudo, or `sudo cat` undoes the separation), or a compromised controller.

## 10. Direct-commit (opt-in)

`UNIFI_ALLOW_DIRECT_COMMIT=true`, then `configure` (either form). It does two things together:
the unit gets `--allow-direct-commit` and the agent token gains `unifi_client_action` (21 tools). It is ignored in
read-only, where `configure` prints a note and the actions stay refused.

The server gates exactly seven actions and runs them at once, with no change set, preview or approval:

- `unifi_device_action`: `restart`, `adopt`, `upgrade`, `port_action` (PoE power-cycle);
- `unifi_client_action`: `block`, `unblock`, `reconnect`.

Not behind the flag: `unifi_device_action` `locate` (self-reverting) and `unifi_backup_action` `trigger` and `list`.
They change no configuration and are in the agent token in every mode.

With the flag off the server refuses a gated device action, `unifi_client_action` is not in the token at all, and
NetClaw names `UNIFI_ALLOW_DIRECT_COMMIT` in its answer. With it on, NetClaw names the controller, site and target
before the call, the server audits it with `direct_commit_allowed=true`, and NetClaw verifies the result with a fresh
read and records it in GAIT. A production action still needs an approved ServiceNow change request first
(`servicenow-change-workflow`); there is no undo, so a mistaken `block` is reversed by a second action, not a rollback.
`status` shows `direct-commit: on|off`; `diagnose` fails when the unit or the running server disagrees with the flag.

## Upgrade

The version is pinned in `config/external-binaries.json`; a new release reaches you as a repository update that changes
the pin. Never edit the pin by hand.

**1. Copy `changesets.json` first** (if it exists). Open change sets matter across a restart: finish or cancel what you
can, and keep the copy so you can see what was open. `<runtime-home>` is as in section 2.

```bash
cp -p <runtime-home>/unifi/changesets.json <runtime-home>/unifi/changesets.json.bak                 # user unit
sudo cp -p /var/lib/unifimcp/changesets.json /var/lib/unifimcp/changesets.json.bak                  # system unit
```

**2. Update the repository, then install the pinned release:**

```bash
./scripts/install.sh --add unifi
```

The old version stays current until the new one is verified and passes `--version`; a failure leaves it as it was. After
success the old version is deleted. A `BUILD-INFO` warning is printed after that, so the new version is already in place.

**3. Restart on the new binary.** The running server keeps the old one until then.

```bash
./scripts/integrations/unifi-enable.sh configure
./scripts/integrations/unifi-enable.sh restart
./scripts/integrations/unifi-enable.sh diagnose --live
```

**System unit only:** it runs a root-owned copy that `install.sh`, `configure` and `restart` do not replace. Before the
commands above, copy the newly installed binary over it:

```bash
sudo install -d -m 0700 -o root -g root /root/unifimcp-stage
sudo install -m 0700 -o root -g root <runtime-home>/unifi/bin/current /root/unifimcp-stage/rustunifimcp
sudo sha256sum /root/unifimcp-stage/rustunifimcp   # must equal binary_sha256 in the release's BUILD-INFO on GitHub
sudo install -m 0755 -o root -g root /root/unifimcp-stage/rustunifimcp /usr/local/bin/rustunifimcp
sudo rm -rf /root/unifimcp-stage
```

Verify the staged copy, never the file in the runtime home: the agent's account can write there and could swap the
file between a check and the copy. The staged copy is root's alone, so what you hash is what you install. Take the
expected hash from the release page, not from the `BUILD-INFO` beside the installed binary.

## Uninstall

```bash
./scripts/integrations/unifi-enable.sh remove            # unit and binary
./scripts/integrations/unifi-enable.sh remove --purge    # also deletes config, credentials, state and audit
```

Without `--purge`, config, credentials, state (`changesets.json`, `tokens.json`) and the audit log are kept: in
`<runtime-home>/unifi/`, and for the system unit in `/etc/unifimcp` and `/var/lib/unifimcp`. `UNIFI_*` values in `.env`
are never edited by `remove`. A tampered tarball or a checksum or signature mismatch aborts the install and leaves no
binary or registration behind.
