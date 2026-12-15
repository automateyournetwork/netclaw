# Live results: Palo Alto Panorama MCP (spec 228)

Date: 2026-12-15. Branch `226-panorama-readonly-mcp` at `f5ab69ef` (before the rebase onto 2.1.5 and the renumbering to spec 228; the server code is unchanged since).
Product: Palo Alto Panorama, PAN-OS 11.1.16-h4, model M-200 (a release line listed in `TESTED_ON`).
Client: Linux x86_64 container, Python 3.12.16, fastmcp 4.1.2, mcp 2.3.0, requests 2.34.2.
Account: an API key whose admin role has XML API Report, Log, Configuration, Operational Requests
and Export only (no Commit). TLS verified with a private CA bundle (`PANORAMA_CA_BUNDLE`).

Read-only run: only the probe and the 12 tools were called. Nothing was committed, pushed or changed.
No site names, addresses or rule names are recorded here; inputs are shown as placeholders.

## Offline suite

`python -m pytest -q tests/panorama`: **55 passed** in 5.3 s (before any live call).

## Probe (`python3 mcp-servers/panorama-mcp/probe.py`)

Exit code 0, about 60 Panorama calls in all.

| Check | Result | Time | Counts |
|---|---|---|---|
| API type `op` (show system info) | PASS | 1,650 ms | |
| API type `config` (show shared tags) | PASS | 1,177 ms | |
| API type `log` (1 system log row) | PASS | 896 ms | |
| API type `report` (top applications, 15 min, top 1) | PASS | 1,035 ms | |
| `show devices all` | PASS | 439 ms | about 100 kB |
| `show devicegroups` | PASS | 493 ms | about 100 kB |
| `show template-stack` | PASS | 552 ms | about 100 kB |
| `show jobs all` | PASS | 595 ms | about 1.5 MB |
| `show high-availability state` | PASS | 404 ms | 2 kB |
| state (firewalls, device groups, stacks) | PASS | 2,039 ms | about 40 firewalls (all connected), about 40 device groups, a few template stacks |
| policy snapshot (rules and objects of every scope) | PASS | 24,885 ms | about 40 scopes, about 800 rules, about 2,500 address objects |

The probe marked all 12 tools as usable (`tools.*.ok = true`).

## Tools through the MCP server (stdio, `fastmcp.Client`)

The handshake listed 12 tools. Each call below went through `server.py` over stdio. "Right?" says how
the answer was checked. The API key was searched for in the text of every answer: **not found in any**.

| Tool | Arguments | Result | Time | Rows | Right? |
|---|---|---|---|---|---|
| `panorama_health` | none | PASS | 3.97 s | status `ok`; all firewalls connected (about 40); about 45 jobs in 24 h | Yes: version, model and firewall count equal the probe; `tls_verified` true |
| `panorama_firewalls` | none | PASS | 0.01 s (state cached by the health call) | about 40 | Yes: equals the probe count, not truncated |
| `panorama_device_groups` | none | PASS | 0.01 s (cached) | about 40 device groups, a few template stacks | Yes: equals the probe counts |
| `panorama_jobs` | since 24h (default) | PASS | 0.59 s | about 45 | Yes: same total as `panorama_health` |
| `panorama_logs` | log_type traffic, since=1h | PASS | 2.24 s | 50 (truncated at the limit) | Yes: 50 traffic rows inside the window, newest first; one row was used as the known flow below |
| `panorama_top_report` | applications, 24h, top 10 | PASS | 1.01 s | 10 | Yes: 10 rows, scope all firewalls, period bounds present |
| `panorama_audit_check` | since 30d (default) | PASS | 1.03 s | about 60 rules from about 300 config-log rows; every verdict kind except before_enforcement appeared (no_ticket and uncommented most often) | Yes: one `ok` rule re-checked with `panorama_rule_audit_comments`, same verdict |
| `panorama_find_rules` | name=`<rule>` (the rule of the known flow) | PASS | 27.12 s (first policy read of the process; cached after) | 5 | Yes: the exact rule is among the hits |
| `panorama_find_rules` | address=`<internal ip>` | PASS | 26.81 s (new process, first policy read) | under 20 | Yes: every rule returned names an object or group that `panorama_find_object` returned for the same address |
| `panorama_find_rules` | address=`<external ip>`, include_any=true, limit 500 | PASS | 0.17 s (cached) | about 250 | Yes: includes the rule the flow was logged under; without include_any the count is 0, as designed |
| `panorama_find_object` | query=`<internal ip>` | PASS | 0.03 s (cached) | 2 address objects, 2 groups | Yes: both objects' values cover the address |
| `panorama_find_object` | query=`<external ip>` | PASS | 0.03 s | 0 | Yes: no object covers that address (it is reached through `any`) |
| `panorama_policy_match` | firewall=`<firewall>`, source, destination, port, tcp, zones and application of a traffic log row from the last hour | PASS | 0.49 s | 1 | Yes: the rule returned is the rule the firewall logged for that flow |
| `panorama_rule_audit_comments` | rule=`<rule>`, device_group=`<device group>` | PASS | 12.9 s (7.4 s in Panorama) | 1 result, about 20 history rows | Yes: verdict `ok`, the same as `panorama_audit_check` gave |
| `panorama_firewall_show` | firewall=`<firewall>`, what=system | PASS | 0.94 s | 17 fields | Yes: the firewall and serial are those of the log row |

## Notes on this environment (not defects)

- `PANORAMA_AUDIT_REQUIRED_SINCE` was not set for the run, so the audit tools report
  `audit_required_since: null` and never use the `before_enforcement` verdict. A site that enforces
  audit comments should set it.
- `panorama_health` reports failed content-update jobs in the last 24 hours. That is the state of
  this Panorama, reported correctly; the tool's own status is `ok`.
- The first rule or object search of a server process reads the configuration of every scope
  (about 25 s for about 40 scopes here). Later searches in the same process answer from the 5-minute cache
  in well under a second. The two 27 s rows above are that first read, in two separate processes.

## Fixes made

None. The offline suite, the probe and all 12 tools passed against PAN-OS 11.1.16-h4 without a code
change.
