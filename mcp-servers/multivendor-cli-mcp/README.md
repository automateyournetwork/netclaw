# Multivendor CLI Driver — MCP Server

**Spec**: 076 (roadmap R1) | **Transport**: stdio | **Server id**: `multivendor-cli`
**Status**: read-only tools by default; separately enabled configuration tools enforce approval, baseline and verification gates.

Reaches ~90 platform families NetClaw's Cisco/Juniper-specific servers cannot.

Onboarding for the server that reaches the ~90 platforms NetClaw's other device servers cannot.

---

## Which server should answer? Read this first

This server is **not** a replacement for `pyATS` or `junos-mcp`. Platform-first routing:

| Your device | Use |
|---|---|
| Cisco IOS / IOS-XE / NX-OS / IOS-XR | **`pyATS`** — far richer, ~2000 Genie parsers |
| Juniper Junos | **`junos-mcp`** — PyEZ/NETCONF |
| Streaming telemetry, any vendor | **`gnmi-mcp`** |
| No direct reachability | **`radkit-mcp`** |
| MikroTik, VyOS, SONiC, SR Linux, Extreme, Huawei, Dell, EdgeOS, … | **this server** |
| "Compare BGP neighbours across Cisco *and* Arista *and* Nokia" | **this server** (read-only) |

The last row is the exception worth understanding: NAPALM normalizes output across vendors, so this
server is the right tool when a question *spans* vendors even if a dedicated server exists for some of
them. It answers those **read-only**.

**It will refuse configuration writes on Cisco and Juniper**, naming the correct server. That is
deliberate — one write path per platform is what makes "verify the change" mean something.

---

## Step 1 — Install

```bash
./scripts/install.sh          # select "Multivendor CLI Driver"
```

The install creates a **dedicated virtualenv** for this server. That is not incidental: `napalm` and
`netmiko` pull `cryptography`, which NetClaw's federation stack uses for X.509 certificate issuance. A
version conflict would break certificate handling rather than this server, so the dependencies stay
isolated.

If you install manually, note that on some hosts `pip3` and `python3` are **different interpreters**
pointing at different site-packages. Always use the venv's own pip:

```bash
/usr/bin/python3 -m venv mcp-servers/multivendor-cli-mcp/.venv
mcp-servers/multivendor-cli-mcp/.venv/bin/python -m pip install -r \
    mcp-servers/multivendor-cli-mcp/requirements.txt
```

Verify nothing shared moved:

```bash
/usr/bin/python3 -c "import importlib.metadata as m; print(m.version('cryptography'))"
```

Same version before and after, or stop and investigate.

---

## Step 2 — Choose an inventory source

Three supported. Pick the one matching what you already run.

### Option A — Live source of truth (preferred)

You run NetBox, Nautobot, or Infrahub. Devices are read at call time, so inventory **cannot drift**.

```bash
MULTIVENDOR_INVENTORY_SOURCE=live_sot
NETBOX_URL=https://netbox.example.com
NETBOX_TOKEN=...            # in .env, never committed
# The token is only sent over https:// (or http:// to a loopback host). For a
# disposable lab SoT on plain HTTP: MULTIVENDOR_SOT_ALLOW_HTTP=true (spec 211).
```

### Option B — Generated from a source of truth

You have a source of truth but need offline or air-gapped operation. An inventory file is rendered from
it at install and on refresh.

```bash
MULTIVENDOR_INVENTORY_SOURCE=generated
MULTIVENDOR_GENERATED_PATH=~/.openclaw/multivendor/inventory.generated.yaml
```

> **This file is a cache.** It carries a generated marker and **will be overwritten** on refresh. Do not
> hand-edit it — your edits will be lost. If you want a file you control, use Option C.

### Option C — Operator-authored

No source of truth. You write and maintain the inventory yourself, the same way you maintain a pyATS
`testbed.yaml`.

```bash
MULTIVENDOR_INVENTORY_SOURCE=operator
MULTIVENDOR_INVENTORY_PATH=~/.openclaw/multivendor/inventory.yaml
```

```yaml
# inventory.yaml — hostnames and platforms only. NO credentials.
edge-mt-01:
  hostname: 10.0.0.1
  platform: mikrotik_routeros
  groups: [edge, site-hq]
  credential_ref: default        # a REFERENCE, resolved at runtime
fw-vyos-01:
  hostname: 10.0.0.2
  platform: vyos
  groups: [edge, site-hq]
  credential_ref: default
```

**The server never writes to this file.** A generated-inventory refresh cannot touch it.

`auto` (the default) tries live, then generated, then operator — and every result tells you which one
answered, so a stale cache never masquerades as live.

