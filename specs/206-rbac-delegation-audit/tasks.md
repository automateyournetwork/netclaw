# R17 tasks and dependencies

All 16 engineering tasks have local qualification receipts. A checked task has engineering evidence in [verification](verification.md). The owner delegated the policy-engine selection. The owner accepted R17a and R17b on December 6. Release defaults remain separate from this ledger. The local fixtures and supported operations are identified for each milestone.

## Kickoff and common foundation

- [x] T001 Establish the isolated R16 parent, standalone Spec Kit feature, phased contract and first Administrator/User journey in `specs/206-rbac-delegation-audit/`. Trace FR01–FR12 and SC01–SC07 to implementation and acceptance.
- [x] T002 [US0] Add the existing trusted onboarding route to `docs/GETTING-STARTED-VSCODE.md` and reproduce the inherited identity, machine-only, approval, audit and CR baseline. Record fixture boundaries in `verification.md`. FR01, FR07, FR10, FR12.
- [x] T003 [US0] Resolve the working scope and engine under the owner’s delegated engineering decision and record it in `research.md`. Implement the trusted, one-time first policy administrator setup in `scripts/protected-owner.py` and standalone/group authority. Add a protected-Border-only setup handoff in the existing installer/wizard. Test original-owner upgrade, independent admin enrollment, last-admin/last-policy-admin and error recovery. FR01, FR10, FR12, SC06, SC07. After T001–T002.

## R17a · resource permissions and execution authority

- [x] T004 [US1] Implement a closed policy schema, revisioned assignments and the shared evaluator under `mcp-servers/protocol-mcp/bgp/federation/`. Add role × action × scope oracle, deny precedence, conjunctive matching and attenuation tests in `tests/n2n/`. FR01, FR02, SC01. After T003.
- [x] T005 [US1] Extend `sso_identity.py`, local/group account authority and `ui/netclaw-visual/src/hud-server/sso-providers.js` to project verified scoped membership, expiry and epoch. Resolve inventory identities from trusted NetBox, commit revisions and fence stale snapshots. Test local/prelinked/JIT, concurrent edits, cross-tenant and unavailable sources. FR01, FR02, FR05, FR12, SC01, SC07. After T004.
- [x] T006 [US1] Integrate named capabilities, scoped policy administration and direct/agent admissions in `protected_service.py` and `ui/netclaw-visual/src/hud-server/protected-operations.js`. Exercise direct HTTP, WebSocket, CLI, agent tool calls, mixed targets and private workspace boundaries. FR02, FR03, FR05, FR10, SC01. After T005.
- [x] T007 [US2] Add negotiated named assertions to `authorization.py` and `ha/federation.py`, bind provenance, expiry, exact parameters, audience, chain and pairwise alias. Test internal and external grant withdrawal, clock/registration/generation changes and legacy peers. FR04, FR05, SC02. After T004–T005.
- [x] T008 [US2] Integrate the actual effect check in `execution.py`, `protected_service.py`, `ha/member.py` and `ha/admission.py`. Cover MCP, SSH, APIs and workflow children, direct and delegated, OpenClaw and Hermes, with durable claims/unknowns. Test current CR/approval adapter denial until B1 exists. Record per-effect zero-start counters. FR03–FR06, FR10, SC01, SC02, SC06. After T006–T007.

## R17b · independent decisions, change control and audit

- [x] T009 [US3] Add the frozen named review, scoped approver inbox and atomic decision/claim to `protected_service.py`, `protected_store.py` and HA authority. Test alias self-review, newly reset credentials, competing reviews, revision edits, revocation and lost replies. FR04–FR06, FR09, SC03. After T005 and T007.
- [x] T010 [US3] Wire current trusted ServiceNow CR state, CI set and change window to the execution guard, reusing `mcp-servers/multivendor-cli-mcp/tools/change.py` and the existing Terminal Intent Local/Lab contract. Exercise observation, baseline, verification, rollback/escalation, unknown send and mixed-target refusal. FR03, FR05–FR07, SC02, SC03. After T008–T009.
- [x] T011 [US4] Extend `bgp/federation/audit.py` and `gait.py` with redacted receipts and independently verifiable heads. Add scoped query to the Border, secure pagination and private origin correlation. Exercise denial, unknown, audit failure before/after send, terminal truncation and redaction canaries in `tests/n2n/`. FR04, FR08, SC04. After T007 and T009.
- [x] T012 [US5] Integrate named capabilities, policy assignment, exact approval, protected audit and original status in `ui/netclaw-visual/src/dashboard/`. Exercise first-admin handoff and distinct approver in a real browser. FR08, FR09, FR12, SC04, SC05, SC07. After T006 and T009–T011.
- [x] T013 [P] [US5] Extend `extensions/netclaw-vscode/src/client/owner.ts` and `src/views/owner.ts` with server-filtered actions and a scoped reviewer reference. Exercise a real extension host with two people, native cancellation, stale digest, account switch, revocation and reconnect. FR06, FR09, FR12, SC05, SC07. After T006 and T009–T011.
- [x] T014 [P] [US5] Extend `mobile/netclaw-mobile/lib/cloud/owner_client.dart` and `lib/screens/cloud_owner_screen.dart` with the named review contract, separate inbox and local confirmation. Verify fresh Border checks after biometric confirmation, deep-link substitution refusal, revocation, cancellation and original recovery in a running app. Record simulator/physical scope. FR06, FR09, FR12, SC05, SC07. After T006 and T009–T011.

## Qualification and review

- [x] T015 [US2] Run the [walkthrough](quickstart.md) for standalone, signed HA, internal/external routes, both worker runtimes, version/flag-off behavior, failover, quorum loss, fresh-install/upgrade and machine-only Risk. Capture original signed operation/ack and refusal evidence. FR01–FR08, FR10, FR12, SC01–SC04, SC06, SC07. After T008–T011.
- [x] T016 [US5] Reconcile native evidence, qualify end-to-end first Administrator/User journeys, run regressions and artifact-coherence checks, record both milestone dispositions and R16 dependency in `verification.md`. Human review and coordinated release remain separate decisions. FR08–FR12, SC04–SC07. After T012–T015.

T006 and T007 can be developed independently after T005. T012–T014 share the same server contract and separate client code. Test failures or uncertain live effects stop that campaign and retain its original evidence.
