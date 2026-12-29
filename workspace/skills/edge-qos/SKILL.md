---
name: edge-qos
description: "Read-only QoS review of the Catalyst 9300 this Edge Border runs on - MQC policies per interface, per-class packets and drop percent, hardware queue drops, uplinks with no service-policy, DSCP matching and marking. Use when asked about QoS, DSCP, queue drops, voice/priority traffic or congestion on the switch. Not for changing policy except through the approved lab stage."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "bins": ["python3"] } } }
---

# Edge QoS (Catalyst 9300, MQC)

QoS here is MQC: `class-map` (classify, usually on DSCP), `policy-map` (act: priority, bandwidth remaining, police, set dscp) and
`service-policy input|output` on a physical port. Each port has 8 egress queues; queuing policies attach to physical ports only.

## Where to look (read-only)

- Card and API: `/edge/api/ext/qos`; issues appear in `edge_posture` with area `qos`.
- `device_show('show policy-map interface')` (all) or `... interface <if>`, `show class-map`, `show policy-map`.
- Best effort, may be absent on a train: `show platform hardware fed switch active qos queue stats interface <if>`, `show mls qos`.

## Reading it

- Drop % per class = drops / matched packets. Under 1% is normal; 1-5% attention; over 5% high.
- A priority class (`priority level 1`) that drops has exceeded its policer: compare its percent with the real voice load.
- A non-priority class losing nearly everything while the priority class is busy is a starvation sign.
- A policy with all-zero counters is idle, mis-directed, or its class-maps never match.
- A connected uplink with no service-policy is best effort. AppGigabitEthernet ports (the app-hosting link) are not uplinks.
- The lab stage (`scripts/catalyst-edge/lab_stages/qos.py`) attaches LAB-QOS-IN / LAB-QOS-OUT to one spare access port only, never the AppGig management trunk, and has rollback lines. The lead applies it, not this skill.

## Standards: do not guess, look them up

For any conformance question use the `rfc-mcp` tool: RFC 2474 (DiffServ field), RFC 2475 (architecture), RFC 4594 (service class
configuration guidelines, the source of EF/AF41/AF21/CS1 usage), RFC 3168 (ECN), RFC 8325 (DSCP mapping for Wi-Fi) where relevant.
**RFC 4954 is not QoS**: it is SMTP Authentication. If someone cites it for QoS, correct them and look up the right RFC.

Never claim a QoS fault is fixed without re-reading the counters; counters only move with traffic.
