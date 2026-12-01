# Implementation Plan — Enterprise Border authority

**Branch** `201-enterprise-border-authority` · **Date** 2026-11-29 · [Specification](spec.md)

## Summary

Qualify cloud-only, standalone on-prem and connected same-enterprise deployments on the existing protected owner path. Give the operator a member-local view of attachment loss and restoration. Preserve per-effect admission, enrollment and original outcome recovery. R15a adds named local login and emergency recovery, including when SSO is required. R14's original global takeover topology retains its own outstanding qualification.

## Technical Context

**Language/Version**: Existing isolated Python 3.12 federation runtime, Python 3.10+ installer and supported HUD, VS Code and Flutter clients.
**Primary Dependencies**: Existing authenticated NCFED/iN2N channels, HA admission and enrollment, selected installer and native client recovery surfaces.
**Storage**: Existing private member status file and operation ledger, plus private acceptance receipts outside installation homes.
**Project Type**: Federation service, setup and native-client qualification.

The member daemon and its local clock must survive the test outage. Exercise both a clean disconnect and an unresponsive peer. Record the configured detection bound, scheduling tolerance, handshake durations and observed times. Existing heartbeat intervals alone cannot guarantee recovery while DNS, routes, enrollment or quorum remain unavailable.

## Constitution check

The proposed work uses existing role-specific services and grant checks. Qualification uses benign protected reads, isolated installations, no production configuration and no redistribution of private material. Preserve exact operation IDs, prior grants, file ownership and local audit. Inspect client evidence separately. The design introduces no external service or new protocol. Run regression, privacy and artifact-coherence checks before closure. The final qualification requires fresh evidence in disposable environments.

## Design and delivery

1. **Placement and enrollment.** Use the ordinary terminal/VS Code Claw Plan Risk setup for a full Border with its own member. For standalone on-prem, stage dependencies locally and isolate cloud routes before starting or restarting the services. Record each required local dependency. Use fresh isolated homes and an unrelated preservation sentinel. Compare a disposable supported 1.x installation before and after upgrade.
2. **Single-enterprise hybrid routing.** Exercise a protected same-organization path across a cloud Border and an on-prem Border under trusted membership. Test an independent organization's export separately. The Spec198 open-lab relay binds a specific trust profile. Preserve that restriction. Prefer existing authenticated organization membership for same-enterprise routing and keep foreign peers outside internal membership.
3. **Member-local evidence.** Extend the selected daemon's existing private status snapshot additively. Preserve legacy field meanings. Report the count of live authenticated eligible attachments, expected total, observation age and connection attempts using bounded identifiers and counters. Attachments can establish contact while quorum remains unavailable. Each protected effect still needs fresh admission. A status observation cannot authorize work.
4. **Fault and recovery.** Use an isolated network fixture first, then a fresh deployment. Exercise partial loss, total provider loss, an in-flight effect, a returning quorumless Border, and restored service. Record attempts and effects locally while the HUD is unavailable. Reconcile uncertain originals without a second approval or model or tool invocation.
5. **Clients and cleanup.** Check the actual HUD and Code against the original operation. Test Mobile if its enrollment or recovery path changes, or document the grounded no-impact decision. Archive private evidence and verify teardown only for the new qualification resources.

## Source and evidence

- Installer and enrollment use `scripts/setup-engine.py`, `scripts/lib/setup_risk.py` and `scripts/lib/setup_enrollment.py`.
- Federation uses `mcp-servers/protocol-mcp/bgp-daemon-v2.py`, `bgp/federation/ha/internal.py`, `ha/factory.py`, `ha/admission.py` and the existing member ledger under the protocol MCP tree.
- Client scope covers `ui/netclaw-visual/src/hud-server/protected-operations.js`, `extensions/netclaw-vscode` and `mobile/netclaw-mobile/lib/ncfed/endpoint_recovery.dart`.
- [State model](data-model.md), [availability contract](contracts/availability.md), [qualification sequence](quickstart.md), [source evidence](research.md) and [tasks](tasks.md).

## Acceptance boundary

Standalone on-prem covers a reachable locally authorized Border, locally installed software, locally available inference/tools and enrolled members. An on-prem execution member whose only authorized Borders disappeared must remain cold. The supported boundary for previously started effects is their recorded start, completion or uncertainty. Real whole-provider availability, physical placement and native-client recovery require their own evidence. Fresh cloud campaign cost and resource scope must be established before live qualification.
