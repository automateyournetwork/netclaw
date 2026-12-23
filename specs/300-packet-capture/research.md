# Research

Tested on 2026-12-23 on a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01.

| Finding | Decision |
|---|---|
| The switch can print a captured packet as hexadecimal text | Build the pcap from that text. No TFTP, SCP or flash is needed |
| The capture needs the port, match and limits in one command | Send them together, so that a capture without limits cannot exist |
| Captures are not part of the running configuration | Remove the capture in every case, and never save the configuration |
| A match works in one direction only | Say so in the tool and in the skill |
| The control plane did not show traffic of the management port | Say so. Otherwise an empty capture looks like a fault |
| The brief view shows the original size of a shortened packet | Store that size in the pcap, so that tools show it as shortened |
| `packet-analysis` accepts an absolute path | Hand over the path. No copy is needed |
