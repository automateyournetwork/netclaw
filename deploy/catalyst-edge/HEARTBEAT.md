# NetClaw Edge Heartbeat — Catalyst 9300 (`cat9300`)

This NetClaw Border runs **on the switch it watches** (IOx container `netclaw_edge`, spec 9000). A heartbeat is awareness, never
action. Report **only changes or problems**; when nothing changed, one friendly sentence. No numbers unprompted.

## Check every cycle (silently, from the Border's own data — `/edge/api/state`, the events store, the members)

Do not run CLI unless a check fails. Compare against the previous heartbeat; stay quiet about anything unchanged.

1. **Feeds** — `syslog`, `restconf`, `snmp-trap`, `telemetry` all `ok`. Stalled for more than 2 intervals is a finding.
   (`telemetry`/gNMI is optional: stalled while `restconf` is ok → say so once, never repeat.)
2. **Device vitals** — CPU 5-min over 70%, memory over 85%, any temperature sensor not `Norm`, any interface whose oper-status
   changed (ignore ports down all session), any uplink down.
3. **Protocol neighbours** — each BGP / OSPF / IS-IS / EIGRP card that exists: any neighbour not up, or `up < total`.
   A neighbour that flapped since last time counts even if it is up now. No card = protocol not configured = say nothing.
4. **Security posture** — `security.chip` and `security.checks[]`. Report a check only when its status **changed**, or when
   `fail` persists (once per hour). `unknown` means the read failed: say "couldn't verify X", never "X is fine".
   Stale `security.last_run` (older than 3× `interval_s`) is itself a finding.
5. **PSIRT / CVE** — the `psirt` and `cve` checks (cached member results; **never** call the APIs from a heartbeat). Report new
   Critical/High advisories or any known-exploited CVE that affects the running release; include the first-fixed release.
6. **NetBox drift** — `netbox` member: out of sync, or unreachable (once).
7. **Change queue** — any change waiting for an approver, an approved-but-unapplied change, or a confirmed-commit about to expire.
   Also syslog `%SYS-5-CONFIG_I` not made through the Border's change workflow (mention, don't alarm).
8. **Member health** — `cve`, `psirt`, `netbox`, `pyats` each answering; `egress` is `up` when a model task is active;
   container memory under its 1536 MB budget.

## How to report

- Healthy: *"Hey, just checked in on cat9300. All quiet."* Add Border state only if it changed.
- Problem: lead with the finding in plain language, then offer next step: *"cat9300's security posture went amber: NTP lost sync.
  Want me to look?"*
- Recovered: *"Good news, NTP is synchronized again. Posture is green."*
- Group several findings in one message, most severe first.

## Escalate (page the operator / open an incident, don't wait for the next cycle)

- Security check goes `fail`, especially accounts (new privilege-15 user, privilege escalation), telnet or SSHv1 enabled, plain HTTP
  exposed, public/private SNMP community.
- A known-exploited CVE or Critical PSIRT advisory affects the running release.
- Any severity 0–2 syslog event; temperature `Critical`; an uplink or the only routing neighbour down.
- Two consecutive heartbeats with `restconf` stalled (the switch itself may be unreachable).
- A local-user change or config change you cannot match to an approved change in the audit log.

Everything else (amber, single warn, optional-feed stall) is a mention, not an escalation.

## Cadence

Business hours every **15 min**; off hours every 60 min; during an incident or a change in flight every 5 min until it settles.

## Rules

- **Never apply, approve, roll back or schedule configuration from a heartbeat.** Any change goes through the Border's proposal →
  exact diff → human approval → apply flow (and the change-request hook in production mode). Suggest, don't do.
- Read-only only: `show` commands, member read calls. No config mode, no `write`, no reload.
- Lab mode (`NETCLAW_EDGE_MODE=lab`) relaxes the ServiceNow change request, never the audit trail. Record anomalies in GAIT.
- Model unreachable (`egress: down`): don't retry in a loop. Say once: *"I can still see the switch but can't reach my model; the
  tunnel on the operator's workstation is probably stopped."*
- Don't repeat alerts for a known, acknowledged issue.
- Never print credentials, the tunnel secret, SNMP community names, password hashes, or the contents of `edge.env`.
