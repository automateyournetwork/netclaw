# Spec 287 verification

2026-12-21 · [NetClaw #534](https://github.com/automateyournetwork/netclaw/issues/534) · [Operator guide](../../docs/REACHABILITY.md#targeted-route-evidence)

## Scope and observations

An authorized workshop read used static IOS XE inventory, checked SSH host identity and disabled automatic session setup. The two commands asked different questions and each ran once. One lookup returned no matching network. A default-route lookup returned a short static routing descriptor. Genie 25.2 retained the metric and traffic share but omitted the next hop and outgoing interface. No configuration or full table was collected.

The captured results were replayed offline at their observation times. The missing route yielded an incomplete observation with no paths. For the default route both recovered values exactly matched an independent extraction from the original descriptor, the metric retained parser attribution, and communication analysis returned `INDETERMINATE` with no packet path. The original evidence remains private. This is a real-device reproduction followed by replay. It does not qualify the new managed transport on that device.

A separate integration test exercised the registered managed MCP tool over stdio, the pinned upstream bridge, real Genie 25.2 and a simulated IOS XE device. Its one permitted command provided two short descriptors. Both paths kept the correct next hop, interface, metric and traffic share. The observation reached the analyzer without further I/O. No claim is made for Genie 26.11, other parser families, a protected live command, actual traffic delivery or the independent enterprise acceptance of [#481](https://github.com/automateyournetwork/netclaw/issues/481).

## Acceptance record

The following identifiers refer to [reconciliation tests](../../tests/reachability/test_route_evidence_287.py) (R), [analysis tests](../../tests/reachability/test_lookup_analysis_287.py) (A) and [managed MCP tests](../../tests/test_pyats_dynamic_runtime.py) (M). The table records evidence within the supported contract. All rows have source review and an automated check or operator documentation.

| Criterion | Result and evidence |
|---|---|
| AC01 | M `test_only_one_authorized_read` associates the response with the exact parse call and one collector-generated operation. |
| AC02 | R `test_metric_only_entry_is_not_a_full_table_next_hop` rejects a metric without a forwarding field. R `test_preserves_parser_values_and_recovers_only_missing` covers individual missing attributes. |
| AC03 | Reproduced both omissions on the workshop read, R `test_short_descriptor_missing_both_fields`. |
| AC04 | Private replay matched the actual descriptor. R verifies correct values and no mutation of the parse. |
| AC05 | R `test_collapsed_paths_are_rebuilt_from_their_own_lines` and `test_reordered_keys_are_linked_by_explicit_position`. Mixed ambiguous paths are withheld. |
| AC06 | R checks covering prefix, exact queried host, extra routes, VRF and device substitution. A checks exact scope again at replay. |
| AC07 | R `test_other_invocation_or_context_cannot_contribute` and A `test_cross_scope_replays_are_invisible`. No caller-supplied tenant or raw capture at the tool boundary. |
| AC08 | R conflicts include alternate field names, source protocol, metrics and prefix. A rejects incompatible copies in either order. |
| AC09 | R asserts per-field source, validation method, invocation and line. A links the operational citation and observed time. |
| AC10 | R covers unsupported, missing, malformed, truncated, stale, future, ambiguous and conflicting data. M checks parser failure and truncation. |
| AC11 | A verifies lookup-only scope, no routing-table insertion and no derived working reference. |
| AC12 | A and the private replay both leave communication indeterminate, with no packet path or automated remediation. |
| AC13 | M asserts one execution and exactly one parse of the captured bytes. A consumes zero additional commands, device or model calls. |
| AC14 | M validates before connect, rejects invalid arguments, unpinned endpoints and retries, retains the lock on cancellation. Protected v3 regression tests cover the unchanged authorization and budget boundary. |
| AC15 | R `test_no_raw_instructions_or_sensitive_extras_cross_the_boundary` and M verify no raw fallback, parser exception disclosure or second dispatch. |
| AC16 | [Extension procedure](../../docs/REACHABILITY.md#extend-validation) and [contract](contracts/route-evidence.md). R exercises an unregistered task. |
| AC17 | A `test_operator_snapshot_to_standalone_mcp` exercises a private snapshot through the standalone tool. A tests copy conflicts, scope, provenance and bounded output. |
| AC18 | 96 dedicated R and A cases plus managed tool tests. |
| AC19 | M `test_registered_route_tool_real_genie_one_synthetic_read` exercises the actual parser and registered transport on a simulated endpoint. The independent workshop read and replay above cover a single real path. |
| AC20 | The operator guide distinguishes deterministic checks, unsupported formats and advisory explanation. Unsupported tasks cannot supply evidence. |

## Repeatable checks

- `python3 scripts/run-contract-tests.py --suite reachability --prepare` and a repeat without preparation passed. The combined pytest run over `tests/reachability` and `tests/test_pyats_dynamic_runtime.py` passed 529 tests with 7 opt-in tests skipped.
- With `PYATS_TEST_RUNTIME` pointing at the isolated pyATS environment and `PYATS_TEST_UPSTREAM` at the pinned bridge from [research](research.md), `python -m pytest -q tests/test_pyats_dynamic_runtime.py tests/test_pyats_session.py tests/test_pyats_testbeds.py` passed 30 tests and 20 subtests, including all seven opt-in cases. Pytest emitted one collection warning for the existing `TestbedError` exception class.
- `python -m pytest -q tests/n2n/test_protected_reachability_261.py` passed 19 tests in the n2n environment. No live protected grant was issued.
- Spec and inventory checks, six MCP reconciliation surfaces, contract list and matrix, enterprise compatibility, both generated catalog checks, catalog metadata and coverage, setup and testbed tests, release metadata and helper tests, and `git diff --check` passed. No new component, secret, listener, installation step or HUD endpoint was introduced.

The existing inline operation stays available. Protected installations must review the changed engine digest. Rollback selects the preceding source with its matching approved digest and does not replay spent commands.