**Your pyATS `testbed.yaml` is not an inventory source.** It assumes Cisco, and its platforms
(`iosxe`, `nxos`, `iosxr`) are exactly the ones routed to `pyATS` instead.

---

## Step 3 — Credentials

**Never in the inventory file.** Two supported paths:

```bash
# Preferred: Vault
VAULT_ADDR=https://vault.example.com
VAULT_NAMESPACE=netclaw

# Fallback: environment variables in .env (gitignored)
MULTIVENDOR_USERNAME=netops
MULTIVENDOR_PASSWORD=...
```

Vault is **not required.** If you have no Vault — likely if you chose Option C — environment variables
are fully supported. Both keep secrets off disk in any inventory file, which is the actual requirement.

Every result reports which path supplied the credential, so you can audit a deployment's posture.

---

## Step 4 — Verify

```bash
python3 scripts/dev/reconcile-mcp.py          # must exit 0
```

Then, from NetClaw:

```
"list my multivendor devices"
"check reachability of edge-mt-01"
"get interfaces and facts for fw-vyos-01"
"show me BGP neighbours across the edge group"
```

`check_reachability` is the right first call on a new device — it separates *unreachable* from
*authentication failed* from *the platform in your inventory is wrong*, which need three different fixes.

---

## Step 5 — Understand the safety model before enabling writes

Read-only is the default and write tools are **not exposed at all** until you opt in:

```bash
MULTIVENDOR_WRITE_ENABLED=true
```

### Raw command policy and migration

The server checks every single-device and fleet read before resolving device
credentials or opening SSH. Inventory lookup may still use a configured source
of truth. Enabling writes leaves these read checks in place. Use
`check_command_policy` with the exact inventory platform to preview the read
filter. It never grants authorization or checks routing or device permissions.

1. Commands must be printable, single-line text of at most 512 characters.
   Separators, redirection, command substitution and terminal controls are refused.
2. Supported native CLIs accept one display filter after `show`, `display` or
   `get`. Use `include`, `exclude`, `begin`, `section`, `match`, `except` or
   `find` with a simple pattern, or use `count`, `no-more` or `json` alone.
   For example, `show running-config | include bgp` is valid on Arista EOS.
   Move additional filtering to the client. Unknown platforms reject pipes.
3. Linux, FRR, Cumulus Linux and Edgecore SONiC accept only literal host reads
   (`uptime` or `who`) or one supported wrapper query such as
   `vtysh -c "show ip route"`, `cli -c 'show version'` or `birdc show protocols`.
   Edgecore SONiC also permits a direct literal `show` query. VyOS raw reads
   require a direct literal `show` query. Keep each query on one line and omit
   pipes, shell expansions, extra flags and multiple wrapper invocations.
4. The destructive-command denylist still applies. Native configuration changes
   require the separate change tool, existing production approval checks, a
   nonblank approver and a baseline. The generic writer and rollback path are
   disabled for the four shell-backed targets above. Use an independently
   approved, platform-specific configuration workflow for those targets.

After upgrading, restart the server and test saved queries with the preview
tool before running them against a fleet. Keep device-side authorization and
least-privilege accounts in place. Command filtering cannot establish operator
identity or model every vendor-specific effect. To revert, disable writes and
restore the previous server version as a unit. Review the older command policy
before resuming access.

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `status: denied`, `denied_reason` mentions chaining | Command contained `;` or `&&` | Send commands separately |
| `status: denied` in read-only mode | Verb not in the allowlist | Use a `show`-class command; approved changes belong in gated `apply_config` |
| `status: platform_mismatch` | Inventory platform ≠ what the device reports | Fix the source of truth; wrong driver gives confusing output |
| `status: auth_failed` | Credentials resolved but rejected | Check Vault path or env vars — note this is *not* unreachable |
| `apply_config` returns `refused` | Cisco/Junos device | Use `pyATS` or `junos-mcp`; this server is read-only there by design |
| `available: false` on a getter | Platform's NAPALM driver lacks it | Use `run_command` for the raw equivalent — the gap is reported, not hidden |
| My generated inventory edits vanished | It is a cache | Move to Option C, an operator-authored file the server never writes |
| `source_used` is `generated`, not `live_sot` | Source of truth was unreachable | Check `fallback_reason`; results may be stale |

## Spec124 production authorization update

Production writes now require the exact ServiceNow CR to be approved and in Implement state. Missing or failed verification blocks writes. See [change-gate migration](../../docs/CHANGE-GATE-MIGRATION.md) for private configuration, preflight, backup and recovery. No ServiceNow record is created or approved automatically.

## SSH identity and raw-command migration

SSH host-key checks now default to strict. See [migration guide](../../docs/MULTIVENDOR-SSH-MIGRATION.md) before restarting existing installations. Raw commands stay read-only when write tools are enabled.
