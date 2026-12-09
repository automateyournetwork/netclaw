# Spec 210 Ralph log

## Fork R (T033, T035–T037, T043–T045)

- Iteration 1, T033: the Hermes control-only Border is accepted by the role check and the HUD. A Hermes member outside the diagnostic profile is still refused. Under `NETCLAW_ISOLATION_RUNTIME=hermes`, the HUD remote-workspace test is pinned to openclaw, because a workspace runtime is per-member, not per-Border. Result: PASS.
- Iteration 2, T035: looked for Hermes member named-execution parity. It needs a qualified Hermes agent image and pinned adapters, which are not in the tree. Declared as a 2.0 limit. Result: LIMIT.
- Iteration 3, T035: re-checked `protected_docker.py` profiles (openclaw-only pins) and `ha/member.py` (diagnostic-only Hermes). No bounded change shows parity. The limit stands. Result: LIMIT.
- Iteration 4, T036/T037: wrote the raw-harness doc and ran `claude -p` with one skill and one stdio MCP tool. The first run of the doc test failed on the indented code fence; fixed the regex. Result: PASS.
- Iteration 5, T043: scope dedup with refcounts and legacy migration. HA parity through the review-store joins. 10/10 passed. Result: PASS.
- Iteration 6, T044: listen/advertise split, reusing the existing private HA `listen` override, with loopback for the node's own etcd and rqlite. Result: PASS.
- Iteration 7, T045: workspace workers, runtime bindings and team knowledge provisioned by the bundle. Validation was moved before the site directory is created, so a refused option leaves no partial bundle. Result: PASS.
