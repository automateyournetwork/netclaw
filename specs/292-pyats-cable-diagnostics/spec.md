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

### US4 · Ask whether a cable is bad (P1)

An engineer asks "is this cable bad?" without knowing the tools. The `pyats-cable-diagnostics` skill leads NetClaw through finding the port, reading evidence, asking before a test, explaining the result and confirming recovery.

1. **Given** a fibre, virtual or management port, **when** the engineer asks for a cable check, **then** NetClaw explains that TDR does not apply and does not run it.
2. **Given** a port in use, **when** a new test would help, **then** NetClaw names the port, what is connected and the likely interruption, and waits for approval.
3. **Given** a finished test, **when** NetClaw reports it, **then** the answer gives the verdict, bad pairs, distance with tolerance and a next step.
4. **Given** a test on a port in use, **when** it finishes, **then** NetClaw compares link and spanning-tree state with the state before the test and records the outcome in GAIT.

## Requirements

- **FR-001** Pin the pyATS MCP revision that provides the three tools with pyATS and Genie 26.9 in every managed runtime location.
- **FR-002** Keep link-disrupting tests behind explicit approval for the exact port, in the tool and in the skills.
- **FR-003** Allow parser search and bundles in the bounded read profile. Refuse the cable tool there.
- **FR-004** Leave the separately locked protected adapter on its qualified 25.2 environment. It must keep refusing other versions.
- **FR-005** Update skills, tool counts, upgrade guidance and release metadata together.
- **FR-006** Provide a `pyats-cable-diagnostics` skill for the US4 workflow. Parser search and general bundles stay in `pyats-network`.
- **FR-007** Pin the commit merged to the upstream `main` branch, never a pull request head.
- **FR-008** The shipped `testbed/testbed.yaml` loads on the managed pyATS release.

## Success criteria

- **SC-001** A live TDR result from a physical Catalyst switch is returned as structured data through the MCP server.
- **SC-002** Offline tests show that no test command is sent without approval and that an old result is never returned as new.
- **SC-003** Existing managed pyATS suites pass on the new pin.
- **SC-004** The new skill is in the catalog, counts and skill indexes, and the skill limit checks pass.

## Out of scope

Changes to Genie itself, automatic cable tests, fibre diagnostics and requalification of the protected adapter.
