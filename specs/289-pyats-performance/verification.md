# Spec 289 verification

2026-12-21 · [NetClaw #536](https://github.com/automateyournetwork/netclaw/issues/536) · [pyATS_MCP PR #23](https://github.com/automateyournetwork/pyATS_MCP/pull/23)

The reviewed upstream merge is `10387d5d3fb9163f1fc2e6d03e1edb717154cc3e`. Its tree matches the locally tested head `c8fe28318fdedfe57a2e140048cca2bcc1b42756`. The isolated installer and experimental Gateway recipe now select that merge. The wheel and a fresh managed Python 3.12 installation contained the expected three upstream Python modules, byte-for-byte. The prior pin and the upstream starting tree matched. No workflow settings were changed.

## Evidence by request

| Request | Checks | Observed outcome |
|---|---|---|
| US1 / FR-001 | Real Genie 25.2 and synthetic IOS XE show version, NX-OS interface brief and ASA show version, additional simulated readers, no parser, empty capture and transport failure | Each supported successful, failed and metered parse used one execution. Successful results matched direct parsing. Transport failures stayed errors. No assumption that every missing parser previously issued a duplicate. |
| US2 / FR-002 | Five warm-import runs on one macOS host with a new 300-device inventory load each time. Forced garbage collection, credentials, list, search, every device, replacement, invalid generation, unsupported shapes and state mutex | All 300 rows matched. Native times in seconds were 1.55227, 1.57725, 1.58049, 1.58484, 1.58845. Selective times were 0.21319, 0.20432, 0.20540, 0.20557, 0.21866. Median 1.58049 to 0.20557. |
| US3 / FR-003 | Blocked operations, mixed batches, queued admission, worker cap, task and foreground cancellation, real authenticated HTTP and stdio, RPC ID and session expiry | Fast read completed while a different device was blocked. Cancellation stopped the next dispatch, returned unknown cleanup for active work and fenced the device until its simulated transport exited. A timeout includes time waiting for a task slot. |
| US4 / FR-004 | Instrumented connect, execute, enable and parser callbacks. Separate OS processes sharing one private ledger. | Fourth device and eleventh command denied before a new connection. Oversize batches refused atomically. Two six-unit reservations against ten admitted one worker. Changed scope or limits refused. A late refusal preserved partial evidence. |
| US5 / FR-005 | Simulated connections with actual managed lifecycle, expiration, failed disconnect, explicit release, concurrent work, EOF and SIGTERM | A second read reused one connection. Release required a new connection. Controlled shutdown disconnected both idle transports. Abandoned work retained capacity. Unconfirmed cleanup stayed fenced. Cached private access refused. |
| US6 / FR-006 | MCP 2.3.0, equivalent JSON for all registered names, error and synthetic 50-interface fixtures, native wire schema and managed client | Serialized tool results including text and structured content measured 19,133 bytes legacy, 12,071 compact and 11,242 structured. Logical results matched. No tokenizer or hosted-model estimate. |

## Reproduction and integration

- Run `pytest --cov=. -q` in the upstream checkout with development dependencies. All 238 tests passed independently on Python 3.10, 3.11 and 3.12 at 79% statement coverage. Black, isort and flake8 passed. The owner selected local verification with upstream GitHub CI disabled.
- Use the [offline benchmark](https://github.com/automateyournetwork/pyATS_MCP/blob/10387d5d3fb9163f1fc2e6d03e1edb717154cc3e/benchmark/README.md). The benchmark denies network access. It measures resolution before connection and serialized MCP result sizes.
- In NetClaw, stage a fresh runtime with `scripts/setup-pyats-runtime.py --target <private-test-directory>`. Set `PYATS_TEST_RUNTIME` to the directory and `PYATS_TEST_UPSTREAM` to its `upstream/pyats_mcp_server.py`. In a pytest environment with the MCP SDK run `pytest -q tests/test_pyats_dynamic_runtime.py tests/test_pyats_session.py tests/test_pyats_testbeds.py`. All 34 tests and 20 subtests passed against the freshly installed merge. The bridge and session test selection also passed 21 tests. The protected Spec 261 suite passed all 19 tests. Counts overlap.
- NetClaw specification, inventory, MCP coherence, manifest list and matrix, compatibility, generated catalog, metadata, coverage, setup, testbed, source release and whitespace checks passed. The prepared pyATS task, reachability, Itential Gateway and setup installer suites passed.

## Boundaries and rollback

No real device, live deployment, customer data, private change, paid model, client publication or product release was used to demonstrate these six changes. The optional device-side session check, Gateway image deployment and customer workload timing are separate. Performance depends on inventory shape and workload. A transport can outlive its response deadline. A trusted launcher must dedicate any cached process to one request and provide the same private ledger to all delegated workers. There is no cross-host SQLite coordination or permission expansion. Keep private reads uncached. Restore the previous reviewed bridge, runtime and source approval together and retain any uncertain outcome. See the [operator guide](../../docs/PYATS-HTTP-MIGRATION.md#collection-controls).
