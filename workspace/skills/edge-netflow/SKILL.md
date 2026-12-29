---
name: edge-netflow
description: "Read and interpret NetFlow/IPFIX flow data collected on the Edge Border from the host Catalyst 9300 - top talkers, protocol/port mix, conversations, DSCP (QoS) mix, flow rate and collector health. Use when asked who is using bandwidth, what traffic crosses the switch, whether QoS markings are present, or whether flow collection is working. Read-only; the switch-side export config is a staged lab change the owner applies."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "bins": ["python3"] } } }
---

# Edge NetFlow / IPFIX (spec 9000, T107)

The Border runs a small stdlib collector on **UDP 2055** (`NETCLAW_EDGE_FLOW_PORT`, `0` disables; bind via `NETCLAW_EDGE_FLOW_BIND`).
It decodes NetFlow v5, v9 and IPFIX and keeps only **bounded aggregates**: 24 h of 1-minute buckets (top 15 talkers / 15 conversations /
12 port-or-protocol rows per minute plus an exact "other" row), and raw records for the last 5 minutes only. Nothing is stored per flow long-term.

## Where to look
- `/edge` card **NetFlow / IPFIX flows** (read-only API `GET /edge/api/ext/netflow`): talkers with byte bars, protocol/port mix, conversations,
  DSCP mix, flow rate, collector health (exporters, templates, last record age, shed counters, unknown-template drops).
- `/edge` Feeds shows feed `netflow` (stalled after 20 min with no records).
- Posture issues: collector gap, one source above 80% of bytes, unknown-template drops, shedding.

## How to answer
1. Fetch the card data; if `enabled` is false the collector is off, say so and stop.
2. If `health.records_total` is 0: no exporter is sending. The switch side is the staged lab change `scripts/catalyst-edge/lab_stages/netflow.py`
   (Flexible NetFlow, IPFIX to 172.31.254.2:2055, source Vlan3999, input monitors on Vlan3901-3903). Say it is staged, not applied, unless exporters are listed.
3. Top talkers / conversations are by **bytes in the last 15 minutes**; "(other)" is the remainder beyond the kept top rows, not a host.
4. DSCP mix: 0 is best-effort; a large non-zero DSCP share means markings survive that path. Compare with the QoS card before claiming a policy works.
5. Interfaces are shown as SNMP ifIndex; map them with the switch's interface table (`show snmp mib ifmib ifindex`), do not guess names.
6. Counters are exporter-reported; sampling is off by default, and sampled data would read low by the sampling factor.

## Limits
- Read-only. Never change the switch's flow config from here; propose the change and let the owner apply it in LAB MODE.
- IPv4 5-tuple record only; IPv6 and MPLS fields are decoded if present but not part of the staged record.
- Options templates are tolerated and ignored (no sampling-rate or interface-name tables).
- Data is lost on restart (memory only), by design.
