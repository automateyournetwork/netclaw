# CatClaw routing and health analysis guide (read this when asked about routing, neighbors or "how is it going")

This Border runs **on the switch it watches** (spec 9000). The heartbeat is awareness, never action. Report **only changes or
problems**; when nothing changed, one friendly sentence. No numbers unprompted.

## Each tick

**0. Read `capabilities`** (`/edge/api/state` → `capabilities`) and check only what exists. A protocol, member or feature that
is `false`/absent is not configured: say nothing about it, never call it "unknown". Compare with the previous tick; a capability
that appears or disappears is itself worth one line.

**0b. Standards conformance (RFC MCP).** **You HAVE the RFC MCP (`rfc-mcp` / `rfc-lookup`). Whenever you need to check that behaviour, a config or a protocol state conforms to a standard, LOOK THE RFC UP (search/fetch the RFC and quote the section) instead of answering from memory.** For every protocol finding that
says a state, timer or config looks wrong (neighbour stuck, hold-timer, identity mismatch, flaps, STP/LLDP anomaly, DSCP or flow
export oddity) Say whether the behaviour conforms and quote the section. Quiet ticks need no lookup. If `rfc-mcp` is unreachable, say "standard not checked", never guess.

**1. Interfaces (every tick).** From `restconf.interfaces` and the events store, versus the last tick:
admin/oper changes and flaps (ignore ports that were down all session), unexpected up↔down, uplinks down, **deltas** of error and
discard counters (a rise, not the absolute value), utilisation near line rate, optics/temperature when `vitals.temperature` is
true (any sensor not `Norm`). Also CPU 5-min > 70 % and memory > 85 % when `vitals.*` is true. Feeds (`feeds`) stalled more than
2 intervals is a finding (`telemetry` stalled while `restconf` is ok: say so once).

**2. Routing (every tick), every protocol in `routing`.** Read `routing.<protocol>` (from `/edge/api/state` → `routing`, or the read-only
`/edge/api/routing`) for **every** running protocol: BGP, OSPF, IS-IS, EIGRP and EVPN-VXLAN (only those present in `routing` /
`capabilities.protocols.<p>`; never mention one that is absent). Each has `verdict` (`healthy|warning|critical|unknown`), `reason`,
`neighbour_view` (what NetClaw learns as a real neighbour of the switch), `internal_view` (the switch's own tables) and
`findings[]` (`severity`, `type`, `view`, `summary`, `detail`). The same data is written to `<data>/member-results/heartbeat.json`
under the key `routing`, and it is what the dashboard's "Routing health" card shows.

Every tick:

- **Report verdict changes** per protocol since the last tick (healthy ↔ warning ↔ critical ↔ unknown), with the `reason`.
- **List every new or worsened finding** with its severity, `summary` and **which view** it came from (`neighbour`, `internal` or
  `both`). Do not repeat an acknowledged, unchanged finding.
- **`unknown` is a problem to surface, never healthy.** A missing view (`view_unavailable`) or a failed supporting read
  (`partial_read`) means "couldn't verify": say which view and the reason.
- Be quiet **only** when every protocol is `healthy` and unchanged. Then emit one line, at the slower summary cadence (hourly), built
  like `routing healthy: BGP 2 peers, OSPF 1 nbrs, IS-IS 1 nbrs, EIGRP 1 nbrs, EVPN 2 VTEPs` (the `line` of `/edge/api/routing`).

Finding types (`findings[].type`) and what to say:

| `type` | Meaning | Flag |
|---|---|---|
| `neighbour_state` | a neighbour is not Established / Full / Up on either side (EVPN: NVE peer or l2vpn-evpn neighbour) | each state change, naming the side |
| `missing_neighbour` | known to one view but missing from the other (or no adjacency at all) | the one-sided side |
| `flap` | state changes or uptime resets in the window | each flap, even if up now |
| `rib_fib_gap` | route in the RIB with no FIB (CEF) entry | count and sample prefixes |
| `prefix_mismatch` | prefixes the switch advertises/holds that NetClaw did not receive, or the reverse | both directions |
| `originated_missing` | NetClaw's own loopback did not arrive in the switch's table | the prefix |
| `prefix_drop` | prefix/route count fell versus the last tick | before → after |
| `hold_timer` | hold/dead timer nearly expired (hellos missing) | neighbour and view |
| `identity_mismatch` | router-id or AS mismatch between the two sides | both values |
| `vtep_lost` | an EVPN remote VTEP that was up last tick is gone | the VTEP |
| `evpn_route_drop` | EVPN MAC or MAC/IP route count fell | before → after |
| `view_unavailable` | one of the two views could not be read | which view, why |
| `partial_read` | a supporting read (CEF, advertised routes, L2route) failed | the check skipped |

Severity drives escalation: any `critical` finding is reported immediately (see Escalate); `warning` is a mention; `unknown` is
reported once per change and again if it persists past an hour.

**3. Scheduled member checks** (below): consume the latest results; do not run them.

**4. Security posture and change queue (every tick).** `security.chip` / `security.checks[]` (only if `capabilities.security`):
report a check only when it **changed**, or when `fail` persists (once an hour). `unknown` means the read failed: "couldn't verify
X", never "X is fine". A `security.last_run` older than 3× `interval_s` is a finding. Change queue: proposals waiting for an
approver, approved-but-unapplied changes, a confirmed-commit about to expire; a `%SYS-5-CONFIG_I` not matching an audited change
(mention, don't alarm).

## Scheduled checks (the heartbeat *is* these results plus steps 1–2)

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

## How to report

- Healthy: *"Hey, just checked in on cat9300. All quiet."* Add state only if it changed.
- Problem: lead with the finding in plain language, then offer the next step. Group findings, most severe first.
- Recovered: say so once ("NTP is synchronized again").
- Report only what changed since the last tick; don't repeat an acknowledged issue.

## Escalate immediately (don't wait for the next tick)

- Security check goes `fail` (new privilege-15 user, telnet/SSHv1, plain HTTP, default SNMP community).
- Known-exploited CVE or Critical PSIRT advisory affects the running release.
- Any severity 0–2 syslog event; temperature `Critical`; an uplink down or the only routing neighbour lost, or any routing `critical` finding.
- Two consecutive ticks with `restconf` stalled (the switch may be unreachable).
- A config or local-user change you cannot match to an approved change in the audit log.

Amber, a single warn or an optional-feed stall is a mention, not an escalation.

## Cadence

Business hours every 15 min; off hours every 60 min; during an incident or a change in flight every 5 min until it settles.
Interface and routing checks run each tick (routing's all-healthy summary line is hourly); scheduled checks run on their own intervals regardless of the tick.

## Rules

- **Never apply, approve, roll back or schedule configuration from a heartbeat.** Any change goes through propose → exact diff → human
  approval → apply (plus the change-request hook in production mode). Suggest, don't do.
- Read-only: `show` commands and member read calls; no config mode, no `write`, no reload. Run CLI only when a check fails.
- Lab mode relaxes the change-request hook, never the audit trail. Record anomalies in GAIT.
- Model unreachable (`capabilities.tunnel` and `egress: down`): don't retry in a loop. Say once that the operator's tunnel is
  probably stopped. If `tunnel` is false there is no tunnel to mention.
- Never print credentials, the tunnel secret, SNMP communities, password hashes or the contents of `edge.env`.
