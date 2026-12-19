# Plan

1. `reachability/vpn.py`: parser, sessions, inventory, selector match.
2. `engine.py`: VPN evidence, `_vpn_inventory`, remote-source entry, `_vpn_on_path`, `_vpn_block`, `_vpn_tail`. `model.py`: `vpn_relations`. `iosxe.py`/`collect.py`: section and command.
3. Tests: `tests/reachability/test_reachability_vpn_259.py`; collection counts in the core tests.
4. Live: read-only collection from the workshop CSR and the DevNet sandbox.
5. Docs and release 2.1.36.

## Tasks
- [x] Parser and inventory
- [x] Engine correlation
- [x] Tests
- [x] Live
- [x] Docs and release
