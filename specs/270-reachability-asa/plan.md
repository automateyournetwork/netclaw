# Plan

1. `asa.py`: parsers (routes, failover, contexts, configuration, objects), access-list rewriting onto the existing evaluator, `decide`/`decide_out`, NAT rules and the `AsaNat` hook, `CombinedNat`, crypto/VTI model, packet-tracer parser and command validation.
2. Engine: `_build_asa`, `_asa_check` in `_path_policy`, stateful replies, ASA wording, `_asa_tracer`, failover in `ha`, topology (security contexts, security levels).
3. Collection: `collect_asa`, `ssh_runner(allow=)`, `snapshot(asa_devices=)`; CLI testbed `os: asa`, `--asa-trace`.
4. Tests, live regression, docs, release 2.1.47.

## Tasks
- [x] ASA parsing and decisions
- [x] NAT and VPN
- [x] Failover, contexts, packet-tracer
- [x] Collection and CLI
- [x] Tests, live regression, docs and release
