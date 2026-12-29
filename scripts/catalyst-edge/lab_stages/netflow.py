"""Lab stage: Flexible NetFlow with IPFIX export to the Border's local collector (spec 9000, T107). STAGED, not applied; the lead's driver loads it.

Export:  flow exporter -> 172.31.254.2 UDP 2055 (the Border on the AppGig side), sourced from Vlan3999 (global routing table, i.e. vrf default,
         so there is no `vrf` keyword), IPFIX, data template refresh 60 s, options template refresh 300 s.
Record:  IPv4 5-tuple (protocol, src/dst address, src/dst port) + DSCP + input interface; collects output interface, 64-bit byte/packet counters,
         absolute first/last timestamps. Matches exactly the fields flowstore.py reads (fields 1,2,4,5/195,7,8,10,11,12,14).
Monitor: cache timeout active 60 s / inactive 15 s (1-minute data fits the collector's 1-minute buckets).
Applied: INPUT on LAB_INTERFACES only (the routed lab SVIs from the `vrfs` stage: RED/BLUE/GREEN, i.e. where lab traffic to/from the FRR router
         is routed). Never Vlan3999 / AppGigabitEthernet1/0/1: monitoring the export path would export the exports (a feedback loop) and add
         load on the app link; the collector already sees what it needs from the lab SVIs.  Output direction is OUTPUT_OPTIONAL, not applied
         by default (see caveats).  The `vrfs` stage must have run first (Vlan3901-3903 must exist) -- `needs` is left empty per the stage format.

CAVEATS (from the IOS XE 17.x/Catalyst 9300 Flexible NetFlow guides and what I know of 26.02; NOT confirmed on this switch):
  * Needs Network Advantage (DNA licence not required for FNF itself on 9300); unconfirmed for the 26.02 image on this unit.
  * Catalyst 9300 supports FNF on SVIs, routed and L2 ports; the number of simultaneously applied monitors per interface/direction is limited
    (one IPv4 monitor per direction), and the hardware flow table is shared (TCAM/flow cache size is finite) -- watch `show platform hardware fed switch active fnf ...`.
  * Egress (output) FNF on the 9300 has direction-specific limits: `match interface input` / `collect interface output` semantics differ for
    egress and the egress cache is smaller; test on ONE interface before adding more. Hence input-only by default.
  * `collect timestamp absolute first|last` and `match ipv4 dscp` are accepted by the 9300 CLI in the guides, but verify on 26.02 (the driver stops at the first failed check).
  * Template/option timer keywords: `template data timeout`, `template options timeout` (exporter submode). `option interface-table` is optional and not used
    (the collector ignores options data; interface names are not needed, ifIndex is shown).
  * Sampling is OFF. If the box shows CPU/flow-cache pressure add a `sampler` (e.g. `sampler NC-S` / `mode random 1 out-of 100`) and `ip flow monitor M sampler NC-S input`;
    the collector does not scale sampled counts (they would read low by the sampling factor).
"""
import re
EXPORTER, RECORD, MONITOR = "NC-EDGE-EXP", "NC-EDGE-REC", "NC-EDGE-MON"
COLLECTOR, PORT, SOURCE = "172.31.254.2", 2055, "Vlan3999"
_C = re.escape(COLLECTOR)
LAB_INTERFACES = ["Vlan3901", "Vlan3902", "Vlan3903"]
OUTPUT_OPTIONAL = []      # add interface names here to ALSO monitor egress after the input check passes (see caveats)

STAGE = {
    "name": "netflow",
    "order": 30,
    "wait": 5,
    "config": [
        f"flow exporter {EXPORTER}",
        "description NetClaw Edge Border collector (IPFIX)",
        f"destination {COLLECTOR}",
        f"source {SOURCE}",
        f"transport udp {PORT}",
        "export-protocol ipfix",
        "template data timeout 60",
        "template options timeout 300",
        "exit",
        f"flow record {RECORD}",
        "description IPv4 5-tuple, DSCP, interfaces, counters",
        "match ipv4 protocol",
        "match ipv4 source address",
        "match ipv4 destination address",
        "match transport source-port",
        "match transport destination-port",
        "match ipv4 dscp",
        "match interface input",
        "collect interface output",
        "collect counter bytes long",
        "collect counter packets long",
        "collect timestamp absolute first",
        "collect timestamp absolute last",
        "exit",
        f"flow monitor {MONITOR}",
        f"exporter {EXPORTER}",
        f"record {RECORD}",
        "cache timeout active 60",
        "cache timeout inactive 15",
        "exit",
    ] + [l for i in LAB_INTERFACES for l in (f"interface {i}", f"ip flow monitor {MONITOR} input", "exit")]
      + [l for i in OUTPUT_OPTIONAL for l in (f"interface {i}", f"ip flow monitor {MONITOR} output", "exit")],
    "checks": [
        (f"show running-config | section flow exporter {EXPORTER}", r"export-protocol ipfix[\s\S]*", "exporter configured for IPFIX"),
        (f"show running-config | section flow exporter {EXPORTER}", rf"destination {_C}", "exporter points at the Border"),
        (f"show flow exporter {EXPORTER}", rf"Flow Exporter {EXPORTER}", "exporter object exists"),
        (f"show flow monitor {MONITOR}", rf"Flow Monitor {MONITOR}", "monitor object exists"),
        (f"show flow interface {LAB_INTERFACES[0]}", rf"{MONITOR}", "monitor applied to the first lab interface (input)"),
        (f"show flow exporter {EXPORTER} statistics", rf"{EXPORTER}", "exporter statistics readable (packets-sent counter is read by the lead after traffic)"),
    ],
    "rollback": [l for i in OUTPUT_OPTIONAL for l in (f"interface {i}", f"no ip flow monitor {MONITOR} output", "exit")]
      + [l for i in LAB_INTERFACES for l in (f"interface {i}", f"no ip flow monitor {MONITOR} input", "exit")]
      + [f"no flow monitor {MONITOR}", f"no flow record {RECORD}", f"no flow exporter {EXPORTER}"],
    "needs": [],
}
