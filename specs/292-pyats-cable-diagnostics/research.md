# Research

## Decisions

- **Reuse the existing Genie parser.** `ShowCableDiagnosticsTdrInt` already covers `show cable-diagnostics tdr interface {interface}`. A new parser would duplicate it.
- **Upgrade Genie.** Release 25.2 cannot parse Catalyst 9300 output correctly: it crashes when the speed column is `auto` and returns misaligned values when it is `1000M`. Release 26.9 parses both. It is the newest release with Linux wheels for Python 3.10, 3.11 and 3.12. Releases 26.10 and 26.11 have no Python 3.10 Linux wheels.
- **Poll instead of waiting a fixed time.** On a Catalyst 9300-48T the switch reported `Not Completed` for about 13 seconds. The CLI only says "a few seconds".
- **Do not call Genie's `execute_test_cable_diagnostics_tdr_interface`.** It starts the test but does not wait, check the link or read a result.
- **Offer search rather than a tool per parser.** Genie 26.11 lists 7,281 command/OS entries, 4,491 of them for IOS XE. `pyats_run_show_command` already runs them. The gap was finding them.
- **Use fixed bundles.** Each command has an IOS XE parser and ran on the live switch. Callers cannot add commands.

## Other findings from the scan

These are candidates only. Nothing here is implemented.

| Finding | Suggested follow-up |
|---|---|
| `show udld neighbor` with no neighbours raises `SchemaMissingKeyError`, because the parser requires an `interfaces` key | Small Genie fix with a test |
| `show diagnostic result switch 1` has no parser; only the per-test `detail` form does | New Genie parser. It holds per-port PHY loopback results |
| 441 `show platform software fed` commands are listed for IOS XE | A hardware forwarding bundle, after live testing |
| 81 `show flow monitor` commands are listed for IOS XE | A top-talkers bundle where NetFlow is configured |
| The Genie SDK has hundreds of `get_` and `verify_` functions for IOS XE | Review individually. The names do not guarantee that they are read-only |
