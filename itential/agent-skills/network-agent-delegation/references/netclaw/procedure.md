# NetClaw: delegate a read-only request

## 1. Choose the cluster

Pick the Border that owns what the request needs. On this platform the Border is on cluster
`NetClaw`, with these members:

| Member | What it answers | Guide |
|---|---|---|
| netbox | NetBox inventory: devices, sites, prefixes, IPs, VLANs, interfaces, cables | `references/netclaw/members/netbox.md` |
| pyats | Live show output and health from the lab testbed (routers R1, R2; switches SW1, SW2) | `references/netclaw/members/pyats.md` |
| cml | CML labs and nodes: which labs exist, their state, node state | `references/netclaw/members/cml.md` |
| itential | The Itential Platform: health, adapters, applications, workflows, jobs | `references/netclaw/members/itential.md` |

Open the member's guide before choosing a capability: it lists every capability the member
offers, what each one does, and which ones are writes you must not use.

If none fits, call the status and member tools before deciding. If still none
fits, report **no capable member** and say which clusters you checked.

## 2. Confirm the capability

Pick a read capability from the member's guide. If the guide and the live list might differ,
call the members tool (or the capabilities tool for one member) and use the exact name returned.
Common choices:

- netbox: `netbox-reconcile` for any NetBox lookup.
- pyats: `pyats-health-check` for show version, uptime, CPU and memory; `pyats-routing` for
  routing tables and protocol neighbours; `pyats-network` for interfaces; `pyats-troubleshoot`
  for a fault hunt.
- cml: `cml-admin` for labs and system state; `cml-node-operations` for node state.
- itential: `admin-platform` for health, adapters and applications; `operator` for jobs and
  workflows.

## 3. Delegate

Call the delegate tool with the member, the capability, and request text that:

- starts with "Read-only:",
- names the devices, objects or ranges,
- says exactly what to return (for example "a table of hostname, version and uptime").

Pass the platform reference. Success: the response has `ok` true and a `job_id`.

Errors:
- **denied**: the member name is wrong, or the capability looks like a change. Recheck the member
  list once; if the name was right, report **refused**. Do not rephrase the request to get past it.
- **member_unavailable**: retry once after 30 seconds, then report **no capable member**.
- **No connection found to Gateway**: the Border is restarting. Wait 40 seconds and retry once.

For an open question that spans members ("what does the network look like?"), use the ask tool
instead of delegate, with the same rules for the request text.

## 4. Wait for the result

Call the job result tool with the `job_id`. While the status is `running`, call it again; each
call waits up to 20 seconds. Stop after 10 minutes and report **timed out** with the job id.

If the status is `error`, report **no capable member** (code `member_unavailable`) or
**timed out** (code `timeout`), with the job id.

Success: status `done` and a non-empty result. Report it as **answered**, keeping tables and
numbers exactly as returned. If the result itself says the member could not do the work, report
that text as the answer; do not compute the answer yourself.

## 5. Evidence

When asked for proof or an audit trail, call the audit lookup tool with the same platform
reference and summarise the records (time, member, capability, outcome).
