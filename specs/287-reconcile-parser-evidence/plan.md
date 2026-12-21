# Implementation plan for #534

**Branch** `287-reconcile-parser-evidence` · 2026-12-21 · [Specification](spec.md)

## Summary

Add deterministic route observation validation to the two existing MCP integrations. A managed pyATS read returns a bounded observation. The communication engine can cite it and describe what remains unknown. This fixes the concrete Genie omission while retaining an extension point for other task validators.

## Technical Context

**Language/Version**: Python 3.10+ standard library, isolated Python 3.12 for managed pyATS
**Primary Dependencies**: Existing pyATS and Genie 25.2, MCP SDK 2.3.0 and reachability FastMCP
**Storage**: Transient raw responses, existing operator-owned snapshots and local audit
**Testing**: pytest, unittest, pinned Genie replay and protected reachability tests
**Target Platform**: Existing Linux and macOS installations
**Project Type**: Existing MCP adapters and analysis library
**Performance Goals**: One authorized command and no model calls for reconciliation
**Constraints**: No expansion of grants, retries, credentials, listeners or protected admission
**Scale/Scope**: One 64 KiB entry with up to 32 paths, bounded snapshot observations

## Constitution check

Pre-design and post-design checks agree. Principles I–IV and VIII require only a scoped read and audit. V–VII, IX–XIII and XV retain managed tool identity, credential boundaries, inventory, authorization, existing installation and HUD. No new component, environment key or server count. Document the additive inputs in both relevant skills, user and operator references and server guide. XIV and XVII keep external communication separate. XVI orders the [tasks](tasks.md) after the specification. Rollback selects the preceding managed source and approved engine digest without replaying a command.

## Project structure

1. [Research](research.md), [model](data-model.md), [contract](contracts/route-evidence.md) and [walkthrough](quickstart.md) document the observations and boundaries.
2. Implement task-specific validation and replay inside `mcp-servers/reachability-mcp/reachability/`, keeping raw evidence in memory. Test against `tests/reachability/`.
3. Integrate the read once inside `scripts/pyats-managed.py` and a small companion under `scripts/lib/`. Retain the pinned upstream schema in default mode. Test through `tests/test_pyats_dynamic_runtime.py` and the registered MCP tool.
4. Attach matching observations to `engine.py` and `model.py` separately from packet walking. Extend standalone `server.py` for VRF and device selection and record constraints in `docs/REACHABILITY.md`.
5. Verify fresh source, generated metadata, the credential-free regression set and any available separately authorized read. Record actual coverage and open limits.
