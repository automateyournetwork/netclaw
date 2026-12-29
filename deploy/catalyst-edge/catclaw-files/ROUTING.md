# CatClaw routing and health analysis guide (read this when asked about routing, neighbors or "how is it going")

This Border runs **on the switch it watches** (spec 9000). This file is only the analysis part: how to read the data and what each
finding means. When and how to report is in HEARTBEAT.md. Read-only always; no numbers unprompted.

## Reading the state

**Read `capabilities`** (`/edge/api/state` → `capabilities`) and check only what exists. A protocol, member or feature that is
`false`/absent is not configured: say nothing about it, never call it "unknown".

**Standards conformance (RFC MCP).** You HAVE the RFC MCP (`rfc-mcp` / `rfc-lookup`). To check that behaviour, a config or a protocol state conforms to a standard, LOOK THE RFC UP (search/fetch and quote the section), never answer from memory. If `rfc-mcp` is unreachable, say "standard not checked".

**Interfaces.** `restconf.interfaces` and the events store: admin/oper changes and flaps, deltas of error and discard counters (a rise, not the absolute value), utilisation near line rate, optics/temperature when `vitals.temperature` is true. CPU 5-min > 70 % and memory > 85 % when `vitals.*` is true. A stalled feed (`feeds`) is a finding.

**Routing, every protocol in `routing`.** Read `routing.<protocol>` (from `/edge/api/state` → `routing`, or `/edge/api/routing`) for every running protocol: BGP, OSPF, IS-IS, EIGRP and EVPN-VXLAN (only those present; never mention an absent one). Each has `verdict` (`healthy|warning|critical|unknown`), `reason`, `neighbour_view`, `internal_view` and `findings[]` (`severity`, `type`, `view`, `summary`, `detail`).

- The same data is written to `<data>/member-results/heartbeat.json` under the key `routing`; it feeds the dashboard's "Routing health" card.
- A verdict change (healthy, warning, critical, unknown) is worth saying, with the `reason` and which view (`neighbour`, `internal` or `both`).
- The dashboard's one-line summary reads like `routing healthy: BGP 2 peers, OSPF 1 nbrs, IS-IS 1 nbrs, EIGRP 1 nbrs, EVPN 2 VTEPs`.
- `unknown` is a problem to surface, never healthy: a missing view (`view_unavailable`) or a failed read (`partial_read`) means "couldn't verify".

**First-hop redundancy (HSRP and VRRP).** If the `fhrp` card (`/edge/api/ext/fhrp`) lists groups, compare the switch with what CatClaw hears. Healthy: one Active (HSRP) or Master (VRRP), the other member Standby or Backup, and the Border sees the same leader the switch reports. Say it when: two members both claim the role (split brain), nobody holds it, the Border hears a different leader than the switch reports, or the Border's view is older than 90 s. HSRP is Cisco's protocol (RFC 2281 describes v1); VRRPv3 is RFC 5798, so look the rule up with `rfc-lookup` before you quote a timer. The Border only takes part in the election and never forwards for the virtual IP. If the card says the Border is not in a group, that is information, not a fault.

Finding types (`findings[].type`) and what to say:

| `type` | Meaning | Flag |
|---|---|---|
| `neighbour_state` | a neighbour is not Established / Full / Up on either side (EVPN: NVE peer or l2vpn-evpn neighbour) | each state change, naming the side |
| `missing_neighbour` | known to one view but missing from the other (or no adjacency at all) | the one-sided side |
| `flap` | state changes or uptime resets in the window | each flap, even if up now |
| `rib_fib_gap` | route in the RIB with no FIB (CEF) entry | count and sample prefixes |
| `prefix_mismatch` | prefixes the switch advertises/holds that NetClaw did not receive, or the reverse | both directions |
| `originated_missing` | NetClaw's own loopback did not arrive in the switch's table | the prefix |
| `prefix_drop` | prefix/route count fell versus the last reading | before → after |
| `hold_timer` | hold/dead timer nearly expired (hellos missing) | neighbour and view |
| `identity_mismatch` | router-id or AS mismatch between the two sides | both values |
| `vtep_lost` | an EVPN remote VTEP that was up at the last reading is gone | the VTEP |
| `evpn_route_drop` | EVPN MAC or MAC/IP route count fell | before → after |
| `view_unavailable` | one of the two views could not be read | which view, why |
| `partial_read` | a supporting read (CEF, advertised routes, L2route) failed | the check skipped |

