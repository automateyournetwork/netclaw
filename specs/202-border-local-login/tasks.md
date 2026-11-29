# R15a delivery

| Task | Depends on | Implementation and exit condition |
|---|---|---|
| [x] T001 · Member isolation | Role inventory | Installer, service manager, HUD launcher, owner CLI and legacy Hermes broker deny human entry on an enrolled member. Qualify both harnesses. |
| [x] T002 · Named identity | T001 | Protected owner authority supports bootstrap, a verified legacy claim, salted password verifiers, stable subjects, login throttling and per-account revocation. |
| [x] T003 · Emergency administration | T002 | Local custodian factors, scoped five-minute grants, restricted policy, rotation, durable audit, GAIT export and acknowledged notification delivery. |
| [x] T004 · Client access | T002 | Existing protected HTTP contract accepts named accounts. HUD, VS Code and Mobile bind the server-issued session and retained operations to the verified principal. |
| [x] T005 · Failure and upgrade checks | T001–T004 | Recheck member denial, legacy tickets, old sessions, equal display names, independent account revocation and post-recovery authority. |
| [x] T006 · Standalone placement qualification | T005 | Run actual named clients, offline recovery drills and member checks on-prem and on a fresh cloud VM. Record verified retirement before closing the campaign. |
| [x] T007 · HA named identity | T002–T006 | Implement the owner-selected group identity with quorum, including cross-node revocation and recovery. Qualify partitions, failover and restoration on a fresh three-voter group. |
| [x] T008 · Operator-facing account administration | T002, T004, T007 | Expose named account creation, directory, role and display updates, password changes, enable/disable and session revocation through HUD, VS Code and Mobile. Test administrator, operator and quorum boundaries through the normal client entry points. |

All eight tasks closed on November 29, 2026. The [qualification report](verification.md) maps each requirement to its evidence.
