# Implementation Plan: NetAPI threat check (spec 217)

**Branch**: `217-netapi-threat-mcp` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md) | **Release**: 2.0.6

## Summary

Pre-register NetAPI's public, keyless Streamable HTTP MCP as `netapi-mcp`; add an admin script that switches the runtime registration to the account endpoint with an optional `NETAPI_TOKEN`; add the read-only `netapi-threat-check` skill with a deterministic, stdlib-only planner/classifier that keeps internal addresses inside the network and keeps calls inside the published rate limits; document the provider relationship and the egress; test it offline and verify it live with benign public inputs.

## Technical Context

**Language/Version**: Python 3.10+ stdlib only (planner, admin script, tests); Bash wrappers
**Primary Dependencies**: none new. `scripts/netapi.py` imports the reviewed private-writer, dotenv, redaction, policy and MCP transport helpers from `scripts/cisco_iq.py` (spec 191)
**Storage**: none. Runtime `~/.openclaw/.env` (token, optional) and the runtime `openclaw.json` registration, both written by the existing private atomic writer
**Testing**: `tests/netapi/run-tests.sh` (offline, shell suite), `tests/netapi/live-api.sh` (opt-in)
**Target Platform**: macOS and WSL2 (installer policy)
**Constraints**: anonymous limits 30/min, 1,000/day (lookups); 6/min, 50/day (`search_new_domains`)

## Constitution Check

- XVI (SDD): spec, research, plan, tasks, data model, contracts, quickstart, checklist, verification present.
- XI (docs and counts): README, SOUL, SOUL-SKILLS, TOOLS, `.env.example`, `docs/THREAT-INTELLIGENCE.md`.
- XIII (secrets): token only from stdin to the private `.env`; templates in config; redaction on output.
- Read-only: every tool `readOnlyHint`; policy denies `get_download_url`; skill never writes.
- Honesty: token mode is labelled mock-tested, not live-validated.

## Project Structure

```text
config/openclaw.json                         # netapi-mcp keyless entry
config/netapi-policy.json                    # deny-by-default read-only allowlist
config/components/catalog.json, effects.json # component netapi, skill netapi-threat-check
scripts/netapi.py, scripts/netapi-enable.sh  # account/public switch, diagnose, policy-check
scripts/lib/install-steps.sh, plan-steps.sh  # component_install_netapi (no network)
workspace/skills/netapi-threat-check/SKILL.md
workspace/skills/netapi-threat-check/scripts/netapi_plan.py
docs/THREAT-INTELLIGENCE.md                  # NetAPI section
tests/netapi/run-tests.sh, live-api.sh, fixtures/
docs/releases/2.0.6.md
```

## Design decisions

See research.md R1-R8. In short: register, do not vendor; `transport` required; keyless template, token switched in at runtime by script; rate limits and private-range exclusion enforced by a deterministic helper; "not listed" wording fixed in the helper output and the skill.

## Complexity Tracking

| Item | Why | Simpler alternative rejected |
|---|---|---|
| Admin script for token mode | Keeps the shipped entry free of credential headers | A header template in the shipped entry would send an Authorization header to a third party for every installer |
| Planner helper | Models do not count calls reliably; egress filtering must be deterministic | Prose-only rules in SKILL.md |
