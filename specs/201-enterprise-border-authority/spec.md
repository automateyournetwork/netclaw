# Feature Specification: Enterprise Border authority across cloud and on-prem

**Feature branch** `201-enterprise-border-authority`  
**Created** 2026-11-29  
**Status** Owner-defined R14 enterprise scope implemented and qualified on 2026-11-29. [Verification](verification.md) and [original signed-receipt index](acceptance-20261129.json).  
**Roadmap** R14 enterprise delivery for NetClaw 2.0

An enterprise operator needs to know where work is authorized, what remains available during an outage and how to recover the original result. The owner has made on-prem and cloud Borders first-class targets for 2.0. This specification establishes the deployment and authority contract used by subsequent login, SSO and permission specs. Existing owner-bound, protected read-only operations provide a way to qualify the contract before named users arrive.

## User Scenarios & Testing

### User Story 1 — Operate a Border in either location (Priority P1)

An operator installs a Border on premises or in a cloud, opens its supported client and completes a protected read through an enrolled member. The operator can tell which installation authorized the work and which member performed it.

**Independent test.** Start from a fresh installation in each placement. Use the ordinary operator setup and an enrolled member to obtain one signed result and its durable acknowledgment per placement.

1. Given a new on-prem Border, when the owner completes setup and authorizes a read, the on-prem Border records its authority and the executing member returns an attributable result.
2. Given a cloud Border and its enrolled member, the same operator journey produces the same evidence with the identities of that installation.
3. Given an upgraded installation with existing owner history, inspecting the recovered result still identifies its original owner, operation and executing member.
4. Given a standalone on-prem Border with all required services and an enrolled member on site, when all NetClaw cloud routes are unavailable, the operator can start the Border, access it locally and complete a fresh authorized local read. Verify the local Border identity, operation and acknowledged member effect throughout isolation and restart.

### User Story 2 — Use a connected hybrid deployment (Priority P1)

An operator enters through either location to request an explicitly permitted remote capability. Both organizations and the member retain their applicable access restrictions where an organizational trust boundary is crossed.

**Independent test.** Authorize one bounded read from on-prem to cloud and one from cloud to on-prem. Withdraw the remote export and verify the next request is refused before execution.

1. Given an authorized route, each receipt identifies the entry Border, requesting identity, responsible authority, executing member and original operation.
2. Given a reachable member outside the caller's scope, the request is refused and its execution count stays unchanged.
3. Given two separately administered organizations, establishing connectivity confers only the access explicitly granted by both sides.
4. Given cloud and on-prem Borders run by one enterprise, the operator can distinguish its internal routing and member enrollment from a separately administered peer's exports. An internal route cannot silently turn into an external grant or grant access to another organization's members.

### User Story 3 — Work through an outage (Priority P1)

Operators can distinguish available work from refused or pending work. An interrupted caller can recover the original disposition after reconnection.

**Independent test.** Interrupt the cloud/on-prem connection before approval, and separately after a member has accepted an operation. Reconnect and verify the execution count and identity for each operation. Record availability against the selected deployment contract.

1. Given loss of required authority or quorum, a new protected action is refused and no member effect occurs.
2. Given a request whose outcome is unknown, recovering through an authorized Border returns its original status or result. A second approval or execution cannot be created by recovery.
3. Given loss of one Border while another eligible Border can establish current authority, an enrolled member can accept fresh authorized work through the surviving path.
4. Given a customer whose only HA Borders and cloud members are in one provider, when that provider becomes unreachable, the cloud participants are unavailable. Each surviving on-prem member goes cold for Border-controlled work. Its process and heartbeat attempts continue. It cannot elect itself, use a cached approval to start a new effect or drain queued work.
5. Given a cold member, when heartbeats reach an enrolled Border again, the member verifies the returning identity and current authority, including quorum where required. It can then reconcile interrupted work under the original operation ID. A fresh authorized operation can run after restoration.
6. Given an effect already started before isolation, the member records its observed completion or uncertainty under the original ID. Subsequent protected steps require fresh authority. Compare starts and completions separately when checking the cold-state counters.

### Edge cases

Cover a returning former leader, an authenticated heartbeat from a Border without quorum, intermittent heartbeat replies, loss of a reply after execution, concurrent recovery, an unreachable results store, a retired member identity, and an unrelated external organization. Report identity-provider and model-provider outages separately from loss of NetClaw connectivity when those dependencies exist.

## Requirements

### Functional requirements

