# Cable tests, parser search and diagnostic bundles in managed pyATS

**Feature branch** `292-pyats-cable-diagnostics` · **Created** 2026-12-23 · [pyATS_MCP PR #24](https://github.com/automateyournetwork/pyATS_MCP/pull/24)

## User scenarios and testing

### US1 · Test a copper cable (P1)

An engineer asks why a switch port is down. NetClaw reads or runs a TDR test on that port and reports each wire pair's status and length. Test with stored, pending, finished, stale, unsupported and failed results.

1. **Given** a stored result, **when** the engineer asks for it, **then** nothing is sent except show commands.
2. **Given** a port that is not `notconnect`, **when** a test is requested without approval, **then** it is refused and no test command is sent.
3. **Given** a running test, **when** the switch reports `Not Completed`, **then** the tool keeps reading until the result is ready or time runs out. It never sends the test twice.

### US2 · Find a parsed command (P2)

An engineer needs structured output but does not know the command. NetClaw searches the installed Genie library without contacting a device.

### US3 · Collect related evidence once (P2)

An engineer collects the usual reads for one kind of problem over one connection. Empty, unparsed, failed and unsent commands stay distinct, so a failure is never presented as a healthy result.

## Requirements

- **FR-001** Pin the pyATS MCP revision that provides the three tools with pyATS and Genie 26.9 in every managed runtime location.
- **FR-002** Keep link-disrupting tests behind explicit approval for the exact port, in the tool and in the skills.
- **FR-003** Allow parser search and bundles in the bounded read profile. Refuse the cable tool there.
- **FR-004** Leave the separately locked protected adapter on its qualified 25.2 environment. It must keep refusing other versions.
- **FR-005** Update skills, tool counts, upgrade guidance and release metadata together.

## Success criteria

- **SC-001** A live TDR result from a physical Catalyst switch is returned as structured data through the MCP server.
- **SC-002** Offline tests show that no test command is sent without approval and that an old result is never returned as new.
- **SC-003** Existing managed pyATS suites pass on the new pin.

## Out of scope

Changes to Genie itself, automatic cable tests, fibre diagnostics and requalification of the protected adapter.
