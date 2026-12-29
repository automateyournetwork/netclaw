# NetScaler (Citrix ADC) in NetClaw

Spec 218 (issue #399). Read-only load-balancing and gateway troubleshooting on NetScaler
VPX/MPX/CPX through the **official NetScaler MCP server**, behind a NetClaw proxy that enforces
NetClaw's safety defaults.

> **Experimental.** The upstream server is a NetScaler **Tech Preview**. NetClaw pins one image
> digest and treats the integration as experimental until NetScaler declares it generally available.
> **Validation status:** exercised end to end with the real upstream image against a **mock NITRO
> appliance**; the command policy, HA fields and statistics names are **mock-tested, not
> live-validated** on a real appliance (NetScaler CPX would not run on the Apple Silicon test host).
> See `specs/218-netscaler-adc-mcp/verification.md`.

## How it fits together

```text
OpenClaw --stdio--> netscaler-mcp (NetClaw proxy)  --HTTPS, verified-->  netscaler-mcp-server container
                     allow-list, HA check, bounds,      127.0.0.1:10443        (vendor, pinned digest)
                     GAIT, change gates                                         |
                                                              HTTPS, verified   v  NITRO REST
                                                                     NetScaler appliance, read-only account
```

- Only `netscaler-mcp` is registered with OpenClaw. The vendor container is never registered, so
  the model cannot reach its `execute_tool` (which runs any of 5,781 NITRO operations, including
  reboot and clear config) except through the proxy's allow-list.
- The appliance account is read-only. If anything else on the host reaches the container directly,
  the appliance still refuses configuration changes. This is why the dedicated account is
  **mandatory**, not advised.

## 1. Dedicated read-only NITRO account (never nsroot)

Print the commands, review them, and paste them into a superuser CLI session on the **primary**:

```bash
scripts/netscaler-mcp.sh policy              # options: --user netclaw_ro --policy netclaw_readonly
```

It prints two command policies and a user:

- `netclaw_readonly` (ALLOW): `show` except `show system ...`, `show ns ns.conf`,
  `show ns runningConfig`, `show gslb runningConfig`, `show techsupport`; and `stat`.
- `netclaw_readonly-deny` (DENY): shell, every configuration verb (add, set, unset, rm, bind,
  unbind, enable, disable, save, clear, reboot, shutdown, force, sync, apply, import, ...) and the
  excluded `show` commands.
- `add system user netclaw_ro -externalAuth DISABLED -timeout 900 -maxsession 4` (the CLI prompts
  for the password; it is never put on a command line here).
- `bind system user netclaw_ro netclaw_readonly-deny 10` and `... netclaw_readonly 20` (lower
  number wins, so DENY is evaluated first).

**Why not just the built-in `read-only` policy?** It allows all `show` except `show system`,
`show ns ns.conf` and `show ns runningConfig`, plus `stat`. It still allows
`show gslb runningConfig` and `show techsupport`, and a single ALLOW policy can be widened
silently by any other binding (for example a group). The explicit DENY at a better priority
keeps the account read-only even then. The built-in policy is an acceptable fallback if you
cannot create custom policies; bind it instead of `netclaw_readonly`, and still bind the DENY.

**Verify on the appliance** (this was not possible in the spec 218 lab):

```text
show system user netclaw_ro          # both policies bound, priorities 10 and 20
```

Then, logged in as `netclaw_ro`: `show lb vserver` works, `add lb vserver x HTTP 0.0.0.0 0` is
refused with "Not authorized to execute this command", `shell` is refused. In NetClaw, a refused
operation appears as outcome `appliance_denied`.

## 2. Settings and secrets

Names only here; values go in `~/.openclaw/.env`.

| Variable | Used by | Notes |
|---|---|---|
| `NETSCALER_NSIP` | launcher | Appliance NSIP or SNIP with management access |
| `NETSCALER_NITRO_USER` | launcher | `netclaw_ro`; nsroot and root are refused |
| `NETSCALER_NITRO_PASSWORD` | launcher | **secret**: `scripts/netscaler-mcp.sh set-secret NETSCALER_NITRO_PASSWORD` |
| `NETSCALER_NITRO_CA_BUNDLE` | launcher | CA that signed the appliance's management certificate (required for HTTPS) |
| `NETSCALER_NITRO_PROTOCOL`, `NETSCALER_NITRO_PORT` | launcher | `https`/`443` by default |
| `NETSCALER_MCP_URL` | proxy | `https://127.0.0.1:10443/mcp` by default |
| `NETSCALER_MCP_CA_BUNDLE` | proxy | Defaults to `~/.openclaw/netscaler/tls/ca.pem` from `tls-init` |
| `NETSCALER_MCP_TOKEN` | proxy | **secret**, only with OAuth (below) |
| `NETSCALER_MAX_RECORDS`, `NETSCALER_MAX_CHARS`, `NETSCALER_TIMEOUT` | proxy | 50 / 60000 / 30 |
| `NETSCALER_ALLOW_SECONDARY`, `NETSCALER_ALLOW_WRITES`, `NETSCALER_LAB_INSECURE` | proxy | all `false` |

`set-secret` reads the value from a hidden prompt or stdin and writes it with the private env
writer (atomic, 0600). Secrets are never accepted as command-line arguments.

## 3. TLS on both legs

- **Proxy to container**: `scripts/netscaler-mcp.sh tls-init` creates a local CA and a server
  certificate for 127.0.0.1/::1/localhost in `~/.openclaw/netscaler/tls/` (dir 0700, keys 0600).
  The proxy verifies it; you can use your own CA instead (`NETSCALER_MCP_CA_BUNDLE`, and place
  `server.crt`/`server.key` in `NETSCALER_MCP_TLS_DIR`).
- **Container to appliance**: the upstream verifies the appliance certificate **only** when a CA
  file is given (a Tech Preview defect: `NS_ENABLE_CERT_VALIDATION=true` alone verifies nothing).
  The launcher therefore requires `NETSCALER_NITRO_CA_BUNDLE` and mounts it as `NS_CACERT_PATH`.
- Plain HTTP is for isolated labs only: `--lab-insecure` (NITRO) and `--mcp-http` plus
  `NETSCALER_LAB_INSECURE=true` (proxy, loopback URL only).

## 4. Start the container

```bash
scripts/netscaler-mcp.sh diagnose            # offline checks, prints FIX lines
scripts/netscaler-mcp.sh up --dry-run        # review the exact docker command
scripts/netscaler-mcp.sh up
scripts/netscaler-mcp.sh status
scripts/netscaler-mcp.sh down                # also removes the mounted password file
```

The launcher refuses an unpinned image, nsroot, a missing password, NITRO over HTTP without
`--lab-insecure`, a missing NITRO CA and a missing server certificate. The container runs with
`--memory 1g`, `--cpus 1`, `--pids-limit 256`, all capabilities dropped, `no-new-privileges`, a
read-only root filesystem, your uid, and is published on **127.0.0.1 only**. The NITRO password
is mounted as a 0600 file and exported inside the container, so it never appears in argv or
`docker inspect`. On Apple Silicon the amd64 image runs under emulation.

Then install the proxy and restart OpenClaw: `./scripts/install.sh --add netscaler`.

### Optional: OAuth on the container

Set `NETSCALER_MCP_OAUTH_ISSUER` and `NETSCALER_MCP_JWKS_URI` before `up`, and store a token with
`set-secret NETSCALER_MCP_TOKEN`. The upstream checks signature and expiry; it does not check the
audience or scopes (Tech Preview), so loopback binding remains the primary control.

## 5. What NetClaw can do

Nine tools (skill `citrix-netscaler-adc-ops`): `netscaler_status`, `netscaler_vserver_diagnose`
("why is vserver X DOWN", lb/cs/gslb/vpn), `netscaler_ha_status`, `netscaler_ssl_expiry`,
`netscaler_system_health`, `netscaler_gateway_overview`, `netscaler_discover`, `netscaler_get`
and `netscaler_change`.

- **Allow-list**: only NITRO `*_get` and `*_stat_get` (plus feature/mode listings) are read.
  Always refused, even as reads: raw files, running/saved configuration, key and credential
  objects, packet traces, ping/traceroute from the appliance, `system*` objects other than the
  CPU/memory/bandwidth statistics.
- **Bounded output**: `NETSCALER_MAX_RECORDS` per page with `offset`, `NETSCALER_MAX_CHARS` per
  answer; every cut is reported (`truncated`, `pagination`).
- **HA**: the proxy reads `hanode` and refuses non-HA reads and every write on the secondary.
- **Honest results**: an empty answer is reported as "no records, which is not all clear";
  partial failures are `incomplete`; appliance text is labelled untrusted.
- **GAIT**: every call writes a redacted JSONL record to `~/.openclaw/gait/netscaler-mcp.jsonl`.

## 6. Changes (off by default)

`netscaler_change` is refused unless `NETSCALER_ALLOW_WRITES=true`. Even then each change needs a
named approver, an approved ServiceNow change record (`SERVICENOW_*`; fails closed when ServiceNow
is not configured or unreachable), a freshly verified HA primary and a successful baseline read;
it reads the object back and records the result. The appliance account must also allow the
change, which the read-only account above does not. Reboot, clear config, HA failover/sync,
system users/policies, partitions, features/modes and management networking are never run
through NetClaw.

## 7. Alternative backend: NetScaler Console (ADM) MCP

If your estate is managed by NetScaler Console, the vendor also publishes
`io.github.citrix/netscaler-console-mcp-server` (MCP Registry, 1.0.3; image
`netscaler/netscaler-console-mcp-server`, amd64). It talks to Console, not to appliances, with
Console API credentials (`CC_ID`, `CLIENT_ID`, `CLIENT_SECRET`) or a bearer token, and offers ten
read-oriented tools: instances, features, scores, usage statistics, interfaces, CVE details and
advisories, SSL certificates and SSL vservers. It suits fleet-wide inventory, CVE and certificate
questions; the appliance server above suits per-vserver troubleshooting. NetClaw does not
register it in this release; registering it needs its own review of tools, credentials and
bounds.

## 8. Known limits (Tech Preview)

- `ns_stat_get` is broken upstream; use `system_stat_get` (the proxy refuses it with this hint).
- The upstream image is linux/amd64 only.
- DNS-rebinding protection is disabled upstream; keep it on 127.0.0.1.
- Re-run the offline suite and the Docker lab whenever the pinned digest changes:
  `python3 scripts/dev/run-contract-tests.py --suite netscaler --prepare`,
  `python3 scripts/dev/run-contract-tests.py --suite netscaler`, and
  `.contract-test-envs/netscaler/bin/python tests/netscaler/live_lab.py`.
