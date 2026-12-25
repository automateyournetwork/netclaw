# Research

- Existing NetClaw parts (#481 section 2): pyATS/Genie parsers, ASA/FMC skills, Batfish and SuzieQ integrations,
  the F5 MCP server. They each answer one device or one question; none walks a flow across devices or produces a
  verdict with evidence classes. The engine is therefore new, standard library only, and takes evidence as data so
  later milestones can feed it from those integrations (pyATS, SuzieQ, Batfish) instead of only its own collector.
- Live lab survey (workshop lab, 2026-12-19, read-only): CSR1000v IOS-XE 17.03.05 with one active interface, a
  default route to an unmanaged AWS gateway, NAT inside/outside roles but no NAT rules, and a shut subinterface
  (Gi1.800, 192.168.10.1/24). BIG-IP 14.1.5.2, LTM only, one self IP on the same /20, five pools with members
  down or unchecked, no virtual servers, and a self-allow default list without tcp:443.
- IOS closes an SSH session after one exec, so the collector opens one channel per command.
- BIG-IP `allowService: ["default"]` refers to `net/self-allow` defaults, which differ by platform and version; the
  collector fetches them instead of assuming a list.
- `show ip route` interface field was initially mistaken for an age field; ages are now matched by pattern.

## Hostname follow-up

The address pattern tried IP characters first, so it could truncate a destination hostname
beginning with hexadecimal characters. For example, `from db01.example.com to app.example.com tcp 443`
preserved the source but returned `a` as the destination. The existing `resolve_endpoint`
already distinguishes addresses, networks and names once it has the full input.

## Port validation

On the workshop snapshot, `tcp 123456` selected `12345` and `tcp 443 - 445` selected only `443`.
Both plain-language patterns stopped after five digits and recognized only compact ranges.
JSON integers bypassed the validation used for strings, so `70000` produced a collection error
and Python treated `true` as an integer. The string `"70000"` already prompted for a port.
