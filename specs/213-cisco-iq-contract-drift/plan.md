# Implementation Plan: Cisco IQ Contract Drift Fixes

**Branch**: `213-cisco-iq-contract-drift` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/213-cisco-iq-contract-drift/spec.md` (issue #391)

## Summary

Correct the spec 191 Cisco IQ integration against the official guide as quoted in issue #391: fix the inverted key-ownership rule everywhere, allowlist the three documented read tools, deny `mutate` by name and pattern, scope `run`/`apply`, map the documented HTTP status table in `diagnose`, add the `iqb_` prefix warning, an optional global host with `X-IQ-Region`, and the `transport: streamable-http` registration member. Record the re-verification in spec 191.

## Technical Context

**Language/Version**: Python 3.10+ (stdlib only), Bash wrapper (unchanged)
**Primary Dependencies**: none new
**Storage**: runtime `~/.openclaw/.env` and `openclaw.json` (unchanged mechanism)
**Testing**: `tests/cisco-iq/` unittest suite via `bash tests/cisco-iq/run-tests.sh` and `scripts/run-contract-tests.py --suite cisco-iq`; loopback mock only
**Target Platform**: macOS and Linux administrator hosts
**Project Type**: administrator CLI + skill + policy file
**Constraints**: never print or transmit the key outside the Bearer header to the configured endpoint; no network in the offline suite
**Scale/Scope**: one script, one policy, one skill, docs and catalog text

## Constitution Check

- Spec-driven: spec, research, plan, tasks, verification present (Principle XVI).
- Honesty: everything needing a key is labeled "mock-tested, not live-validated".
- Read-only by default: policy denies `mutate`; allowlist is the documented read set only.
- Secrets: unchanged private writer; the prefix check prints nothing derived from the key.
- Release handling: `docs/releases/2.0.2.md`; VERSION/CHANGELOG left to the coordinator.

## Project Structure

### Documentation (this feature)

```text
specs/213-cisco-iq-contract-drift/
├── spec.md
├── research.md
├── plan.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── diagnose.md
│   └── policy.md
├── checklists/requirements.md
├── tasks.md
└── verification.md
```

### Source Code (repository root)

```text
scripts/cisco_iq.py                       # statuses, HTTP mapping, policy deny list, host, prefix warning
config/cisco-iq-policy.json               # allowlist, deny list, patterns
specs/191-cisco-iq-mcp/contracts/policy.schema.json   # deny list, source, verified_at
docs/CISCO-IQ.md, workspace/skills/cisco-iq/SKILL.md  # corrected guidance
config/components/catalog.json (+ generated catalog.sh, env-map.js)
scripts/lib/install-steps.sh, TOOLS.md, SOUL.md, README.md, tests/contract-suites.json
specs/191-cisco-iq-mcp/{spec,research,quickstart,verification}.md + contracts/{cli,registration}.md
tests/cisco-iq/{mock_server.py,test_enable.py,test_operate.py,test_policy_docs.py,test_contract_drift.py}
docs/releases/2.0.2.md
```

**Structure Decision**: extend the existing spec 191 files; no new component, no new catalog entry, counts unchanged.

## Complexity Tracking

None. One new optional flag (`--host`) and one new policy member (`deny`).
