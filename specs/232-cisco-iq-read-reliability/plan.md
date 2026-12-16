# Implementation plan for Cisco IQ read reliability

Branch `232-cisco-iq-read-reliability` · 2026-12-16 · [Specification](spec.md)

## Summary

Harden the existing MCP helper and skill in place. First correct examples, predicate checks and protocol handling. Reuse the checked account session for a bounded run. Qualify with the existing reference planner, loopback server, assessment harness and a separately installed real OpenClaw runtime. The [research](research.md) separates public schema, reporter observations and local evidence.

## Technical context

**Language/Version**: Python 3.10+ and the installed OpenClaw Node runtime for opt-in tests
**Primary Dependencies**: Python standard library, existing tools and optional PyYAML for offline fixture regeneration
**Storage**: Installation-private environment and configuration, in-memory request state, private qualification output
**Testing**: Existing unittest harness, mock HTTP/SSE, native runtime smoke and generated catalog checks
**Target Platform**: Supported local macOS and Linux operator environments
**Project Type**: Existing remote MCP client, skill, references and contract tests
**Performance Goals**: Bounded processing of 300 or more synthetic devices with no full inventory in model input
**Constraints**: One qualified account, read only, no unrestricted gateway guarantee, one cumulative allowance
**Scale/Scope**: Single delegated request including all backend invocations, pages and approved retries

## Constitution check

Pre-design and post-design checks pass. There is no device operation, paid model call, production write, new server or skill. Preserve MCP lifecycle, least privilege, secret handling, explicit operator approval, audit evidence and backward compatibility for unambiguous legacy registrations. Update existing catalog and operator references together. Keep generated metadata reproducible. Treat unresolved external qualification as unknown.

## Project structure

- `scripts/cisco_iq.py` and `scripts/cisco-iq-enable.sh` own configuration, protocol, qualification, bounded reads and offline decisions.
- `tests/cisco-iq/` holds protocol fixtures, native acceptance and the existing reference planner. The main offline suite requires no dependencies or external network access.
- `workspace/skills/cisco-iq/` and `docs/CISCO-IQ.md` explain workflow, limits and upgrades.
- [Data model](data-model.md), [contract](contracts/read.md), [operator checks](quickstart.md) and [tasks](tasks.md) define evidence and delivery order.
