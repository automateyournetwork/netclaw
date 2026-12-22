# Implementation plan for pyATS collection

**Branch** `289-pyats-performance` · [Requirements](spec.md) · [Design record](research.md)

## Summary

Make the fixes at the command boundary in `automateyournetwork/pyATS_MCP` and qualify NetClaw against the resulting immutable revision. Test changes in two independent worktrees. Preserve the reviewed three-module upstream source set and isolate all state. Keep conservative limits when the wire cannot establish who owns an operation.

## Technical Context

**Language/Version**: Python 3.10+ and isolated Python 3.12 for realistic offline tests
**Primary Dependencies**: Existing MCP 2.3.0, pyATS and Genie 25.2, SQLite and PyYAML
**Storage**: In-memory generations and leases, optional owner-only SQLite budget ledger
**Testing**: pytest, repository contract suites, real parser and SDK with simulated transports
**Target Platform**: Existing managed macOS and Linux environments
**Project Type**: Existing upstream library, MCP service and NetClaw bridge
**Performance Goals**: One read on parser failure and subsecond supported 300-row resolution
**Constraints**: No testbed edits, new devices, secret disclosure, automatic retries of unknown operations or live configuration
**Scale/Scope**: Bounded concurrency inside a deployment-owned scope and one inventory

## Implementation sequence

1. Establish test baselines and real fixture metrics. Implement and test capture reuse in `pyats_mcp_server.py` and native inventory validation in `pyats_testbed_builder.py`.
2. Implement budgets, concurrency, leases and MCP result handling with the existing task runtime in `pyats_tasks.py` and the server. Preserve the protected three-file dependency closure. Run the complete upstream lint, packaging and test suite.
3. Support bounded overlapping reads at `scripts/pyats-stdio.py` and `scripts/pyats-managed.py` without sharing credentials, authority or mutable testbed state. Verify the new deployment contract with actual MCP requests.
4. After the owner-approved local upstream checks, pin the merged revision in the NetClaw installer and Gateway. Re-run isolated compatibility, inventory, release and protected tests before NetClaw integration. Keep qualification evidence in this directory.

## Constitution check

Pre-design and post-design gates agree. Read-only synthetic tests and scoped local state preserve I–IV and VIII. Existing clients, tooling, authentication, skills and recovery stay under V–VII, IX–XIII and XV. No new service or automatic installation. No arbitrary remote endpoints or dynamic-to-static fallback. Source review, audit, independent acceptance and publication remain distinct under XIV, XVI and XVII. Restore prior approved source and matching managed pin for rollback. Preserve operations and ledger entries that may already have run.
