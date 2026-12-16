# Implementation plan for protected OpenClaw compatibility

Branch `233-protected-openclaw-runtime` · [Spec](spec.md) · [Research](research.md)

## Summary

Extend the existing protected calculator's exact qualification table to the upstream 2026.10.35 images that complete the real read. Keep installation identity separate from image identity. Require the reviewed runtime revision at validation and each effect. Exercise an enrolled member through the authenticated owner HUD and separately verify the named-account boundary.

## Technical context

**Language/Version**: Python 3.12 federation, Python 3.10+ utilities and the supported Node HUD runtime
**Primary Dependencies**: Existing MCP SDK, Docker, OpenClaw, Ollama, DefenseClaw and the current HUD
**Storage**: Existing private installation packets, signed receipts, operation SQLite and GAIT records
**Testing**: pytest in the n2n environment, installer and catalog checks, real short-lived Docker workers and authenticated local HUD sessions
**Target Platform**: Linux ARM64 and AMD64 containers on a local Docker host
**Project Type**: Backward-compatible runtime qualification and operator tooling

## Constitution check

Read-only synthetic calculator work only. No production change, service modification, device access, new grant class or new MCP server. Preserve immutable signed approvals, claim fencing, fresh authorization, machine-only Risk members and independent result/ACK checks. No global installer activation, secrets in code or raw private evidence in Git. Update relevant installer guidance, operator docs and release metadata. Maintain the existing HUD protocol and default interactive version. The design reuses the existing control and model paths without a new trust channel.

## Project structure

- `mcp-servers/protocol-mcp/bgp/federation/` holds exact profile constraints, signed runtime validation, inspected launch and protocol checks. `config/installer-runtime.json` exposes the distinction between interactive and protected versions.
- `scripts/` and `labs/ollama/` provide preflight and reproducible qualification using the established role, enrollment and isolation helpers.
- `tests/n2n/` covers profile acceptance, refusal, source and image drift, migration and real qualification verification. Prior fixture and deployment scripts remain versioned historical examples.
- [Data model](data-model.md), [operator contract](contracts/runtime.md), [quickstart](quickstart.md), [tasks](tasks.md) and [verification](verification.md) track decisions and evidence.

## Phases and gates

1. Reproduce pre-change refusal, verify published artifacts and freeze qualification inputs. No version-only acceptance.
2. Add negative and positive tests, then implement exact calculator membership, image binding and isolated CLI selection. Prove clean installation metadata and customized home invariants.
3. Run a fresh authenticated local campaign. Verify deny cases before dispatch, authorized effects, guard evidence, independent native output, audit and signed original result/ACK. Preserve unresolved attempts. Exercise named authorization separately. Remove only owned temporary resources.
4. Expose only empirically supported combinations, record limits, rerun contracts and review the final diff.

## Complexity review

The only new qualification data belongs to the current runtime. A second installer, privileged named model route, provider, or general shell interface would change operational authority and is excluded.
