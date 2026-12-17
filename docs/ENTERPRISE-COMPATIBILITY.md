# Enterprise compatibility

Which parts of an existing NetClaw installation have an enterprise (named-account, protected) execution path, and which do not. Added in 2.1.13 for [issue #472](https://github.com/automateyournetwork/netclaw/issues/472); the issue stays open.

## Tools

```bash
python3 scripts/enterprise-compat.py validate              # registry and budget policy
python3 scripts/enterprise-compat.py matrix                # table of every MCP server, skill and capability
python3 scripts/enterprise-compat.py matrix --format json  # same, machine-readable
python3 scripts/enterprise-compat.py preview               # read-only look at ~/.openclaw
```

States: `SUPPORTED`, `PARTIALLY_SUPPORTED`, `NOT_IMPLEMENTED`, `NOT_QUALIFIED`, `NOT_VERIFIED`, `NOT_APPLICABLE`. An MCP server or skill that is not in `config/enterprise-qualifications.json` is `NOT_QUALIFIED`. The registry records qualification; it does not grant access, and enforcement stays in the signed protected contract. `preview` writes nothing, re-signs nothing and does not read credentials, memory or audit data.

## Adding a qualified combination

Add a row to `config/enterprise-qualifications.json` with the state, the execution path, restrictions and evidence files that exist in the repository, then run `validate`. A row cannot make something work; the execution path must already exist and be reviewed.

## Budgets

`config/enterprise-budgets.json` defines the target per-operation budgets (model calls, tokens, tool calls, seconds, output bytes, devices) and hard ceilings. It is **not enforced**: the protected contract still allows two inference calls and one tool call. Wiring it in needs a new reviewed contract version and live qualification.

## Issue #472 status

| Area | Status |
|---|---|
| Coverage matrix, registry, read-only migration preview, budget schema (7.8, 9, 10; AC5, AC23 preview, AC26 partly) | 2.1.13 |
| Foundry Responses API, Model Router (7.2; AC3, AC28) | not implemented |
| Current OpenClaw enterprise path for hosted models on x86_64 (7.3; AC4) | not implemented; 2026.10.35 is calculator-only |
| Shared-agent execution for non-owner HUD users (7.1; AC1, AC2) | not implemented |
| Enforced multi-step budgets (7.5; AC8) | schema only |
| Sub-agents, Code Mode, background tasks (7.6; AC9, AC14) | not implemented / not verified |
| Memory and discovery namespaces (7.7; AC17-19) | not qualified |
| Concurrent-user isolation, revocation, audit linkage (AC10-13, 15, 16, 22) | not started |
| Staged adoption, rollback (AC24) | not started |
| Live Entra qualification (AC25) | not verified for an organisation tenant |
