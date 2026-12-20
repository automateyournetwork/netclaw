# Verification

## Offline
`tests/reachability/test_reachability_zones_topology_269.py` (12 tests):
- the zone-based firewall parser;
- an inspected flow, with its reply following the session;
- `pass` blocking the reply without a reverse zone-pair;
- `class-default` drop and an access-group match;
- unzoned interfaces, a missing zone-pair, intrazone traffic and self;
- an uncollected policy section giving CONDITIONAL;
- conditional collection of the zone section;
- topology relationships with evidence, classification and time;
- BIG-IP route domains as logical contexts;
- inferred and simulation evidence classes;
- stored conclusions that are valid, invalidated (for this flow and others), expired, and free of output, in a 0600 file;
- fingerprints.

`tests/reachability` plus protected reachability: 199 passed. One regression surfaced and was fixed: derived evidence stamped "now" made a stale analysis look fresh, so derived evidence now takes its sources' age.

## Live (2026-12-20), DevNet always-on IOS-XE, read-only
- Run 1: ALLOWED, 7 commands. Zones are not configured, so no extra command ran. The topology has 1 device, 6 interfaces, 2 subnets and 1 VRF, and 14 relationships, each with evidence. The conclusion was stored in `cache/conclusions.json` (0600).
- Run 2, from cache (0 commands): the earlier conclusion was reported as `valid` (same evidence and verdict).

No lab device runs a zone-based firewall (devices are never configured), so zone decisions are qualified on fixtures from the documented configuration syntax. Evidence is in `~/.local/share/netclaw/spec269-20261220/` (0600).
