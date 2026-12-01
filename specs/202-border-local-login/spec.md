# R15a · Named local Border login and emergency identity recovery

The operator signs in at a reachable cloud or on-prem Border. Risk members accept machine work from their enrolled Border. Losing all Borders leaves member execution cold until authenticated authority returns under R14. A local host administrator is part of the infrastructure trust boundary.

## User stories and acceptance

1. **Member isolation (P1).** A fresh or upgraded member cannot present a NetClaw HUD, native chat gateway, operator bridge, owner ticket, named login, emergency administration or phone enrollment. Both harnesses retain the outbound worker. A missing or contradictory role cannot initialize identity authority. Verify refused startup before credential files or listeners exist.
2. **Named access (P1).** A customer installs or upgrades a standalone Border, claims the original owner from trusted local management, and provisions two individually identified people. All three human clients accept a named credential over the protected session endpoint. An ordinary operator receives their own subject. Display names convey no authority. A retained ticket or old session cannot access the installation after migration.
3. **Revocation (P1).** Disable an account or revoke its sessions. The next authorization and the final delivery of a pending response must fail. Other users continue. Authentication requires the authoritative Border for every request. The protected listener refuses streaming upgrades. Account-scoped operation history survives sign-out.
4. **Recovery (P1).** A pre-enrolled named custodian reaches trusted local management during an IdP outage or cloud-account outage. A one-use installation-specific credential buys five minutes to restore an existing named administrator. Scope and reason are mandatory. The recovery session cannot call operation APIs. Expiry, successful use, rotation and revocation invalidate it. The auditor can inspect a local durable event queue and acknowledge delivery after connectivity returns.
5. **Deployment proof (P2).** Qualify local and cloud placements with actual protected client flows. An HA Border needs fresh quorum-backed identity authority before serving a named session. Preserve earlier open-lab designations and the release hold.

## Requirements and success criteria

| ID | Requirement | Observable outcome |
|---|---|---|
| FR01 | Persist and check the installation's role before opening any human surface | Members expose zero application login endpoints or credentials |
| FR02 | Use named local credentials with salted password verifiers and throttling | Two users sign in offline and retain distinct stable subjects |
| FR03 | Migrate original history under the established owner | A second account with an identical display name cannot inherit it |
| FR04 | Bind cookies, CSRF, revocation, and history to one installation and subject | Previously issued credentials fail by the next authorization |
| FR05 | Restrict recovery to trusted Border management | Every attempt records an outcome; recovery restores only a named administrator |
| FR06 | Require independent recovery custody and policy enforcement | Local sign-in can be restricted; emergency credentials cannot sign in to clients |
| FR07 | Enforce the same server authority across HUD, VS Code and Mobile | Private results and persisted references stay with the authenticated subject |
| FR08 | Verify supported placements and outage behavior with live evidence | Unqualified placements fail closed and are identified in verification |
| FR09 | An identity administrator can manage users within HUD, VS Code and Mobile | Create, list, update, disable, re-enable and revoke accounts. An operator changes their own password using their current password. Custodian recovery retains its trusted management boundary. |

SSO integration, the multi-user isolation campaign, fine-grained authorization and the 2.0 release have separate roadmap acceptance.

The owner selected one account namespace per HA group. A user may sign in at any
eligible Border with quorum. Disable, session revocation and emergency restoration
are group-wide. A minority Border refuses named access and recovery. A returning
Border reads the current group decision before serving a user.
