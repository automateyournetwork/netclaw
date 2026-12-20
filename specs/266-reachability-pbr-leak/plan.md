# Plan

1. `pbr.py`: route-map and interface-policy parser; `IosPbr` hook (match, set, unsupported, family).
2. `routing.walk(pbr=)`: policy before the table, `set vrf` lookup, next hops in other VRFs (`resolve(ribs=)`), `Step.pbr` and `Step.leak`.
3. `iosxe`: `via N (VRF)` next hops; the replicated-route flag on connected lines; static `global` (plus `tag`/`name` values no longer mistaken for an interface or distance).
4. Engine: `_leaked_statics`, `_record_routing_policy`, `routing_policy` in the result and the explanation.
5. Tests, live run, docs, release 2.1.43.

## Tasks
- [x] PBR parser and evaluator
- [x] Walker integration and cross-VRF resolution
- [x] Route parser and static `global`
- [x] Engine output
- [x] Tests, live, docs and release
