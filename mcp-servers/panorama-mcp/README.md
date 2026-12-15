# panorama-mcp (spec 228)

Read-only MCP access to Palo Alto Panorama (PAN-OS XML API) and, through it, its managed firewalls.
Tested on PAN-OS 11.1. Skill: `paloalto-panorama`.

## What the account needs

A Panorama administrator account used only by this server, with a custom **Panorama admin role**
(Panorama > Admin Roles) that has:

- **XML API**: Report, Log, Configuration and Operational Requests enabled;
- **XML API**: Commit, Import, Export and User-ID Agent disabled (the server never uses them);
- Web UI and REST API: nothing needed.

A missing XML API right stops only the tools that need it: `python3 mcp-servers/panorama-mcp/probe.py`
shows which.

The server holds a PAN-OS **API key**, never the password. Make the key once, in your own terminal:

```
python3 mcp-servers/panorama-mcp/keygen.py <username> --host https://panorama.example.com [--ca /path/to/ca.pem]
```

It asks for the password at a hidden prompt, sends it once to Panorama by POST, stores
`PANORAMA_HOST` and `PANORAMA_API_KEY` through NetClaw's private env writer (`scripts/write-env.py`,
mode 600, default `~/.openclaw/.env`), never prints the key, and checks it with one
`show system info`. The key stops working when the account's password changes: run keygen again.

## Tools

| Tool | Answers |
|---|---|
| `panorama_health` | PAN-OS version, HA and config sync, firewalls connected, pushes out of sync, failed jobs (24 h) |
| `panorama_firewalls` | Each firewall: IP, model, PAN-OS, HA, device group, template stack, sync state, content versions |
| `panorama_device_groups` | Device groups and template stacks, members, sync state, last push |
| `panorama_jobs` | Content, WildFire and other jobs with the firewalls that failed |
| `panorama_find_rules` | Rules in Shared and every device group; IPs resolved through objects and nested groups |
| `panorama_find_object` | Objects and groups that contain an IP, or what an object expands to |
| `panorama_policy_match` | Which rule a flow hits, asked of the firewall itself |
| `panorama_logs` | Traffic, threat, URL, system and config logs, with filters |
| `panorama_rule_audit_comments` | One rule's audit comments and change history, renames followed, with a verdict |
| `panorama_audit_check` | Every rule changed in a window (default 30 days) with a verdict, worst first |
| `panorama_top_report` | Panorama's predefined top-N reports over a period, for all firewalls or one device group |
| `panorama_firewall_show` | Interfaces, routes, ARP, sessions, HA, resources, VPN, BGP, system on one firewall |

Rules and objects are read once per device group and cached for 5 minutes; firewall and
device-group state for 60 s.

## Settings

| Setting | Used for | Default |
|---|---|---|
| `PANORAMA_HOST` | `https://<panorama>`: the name its certificate was issued for | required |
| `PANORAMA_API_KEY` | The PAN-OS API key from `keygen.py`; sent in the `X-PAN-KEY` header, never in a URL | required |
| `PANORAMA_KEY_USER` | The account the key belongs to; only shown by `panorama_health` | none |
| `PANORAMA_CA_BUNDLE` | The CA that signs Panorama's certificate | system CAs |
| `PANORAMA_VERIFY_TLS` | `false` switches certificate checking off (last resort; `panorama_health` shows it) | `true` |
| `PANORAMA_TIMEOUT` | Seconds per request | 60 |
| `PANORAMA_LOG_TIMEOUT`, `PANORAMA_REPORT_TIMEOUT` | Seconds a log query / report may take in all | 120 / 300 |
| `PANORAMA_RATE`, `PANORAMA_CONCURRENCY` | Requests started per second / in flight at once | 2 / 2 |
| `PANORAMA_POLICY_CACHE_SECONDS`, `PANORAMA_STATE_CACHE_SECONDS` | Cache lifetimes | 300 / 60 |
| `PANORAMA_AUDIT_REQUIRED_SINCE` | `YYYY-MM-DD[ HH:MM]` when audit comments became required; earlier changes are `before_enforcement` | none |
| `PANORAMA_AUDIT_TICKET_REGEX` | What counts as a ticket reference in a comment (case-insensitive) | change request, CR, CHG, INC, RITM, REQ + number |
| `PANORAMA_AUDIT_MAX_PAGES` | Config-log pages of 500 rows the audit tools read per call | 20 |

`PANOS_HOSTNAME` and `PANOS_API_KEY` (the earlier Panorama integration's settings) are still read
when the new names are unset, and will be removed in a later release.

## Read-only by design

- `panorama_mcp/panos.py` has one network method, a GET to `/api/`, and never follows redirects. A
  403 for a bad or revoked key is not retried: the server stops calling Panorama until it restarts.
- `panorama_mcp/guard.py` checks every request before it leaves:
  - `op`: only `<show>` (one path, allow-listed first word) and `<test><security-policy-match>` / `<nat-policy-match>`;
  - `config`: only `get` / `show`, on rulebases, objects, tags, zones, external lists or one whole device group;
  - `log`: five log types, at most 500 rows;
  - `report`: only `dynamic` reports from an allow list of predefined top-N reports, at most 50 rows;
  - everything else (commit, import, export, keygen, user-id, config writes) is refused.
- Admin accounts, credentials, certificates, keys and authentication settings are refused. Fields
  with secret-looking names are redacted, and every answer is scanned for secret-looking values.
  Log filters are built from validated values, never raw query text.
- `keygen.py` is the only code that sends a password or uses POST. You run it by hand; the server
  never calls it.

## Test

```
python3 -m pytest tests/panorama                  # offline, no Panorama needed
python3 mcp-servers/panorama-mcp/probe.py         # live read-only check: versions, timings and counts only
```
