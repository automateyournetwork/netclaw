# Plan

1. `routing.walk`: identity, ingress, NAT hook, aliases; loop key includes the destination.
2. `reachability/nat.py`: rule parser and the `IosNat` hook.
3. `engine.py`: NAT evidence and the translation table; forward and return walks with identity; access lists on per-hop identity; `_record_nat`; `_check_reverse`; explanation; unsupported NAT listed as not evaluated.
4. Tests: `tests/reachability/test_reachability_nat_257.py`; the spec 256 NAT-interface test now uses an unsupported route-map rule.
5. Live: replay of the real workshop CSR capture (NAT roles, no rules or translations).
6. Docs and release 2.1.34.

## Tasks
- [x] Walk identity and hook
- [x] NAT rules and hook
- [x] Engine integration
- [x] Tests
- [x] Live replay
- [x] Docs and release
