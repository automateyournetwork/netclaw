# Implementation plan for #533

**Branch** `288-configuration-baselines` · 2026-12-21 · [Specification](spec.md)

## Summary

Build a common deterministic baseline library, an optional read-only MCP component and a named Border workflow. Use explicit limited adapters for evidence and automation. Keep activation and exception decisions in the authenticated HUD. Qualify a small useful set of platform facts and representative VPN and management workflows. Track every unsupported external requirement in the acceptance record.

## Technical Context

**Language/Version**: Python 3.10+ standard library, isolated Python 3.12 MCP and federation runtimes, HUD JavaScript and React
**Primary Dependencies**: Existing FastMCP 4.1.2 and MCP 2.3.0, R17 named grants and audit, React, Vite and Node
**Storage**: Private owner-selected JSON snapshots, immutable records in standalone named Border transactions, private local Git mirror and scoped handoff ledger
**Testing**: pytest, existing MCP stdio tests, named account tests, Node and browser interaction
**Target Platform**: Supported standalone macOS and Linux profiles
**Project Type**: Network operations, protected backend and web operator interface
**Performance Goals**: No model calls for deterministic decisions, charged tools only, bounded snapshot and selective projections
**Constraints**: Private credentials remain in existing integrations. Unsupported protected paths refuse requests. No unauthorized change or notification.
**Scale/Scope**: Bounded authorized resource groups and version history with per-call limits. Explicit capacity refusal before any incomplete rule evaluation.

## Constitution check

I–IV and VIII retain read-first, existing independent change controls, rollback, audit, postchecks and uncertain outcomes. V–VII preserve MCP and provider neutrality with one focused skill. IX–XIII and XV require an opt-in component, credential-free examples, updated catalogs, registration, settings, HUD, docs and tests. XIV and XVII keep outward communication separate. XVI places the numbered artifacts before tests and implementation. The post-design review leaves all existing v3 schemas and command grants unchanged. A separately installed read-only server cannot authorize protected writes.

## Project structure

- [Research](research.md), [data model](data-model.md), [contract](contracts/baseline.md), [walkthrough](quickstart.md) and [tasks](tasks.md).
- `mcp-servers/baseline-mcp/baselines/` contains bounded schemas, policy resolution, evidence, discovery, assessments, services, history, versioning and handoff. `server.py` exposes constrained tools.
- `mcp-servers/protocol-mcp/bgp/federation/named_baseline.py` integrates with `named_access.py`. Keep a single shared policy implementation. Reject unsupported HA and remote paths before private reads. Use existing operator access and no new web listener.
- `ui/netclaw-visual/src/dashboard/` provides an accessible child of Resource access with loading, denied, expired and review states. The server rechecks every operation.
- `workspace/skills/configuration-baseline/`, `config/`, `scripts/` and operator references describe registration, limitations and deployment. Recompute generated catalog and count checks.
- `tests/baselines/`, `tests/n2n/` and HUD tests distinguish offline, real local service, authenticated integration and external qualification. Track each AC individually. No new external service is invoked by tests.

## Delivery and rollback

Deliver the deterministic core first, then the authenticated boundary and application, then integration checks. Retain the separate chronology of the #534 fix. Disable the optional component and named feature to roll back. Preserve audit, all immutable versions and uncertain external receipts. A rollback never retries a job.

## Integration follow-up

1. Extend the Spec 290 broker through a fixed, trusted resource contract. Keep baseline observations separate from routes. Reuse the signed single-use operation, transport registration, expiry, journal and reservations. Verify a named user before prefetch and again in the final authority transaction. No identity transaction may encompass an external call.
2. Verify the small projection of reviewed fields, merge fresh inventory attributes without overriding collisions and preserve gaps. Test against real SDK stdio, existing memory and an authenticated member with synthetic observations. Add one optional profile selector to the existing HUD.
3. Expose draft-only model suggestions, ordinary supported configuration intent and review of the actual protected analyzer recommendation. Use common policy evaluation. Bind all outputs to the current tenant and approved version.
4. Connect the existing assessment window and history to durable private notifications. Exercise due windows explicitly from test code. Supply a bounded operator entry point for existing scheduling systems.
5. Use the existing schema and handoff checks at a real, fixed transport boundary. Exercise schema discovery, submission, polling, failure and unknown outcomes using temporary loopback services. Distinguish driver interoperability, native platform coverage and independent deployment.
6. Recheck all 124 requirements and scenarios, private data handling, regression gates, release metadata and migration. No customer sends, scheduler activation or package publication.

## Regression follow-up

Collect both consuming suites in isolated environments without PYTHONPATH. Use the same minimal child environment as the registered provider when checking interpreter availability. If the host is writable by another account, request a separate managed Python. Never change the provider check or the shared installation to make a test pass.
