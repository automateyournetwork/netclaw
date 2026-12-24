# UniFi Network (spec 305)

NetClaw can read a UniFi Network controller through [rustunifimcp](https://github.com/mechubsec/rustunifimcp), an
external MIT-licensed server. Questions about sites, devices, clients, networks, firewall policy, statistics, site
health, topology and traffic flows then get live answers instead of guesses. It is optional and off by default.

This page covers the **read-only** setup, which is the only mode this build supports. `UNIFI_WRITE_MODE=lab` exits 2 and
`two-person` exits 6; write modes come in a later release of this integration.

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
| Tools | 13 in the read-only agent view (see section 3) |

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
| `UNIFI_ALLOW_PRIVATE_API` | empty | `true` or `false`; empty is off in read-only (section 4) |
| `UNIFI_CONTROLLERS_FILE` | empty | absolute path of a multi-controller file (section 2) |
| `UNIFI_WRITE_MODE` | `read-only` | only `read-only` is supported in this build |
| `UNIFI_APPROVAL_TIMEOUT_SECS` | 900 | always passed to the server (upstream default is 300); applies once write modes exist |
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

## Uninstall

```bash
./scripts/unifi-enable.sh remove            # unit and binary; keeps config and credentials
./scripts/unifi-enable.sh remove --purge    # also deletes them
```

`UNIFI_*` values in `.env` are never edited by `remove`. A tampered tarball or a checksum or signature mismatch aborts
the install and leaves no binary or registration behind.
