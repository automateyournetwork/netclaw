# UniFi Network (spec 305)

NetClaw can read a UniFi Network controller through [rustunifimcp](https://github.com/mechubsec/rustunifimcp), an
external MIT-licensed server. Questions about sites, devices, clients, networks, firewall policy, statistics, site
health, topology and traffic flows then get live answers instead of guesses. It is optional and off by default.

This build supports **read-only** (default) and **lab** write mode (section 8). `UNIFI_WRITE_MODE=two-person` exits 6
and direct-commit is not available yet; both come in a later release of this integration.

```
NetClaw --(Bearer, http://127.0.0.1:30033/mcp)--> rustunifimcp --(API key, HTTPS)--> UniFi Network controller
```

| | |
|---|---|
| Needs | Linux x86_64 (WSL2 x86_64 included; no macOS or arm64 build upstream), `curl`, `tar`, `sha256sum`, `systemd --user` |
| Controller | UniFi Network 10.5.67 or later (or UniFi OS Server 5.1.37 or later) with a certificate that verifies |
| Server | rustunifimcp 0.9.1, pinned in `config/external-binaries.json` |
| Skill | `unifi-ops` |
| Transport | streamable HTTP on loopback, `UNIFI_MCP_PORT` (default 30033), bearer `UNIFI_MCP_TOKEN` |
| Tools | 13 in the read-only agent view, 20 in lab (see sections 3 and 8) |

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
./scripts/unifi-enable.sh enable            # render files, mint the agent token, write the user unit, start
./scripts/unifi-enable.sh diagnose --live   # initialize + tools/list + unifimcp_status over loopback with the agent token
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

**User-unit sandbox:** the user unit carries the seccomp and no-new-privileges directives that a user manager enforces
(`NoNewPrivileges`, `SystemCallFilter=@system-service`, `RestrictAddressFamilies`, `MemoryDenyWriteExecute`,
`LockPersonality`, `RestrictNamespaces`, `RestrictRealtime`, `RestrictSUIDSGID`, `UMask=0077`). Directives that need a
mount namespace or the system manager are left out.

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
actions (`restart`, `adopt`, `upgrade`, `port_action`) are refused by the server in this build.

## 5. Variables

| Variable | Default | Meaning |
|---|---|---|
| `UNIFI_ENDPOINT` | none | `https://` URL of the controller; no credentials in the URL |
| `UNIFI_API_KEY` | none | controller API key; rendered to a 0600 file, never printed |
| `UNIFI_CONTROLLER_NAME` | `unifi` | the name used as `controller` in every tool call |
| `UNIFI_SITE` | `default` | default site of the controller |
| `UNIFI_CA_PATH` | empty | PEM trust anchor for a private CA; there is no skip-verify option |
| `UNIFI_ALLOW_PRIVATE_API` | empty | `true` or `false`; empty is off in read-only and on in lab (sections 4 and 8) |
| `UNIFI_CONTROLLERS_FILE` | empty | absolute path of a multi-controller file (section 2) |
| `UNIFI_WRITE_MODE` | `read-only` | `read-only` or `lab` in this build (section 8) |
| `UNIFI_AGENT_SITES` | empty | comma-separated sites for the operational tools (token `--sites`: device and backup actions, which must then name `site`); does **not** limit change sets, which are scoped by controller; empty means no site restriction |
| `UNIFI_APPROVAL_TIMEOUT_SECS` | 900 | always passed to the server (upstream default is 300); in lab, the stage-to-apply deadline (section 8) |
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
0 ok, 2 usage or configuration, 4 service manager unavailable, 5 diagnose failure, 6 two-person requested (not
available in this build).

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
  `UNIFI_ALLOW_PRIVATE_API` derives to `true` in lab (`false` in read-only); an explicit `false` wins and `configure`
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
  ServiceNow change request; two-person production changes will (`servicenow-change-workflow`).

## Uninstall

```bash
./scripts/unifi-enable.sh remove            # unit and binary; keeps config and credentials
./scripts/unifi-enable.sh remove --purge    # also deletes them
```

`UNIFI_*` values in `.env` are never edited by `remove`. A tampered tarball or a checksum or signature mismatch aborts
the install and leaves no binary or registration behind.