- **FR-001** Operators must be able to deploy and identify a full Border on premises and in the cloud, enroll its intended member and use the ordinary client entry point in each placement. Standalone on-prem startup, operation and restart with locally available dependencies must work without a connection to any NetClaw cloud Border or cloud account.
- **FR-002** Every protected operation must bind its original identity, caller, receiving authority, member and result. These bindings must survive reconnection and recovery.
- **FR-003** Within an organization, each protected operation must have exactly one execution authority at a time. Across organizations, the receiving organization and member must enforce their own grants. Entry through another Border must preserve restrictions.
- **FR-004** Loss of required authority must prevent approval and execution. An uncertain outcome must remain discoverable under its original identity and must prevent duplicate execution.
- **FR-005** Operators must be able to determine which actions remain available in each supported placement during WAN, authority and provider loss. The acceptance matrix must record the expected and observed outcome for each supported outage.
- **FR-006** HUD and VS Code must present the original identity and disposition on recovery. Assess Mobile separately and exercise affected enrollment, selection or recovery journeys. Record the precise client and platform used for each result.
- **FR-007** Preserve existing owner history, enrollment boundaries and prior protected-operation records across the supported transition from 1.x. Existing federation grants must retain their scope.
- **FR-008** Record cloud geography, topology and authority separately. A whole-provider availability claim requires observing fresh permitted work during each specified provider outage, then reconciling the original records after restoration.
- **FR-009** When a member loses contact with every eligible Border, it must stay running, continue bounded heartbeat attempts to its enrolled Borders, and enter a cold state for all Border-controlled work within a documented and tested detection bound. Every new protected effect still requires current authority, including during the detection interval. The member must retain queued, in-flight and uncertain operation records across the transition.
- **FR-010** A returning heartbeat must establish authenticated contact. Resumption of controlled work also requires current execution authority and valid member enrollment. Recovery must preserve the original outcome or uncertainty for prior work. A stale or ineligible responder cannot return a member to service.

### Key entities

A **Border** receives requests and enforces its organization's policy. A **member** executes an explicitly granted capability. The **operation authority** controls approval and admission for a particular operation. An **organization** owns its policy and grants. Placement describes where these run. Placement alone grants no authority.

## Success Criteria

- **SC-001** Both placements complete the ordinary owner journey on actual Borders. The standalone on-prem journey includes startup, a fresh protected local read and restart with cloud routes unavailable. Each accepted operation has one identified authority, one observed member effect and one verified original result and acknowledgment.
- **SC-002** Both hybrid directions pass for one enterprise. A separate external peer can use only its published export. After withdrawal of that export, the same type of fresh request is refused with zero additional member effects. Receipts identify the tested trust relationship.
- **SC-003** Both interruption cases are exercised. No operation has more than one approved effect, and every attempted recovery is attributable to its original operation.
- **SC-004** Each supported placement and outage in the agreed matrix has dated evidence of the expected availability or refusal. Provider-loss cases that were deferred or simulated are labeled accordingly.
- **SC-005** An upgraded installation preserves the compared owner, enrollment, grant and original-result records. Affected client journeys recover the same original operation and do not increase its execution count.
- **SC-006** In a one-provider HA acceptance run, isolate all enrolled cloud Borders and cloud members together while observing the on-prem member locally. Record time of last valid contact, cold-state transition, heartbeat attempts during isolation, and first authenticated contact after restoration. Observe zero new controlled effects during isolation and after a stale or quorumless response. Verify one freshly authorized read after restoration and no second effect for an interrupted operation. Record configured and observed detection and restoration times.

## Assumptions and owner decisions

The [Spec199 closure](../199-aws-multicloud-ha/closure-20261126.md) covers three authorities and 27 signed paths. [Spec177](../177-external-en2n-federation/verification.md) already exercised a local Border in external federation. Neither alone establishes standalone enterprise on-prem behavior or one global authority surviving provider loss.

- **D1 · Owner clarification, 2026-11-29.** A customer may host all HA Borders and cloud claws in one provider. Loss of that provider can take all of them offline. Surviving on-prem members must go cold when they lose all eligible Borders and continue heartbeating to detect restoration. This scenario has no surviving Border to take over. The availability guarantee for a separately configured multi-provider authority remains a distinct topology decision.
- **D2 · Owner clarification, 2026-11-29.** Standalone on-prem is a supported deployment. Local work can continue when an eligible local Border and its dependencies are available. Local members that depend exclusively on a lost cloud Border follow D1.
- **D3 · Owner clarification, 2026-11-29.** Cloud and on-prem installations must support named local accounts before SSO. Plan for local emergency access if SSO or cloud accounts are unavailable. The [login and recovery brief](../../docs/roadmap/issue-310/briefs/R15a-local-login-recovery.md) owns credential lifecycle and recovery privileges.

This feature qualifies the existing owner-bound read path. Named-user login follows in R15a. The original global-cluster provider-takeover requirements remain open for separate qualification. This spec makes no service guarantee for a failed authority's workload at a different provider. Historical campaigns and their spent approvals remain retired.
