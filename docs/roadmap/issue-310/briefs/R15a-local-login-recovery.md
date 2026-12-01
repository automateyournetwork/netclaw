# R15a — Named local login and emergency access

On November 29 the owner selected named local accounts for cloud and standalone on-prem Borders, followed by BYO SSO. If SSO or a cloud identity account becomes unavailable, a customer needs a documented local way to recover NetClaw access on a reachable Border. This brief feeds the numbered login spec after the [enterprise Border contract](../../../../specs/201-enterprise-border-authority/spec.md).

## Operator journeys

1. On a fresh installation, the organization establishes its first named owner, enrolls a second named engineer and signs each in through the supported client. An on-prem customer can complete setup, sign-in, logout, recovery and revocation with the cloud disconnected. Each person gets a stable principal. Authorization and private history follow that principal.
2. An administrator disables an engineer or revokes their sessions while another engineer remains active. Existing browser sessions, streams, VS Code and Mobile sessions must respect revocation within the bound set in the numbered spec. An isolated Border that cannot establish fresh authority must fail closed at the advertised bound.
3. After SSO is enabled and ordinary local sign-in is restricted, the identity provider becomes unavailable. A pre-enrolled, named custodian uses an installation-specific emergency credential on a trusted management path. A short-lived recovery session allows the custodian to repair identity configuration or restore a named administrator. Require explicit recovery scope, reason, expiry and local audit. Verify revocation and rotation before closing the incident.
4. After a 1.x upgrade, the existing owner can claim their own installation history. A newly created account with the same display name or email cannot claim another person's history or attach to their sessions.

## Proposed recovery controls for the numbered spec

- Customer-controlled enrollment and credential custody, independent of the provider being recovered. Qualify a locally verifiable strong factor. Each custodian is attributable. Ship without universal, vendor-held or shared default credentials.
- Recovery is local to a reachable installation and its trusted management boundary. Document how a customer reaches that boundary when their external identity system is down. A provider-wide outage that removes every cloud Border leaves the enrolled on-prem members cold.
- Scope emergency access to restoring NetClaw identity administration. It grants no cloud IAM privileges, device-change authority, implicit cross-member permission or exemption from approvals. Normal access resumes under the restored user's grants.
- Retain a durable, secret-free local record of each attempt, custodian, grant, recovery action, expiry and revocation. Make events available to the authorized auditor locally, and forward pending notifications when connectivity returns. Test that the operator can rotate the credential and invalidate an existing recovery session.
- Qualify an SSO outage and an unavailable cloud identity account separately from loss of the Border host, local audit storage or local recovery credential. Record the recovery path on HUD, and the expected behavior on VS Code and Mobile. The numbered spec must set expiry, revocation and custody defaults and demonstrate the supported recovery surfaces.

Independent emergency credentials, monitoring and routine recovery exercises are also described in [Microsoft's emergency access guidance](https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/security-emergency-access). NetClaw must verify its own local, outage and authority guarantees.

## Acceptance evidence

Use two named engineers and a named recovery custodian. Record local sign-in with external identity unavailable, per-account revocation without disrupting the second engineer, recovery during enforced SSO, expiry and reuse refusal, and the audit trail after reconnection. Show that the recovery identity cannot start protected member work. R15b supplies the full multi-user isolation suite and R17 supplies the fine-grained authorization and approval matrix.

The numbered implementation is [Spec202](../../../../specs/202-border-local-login/spec.md). The owner selected group-wide accounts with quorum required on HA Borders and normal account administration from HUD, VS Code and Mobile. See the [operator procedure](../../../../specs/202-border-local-login/quickstart.md) and [qualification record](../../../../specs/202-border-local-login/verification.md).
