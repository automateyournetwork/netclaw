# Implementation plan for authorized reachability evidence

**Feature** `290-authorized-evidence` · [Specification](spec.md) · [Research](research.md)

## Technical Context

**Language/Version**: Python 3.10+ for the engine, existing isolated Python 3.12 MCP/federation and supported Node/React HUD
**Primary Dependencies**: Existing standard library, MCP SDK, FastMCP, signed federation, R17 grants and browser stack
**Storage**: Private operator profiles, scoped evidence, operation receipts and existing audit mechanisms
**Testing**: Offline pytest, real SDK over loopback/stdio with simulated data, named Border/member tests, authenticated local HUD and browser, catalog and installer checks
**Target Platform**: Supported standalone installations and opt-in protected named operators
**Project Type**: Existing reachability engine, managed integration and protected HUD
**Performance Goals**: Select relevant resources among 300 or more entries without polling the inventory and with no repeated equivalent read
**Constraints**: No new secret store, model-selected targets, bypass of signed authority, raw evidence leakage or active traffic
**Scale/Scope**: Per-request bounded analysis, no parallel unreviewed deployment infrastructure

## Approach

1. Cover both reference patterns before implementation. Extend targeted parsers and isolate raw same-invocation data. Keep topology, packet identity, freshness and limitations explicit.
2. Implement the capability contract in top-level `reachability/*.py` modules so the protected digest includes every dependency. Enforce trusted scopes, deduplicated reservations and sanitized results. Integrate the broker into the CLI and MCP with explicit profile selection. Exercise actual MCP connections against offline fixtures.
3. Evaluate adjacent devices, ordered forward and return decisions, translation, VPN, identity and load-balancing evidence. Add an independent reference path and advisory explanations under the same ledger.
4. Add R17 named action and signed member evidence dispatch. Verify policy changes before disclosure. Surface the supported controls and evidence through the existing authenticated HUD. Retain the original v3 request and read vocabulary.
5. Qualify with an original-criteria crosswalk, scenario suite, browser, regression, setup and release metadata. Recheck live issues. Treat missing independent live evidence as pending.

## Constitution check

Pre- and post-design checks cover I–IV and VIII through read-only scope and audit, V–VII and IX–XIII through stable integration identities, setup, documentation and private data boundaries, and XIV–XVII through versioned artifacts, review and an unpublished operator draft. No open-lab exception or added authority. Preserve prior results on rollback. Keep release and human qualification separate.
