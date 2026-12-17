# Implementation Plan: Holddown in front of junos-mcp

**Branch**: `234-holddown-integration` | **Spec**: [spec.md](spec.md)

## Summary

A stdlib script changes the registered `junos-mcp` entry so that it starts an externally installed Holddown, locally or on
a bastion over SSH, checks it, and puts the original back. A skill tells the agent how to work with refusals. No NetClaw
server, installer logic or existing skill changes.

## Technical context

- Python 3.10+ (stdlib only) for `scripts/holddown_enable.py`; Bash wrapper.
- Storage: runtime `openclaw.json`, a private backup and a private record of the original entry beside it. No database.
- Tests: `unittest`, with a stand-in stdio server for `tools/list`; no network.
- External: `holddown` (pinned in the installer text and the guide) and the existing junos-mcp-server.

## Constitution check

- III, VIII: the ServiceNow gate and the verify step stay as they are; Holddown adds its own checks in the call path.
- V: MCP on both sides; no other integration pattern.
- VII: one skill, about refusals and approvals; Junos procedures stay in `junos-network`.
- XI: catalog, generated `catalog.sh` and `env-map.js`, effects, plan-steps, installer function, baseline fixture,
  counts, README, SOUL.md, TOOLS.md, CLAUDE.md, skill, guide, tests. Not applicable: server README (no server in
  NetClaw), `config/openclaw.json` (the entry is already there and is changed per host), the example environment file
  (no new variable).
- XIII: no secret is written or printed; device logins are not read.
- XV: off unless enabled, and undone by one command.
- XVI: this spec set, committed before the code.

## Project structure

```
scripts/holddown-enable.sh, scripts/holddown_enable.py
workspace/skills/holddown/SKILL.md
docs/HOLDDOWN.md
tests/holddown/{common.py,test_enable.py,test_docs.py,run-tests.sh}
specs/234-holddown-integration/
```
