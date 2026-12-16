# Protected member qualification tasks

## Setup and prerequisites

- [x] T001 Record version, image and authority boundaries in specs/233-protected-openclaw-runtime/research.md.
- [x] T002 Verify public agent manifests, DefenseClaw archive, policy closure and CPU model artifacts against labs/ollama/model-lock.json in a fresh private staging area.

## US1 · Select a qualified member

- [x] T003 [US1] Reproduce the v2.1.7 rejection. Cover wrong image, version, family, provider, signed revision and source changes in tests/n2n/test_protected_openclaw_233.py.
- [x] T004 [US1] Implement exact image and family validation in mcp-servers/protocol-mcp/bgp/federation/protected_docker.py and protected_calculator.py with a pinned shared lookup.
- [x] T005 [US1] Constrain the upstream CLI, container inspection, guard and one-tool interface in mcp-servers/protocol-mcp/bgp/federation/protected_docker.py. Exercise failure classification.
- [x] T006 [US1] Prove admission parity and existing family compatibility across tests/n2n/test_protected*.py.

## US2 · Preserve existing installations

- [x] T007 [P] [US2] Test safe diagnostics, unchanged installer defaults and preservation of customized interactive homes in tests/n2n/test_protected_openclaw_233.py.
- [x] T008 [US2] Add distinct metadata to config/installer-runtime.json and a read-only local preflight under scripts/.
- [x] T009 [US2] Document acquisition, revision review, coexistence, refusal messages, rollback and restoration in docs/ and specs/233-protected-openclaw-runtime/quickstart.md.

## US3 · Execute an attributable read

- [x] T010 [US3] Build isolated qualification inputs for actual enrollment, authenticated HUD and original receipt verification with the existing scripts and labs/ollama/ helpers.
- [x] T011 [US3] Exercise denied or changed requests, absent guard and authorization fences using tests/n2n/ and the isolated qualification harness.
- [x] T012 [US3] Verify actual approved HUD reads, model and guard evidence, one native call, signed result, acknowledgement and audit against each admitted image.
- [x] T013 [US3] Verify named-user grant boundaries separately and confirm the customized installation remains unchanged. Record owned cleanup without replay in specs/233-protected-openclaw-runtime/verification.md.

## Closeout

- [x] T014 Reconcile README.md, TOOLS.md, operator notes, installer metadata and version documentation.
- [x] T015 Run the full affected contract suites, release checks and clean-tree review. Record passing and outstanding evidence in specs/233-protected-openclaw-runtime/verification.md.

US1 precedes integration. The US2 fixture is independent of Docker. US3 needs both the frozen runtime and migration safeguards. Only tested pairs may be declared supported. Preserve any original uncertainty, including unsuccessful lab attempts.

All 15 tasks passed for the scope in the [verification record](verification.md). The [receipt index](qualification.json) lists both completed reads and owned retirement. Site-specific confirmation and the untested combinations remain outside this scope.
