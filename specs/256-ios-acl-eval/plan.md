# Plan

1. `reachability/acl.py`: parser, object-groups, `show ip access-lists`, three-valued evaluator.
2. `engine.py`: ACL sources in `build`, `_path_policy` and `_apply_policy` for forward and return paths, a verdict for conditional-only paths, and NAT left as the only unevaluated interface feature.
3. `model.py`: `Path.policy`. `iosxe.py`: `^object-group` in the section. `collect.py`: `show ip access-lists`.
4. Tests: `tests/reachability/test_reachability_acl_256.py`; core tests updated (an undefined list now permits; the command count).
5. Live: read-only collection from the DevNet IOS XE sandbox.
6. Docs: `docs/REACHABILITY.md` matrix; release 2.1.33.

## Tasks
- [x] Parser and evaluator
- [x] Engine positions and results
- [x] Tests
- [x] Live read-only collection
- [x] Docs and release