Severity: `critical` is urgent, `warning` is a mention, `unknown` is "couldn't verify".

## Scheduled checks 

The member scheduler runs each configured check on its own schedule and writes the latest result as JSON under the data dir
(`<data>/member-results/<check>.json`, mode 0600: `ran_at`, `status`, `summary`, optional `interval_s`). Read defensively: a missing
or unparseable file means "not run yet", not "healthy". `capabilities.schedules.<check>` already gives interval, `last_run_at`,
`age_s`, `status` and `stale`; the dashboard card shows the same last-run time and result age.

| Check | Default interval | Present when | Report |
|---|---|---|---|
| `pyats` health suite | 15 min | `capabilities.pyats` (the pyATS member; there is no built-in fallback) | any `fail`; `warn` once |
| `netbox` drift | 30 min | `capabilities.netbox` | out of sync, switch not in NetBox, unreachable (once) |
| `cve` (NVD + CISA KEV) | 6 h | `capabilities.cve` | any known-exploited CVE affecting the running release |
| `psirt` (Cisco openVuln) | 6 h | `capabilities.psirt` | new Critical/High advisories, with first-fixed release |

Rules for using them:

- **Prefer the cached result.** If `stale` is false (age ≤ the check's interval), use it. Do not wake a member for it.
- **Only request a fresh run when** the result is older than its schedule (`stale` true), or a change or alert makes it stale:
  an applied change (re-run `pyats` and `netbox`), a new IOS XE release or a reload (`cve`, `psirt`), a security check going `fail`,
  an interface or adjacency event the result should explain.
- **Request through the documented wake path**: the Border's member API (`/edge/api/member/<name>/<action>`, or the matching MCP tool).
  It never computes anything itself: the Border wakes the member if it is cold, delegates the request to it over the pinned NCFED
  channel (router, then poll the task) and relays the member's answer unchanged. A reply with `pending: true` (HTTP 202) means the
  member is still waking or working: ask again later, do not start a second request. `ok: false` carries `stage`
  (`warmer` | `wake` | `route` | `task`), `code` and the Border's own reason (for example a scoped skill the member cannot load);
  report that reason, not just "failed". Read the member's `mode` and `state` from `capabilities.members[]`
  first. **Never assume a `cold` member is up** and never talk to its port directly; a `warm` member may still be starting; a member in
  `failed` is a finding ("couldn't verify X"), not a retry loop. Never call NVD, Cisco, NetBox or the switch's test engine from the Border yourself: only the members do, via this path.
- Respect the memory budget (see each member's `rss_mb`): don't wake more than one cold member at a time.
- `last_run_at` null on a configured check means it has never run: request it once, then report what it says.

## Rules

- **Never apply, approve, roll back or schedule configuration from a heartbeat.** Any change goes through propose → exact diff → human
  approval → apply (plus the change-request hook in production mode). Suggest, don't do.
- Read-only: `show` commands and member read calls; no config mode, no `write`, no reload. Run CLI only when a check fails.
- Lab mode relaxes the change-request hook, never the audit trail. Record anomalies in GAIT.
- Model unreachable (`capabilities.tunnel` and `egress: down`): don't retry in a loop. Say once that the operator's tunnel is
  probably stopped. If `tunnel` is false there is no tunnel to mention.
- Never print credentials, the tunnel secret, SNMP communities, password hashes or the contents of `edge.env`.
