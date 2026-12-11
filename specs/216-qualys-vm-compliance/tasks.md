# Tasks: spec 216 Qualys VM and Policy Compliance

## Phase 1 — Research
- [x] T001 Download `qualys-cli-mcp` 1.0.0 and `qualys-cli` 1.0.0 wheels; record sha256, publisher, licence, release history (research.md R1)
- [x] T002 Import in an isolated scratch venv (`python -I`); enumerate the 24 tools (R2)
- [x] T003 Read the write guard, module allowlist and command validation source (R3)
- [x] T004 Read the keyring/config credential code; record the plaintext-fallback and locked-keyring hazards (R7)
- [x] T005 Read pagination (WARNING/id_min) and truncation handling (R8); exit-code mapping (R9)
- [x] T006 Decide adapter scope against the three workflows (R4, R6)

## Phase 2 — Spec artifacts
- [x] T007 spec.md, plan.md, data-model.md, contracts/, quickstart.md, checklists/requirements.md

## Phase 3 — Implementation
- [x] T008 `config/qualys-policy.json` allowlist / denied tools / guard / limits
- [x] T009 Launcher `mcp-servers/qualys-mcp/netclaw_qualys_server.py` (guard, pin, strip env creds, prune, adapter, scope)
- [x] T010 `mcp-servers/qualys-mcp/qualys_assess.py` deterministic report logic
- [x] T011 `scripts/qualys_netclaw.py` + `scripts/qualys-admin.sh` (tools, policy-check, diagnose, report)
- [x] T012 Skill `workspace/skills/qualys-network-assessment/SKILL.md`
- [x] T013 docs/QUALYS.md admin guide; `mcp-servers/qualys-mcp/README.md`
- [x] T014 Registration: config/openclaw.json, catalog.json + build-catalog.py, effects.json, install-steps.sh,
      plan-steps.sh, installer-preflight.json, python-components/qualys.txt, mcp-env-defaults.json, HUD server.js,
      catalog-baseline.json, .gitignore negation
- [x] T015 Docs surfaces and counts: README.md, SOUL.md, SOUL-SKILLS.md, TOOLS.md, .env.example

## Phase 4 — Tests
- [x] T016 Fixtures (Qualys XML-as-JSON) and stub `qualys-cli`
- [x] T017 `tests/qualys/test_assess.py`: workflows, pagination, unmatched, permission, service failure, stale, empty
- [x] T018 `tests/qualys/test_launcher.py`: real package + stub CLI; allowlist over stdio; guard; pin; env strip
- [x] T019 `tests/qualys/test_admin.py`: report (saved + stub live), diagnose, policy
- [x] T020 `tests/qualys/run-tests.sh` + `tests/contract-suites.json` entry

## Phase 5 — Verification and release
- [x] T021 Gates: run-contract-tests (qualys), reconcile-mcp, verify-spec-artifacts, catalog checks, touched unit tests
- [x] T022 verification.md with commands, exit codes, versions; mock-only labelling
- [x] T023 docs/releases/2.0.5.md
