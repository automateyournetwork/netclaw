# Spec 236: Enterprise compatibility foundation (issue #472, part 1)

**Release:** 2.1.13 · **Reporter:** BMWfan · **Issue:** https://github.com/automateyournetwork/netclaw/issues/472 (stays open)

## Scope decision
#472 is an epic (28 acceptance criteria) whose completion criterion needs live Foundry, a current OpenClaw on x86_64, and a real Entra tenant. This spec delivers only what can be built and tested offline, and records the rest as roadmap. It changes **no** security-critical enforcement: the signed protected contract, hosted-profile validator and tool broker are untouched.

## Requirements
- FR-1 (issue 9, AC5): A reviewed registry `config/enterprise-qualifications.json` records each runtime, provider, capability, authentication and MCP row with a state from SUPPORTED, PARTIALLY_SUPPORTED, NOT_IMPLEMENTED, NOT_QUALIFIED, NOT_VERIFIED, NOT_APPLICABLE. SUPPORTED/PARTIALLY_SUPPORTED need evidence that exists in the repository. Unknown states, duplicates and missing evidence are refused.
- FR-2: `enterprise-compat.py matrix` lists every MCP server in `config/openclaw.json` and every workspace skill. Anything not in the registry is NOT_QUALIFIED; known rows that are not configured are still listed. Nothing is omitted or upgraded by default.
- FR-3 (issue 10, AC23): `enterprise-compat.py preview` reads an installation's `openclaw.json` and skills directory and reports what has no enterprise path. It writes no file, moves no credentials and reads no memory or audit data.
- FR-4 (issue 7.5, AC8): `config/enterprise-budgets.json` defines configurable budgets (model calls, tokens, tool calls, seconds, output bytes, devices) with hard ceilings, and `check_budget` validates a request against them. `enforced` must stay `false` until the protected contract consumes the policy.
- FR-5 (issue 7.8, AC26): A new qualified combination is a registry row plus evidence, not an edit to security-critical code. The registry is documentation of qualification; it grants nothing.

## Not delivered (roadmap, see docs/ENTERPRISE-COMPATIBILITY.md)
Foundry Responses API and Model Router, current-runtime x86_64 enterprise path for hosted models, shared-agent execution for non-owner HUD users, multi-step execution with enforced budgets, sub-agents and Code Mode, per-user memory and discovery, concurrent-user isolation tests, migration staging/rollback, signing of the registry, live Entra qualification (AC1-4, 6-22, 24, 25, 28).
