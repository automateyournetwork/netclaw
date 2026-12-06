# R17 engineering verification · December 3, 2026

Spec206 lives on `206-rbac-delegation-audit` in a separate worktree cut directly from R16 `b0d24fc650f443abede1842d7ad1299e8e831497`. The owner delegated the policy-engine decision. R17 uses the same restricted declarative Python evaluator at the Border and executing member. Each authority supplies its own trusted inputs. [Decision](research.md) · [Task ledger](tasks.md)

**All 16 engineering tasks have local qualification evidence. The owner reviewed and accepted R17a and R17b on December 6.** Normal named execution defaults and the coordinated 2.0 release remain held. This branch merges the December 6 R16 fixes: refused SSO callbacks are audited and Entra token age counts from real issuance.

## Qualification by milestone

| Milestone | Observed result | Evidence |
| --- | --- | --- |
| R17a · identities, roles and resources | The trusted first-administrator CLI admitted one bootstrap winner. A fresh three-voter etcd group also admitted one winner for bootstrap and policy seed. The first administrator provisioned named accounts. Explicit roles, deny precedence, scope attenuation, current inventory and session epochs controlled access. A linked Keycloak session received one group-derived resource permission. On December 6 a linked Microsoft Entra session did the same, both from the ID token group claim and through Graph group overage. Signing into that same account by password did not carry the group permission. | [Operator walkthrough](quickstart.md) · [SSO qualification](review-verification.md#r16-linked-login-with-r17-resource-permissions) · [Entra](review-verification.md#entra-linked-login-with-r17-resource-permissions) · [Receipt index](receipt-index.json) |
| R17a · machine execution | Real OpenClaw and Hermes machinery ran the pinned subnet MCP. Independently administered internal and cross-organization paths verified original member signatures and acknowledgments, recovered after loss/election, and denied fresh work after withdrawal. The external peer received a pairwise alias. Fresh SSH and HTTPS device fixtures exercised scoped device reads. A frozen two-child workflow reauthorized each child. | [Delegation and receipt digests](diagnostic-verification.md) · [Workflow](workflow-verification.md) · [Device exercise below](#device-and-change-exercises) |
| R17b · two-person changes | The requester, independent reviewer and executing member had separate authority. Competing reviewers produced one decision. The fixed interface-description operation checked independent current ServiceNow, NetBox, enrollment, policy, baseline and ETag before a conditional PUT. Verification and a separately approved restoration read back the expected configuration. | [Review and change qualification](review-verification.md) |
| R17b · audit and clients | Scoped queries joined decisions, refusals and original outcomes. A separately retained signed head detected history changes and tail truncation. Chrome, an actual VS Code extension host and an iOS simulator exercised distinct named requester/reviewer sessions. A withdrawal while the Mobile biometric dialog was open produced zero decision submissions. | [Audit witness](review-verification.md) · [Client observations](client-verification.md) |
| Integration and release | R16 closed at 9/9 on December 6 after live Entra sign-in, group admission and Graph overage in an owner-administered dev tenant. The owner accepted R17a and R17b on December 6. Named execution is opt-in and the coordinated 2.0 release is held. | The December 4 and December 6 receipts are in `specs/205-enterprise-sso/` on `205-enterprise-sso`. This worktree retains the [R16 qualification at its branch point](../205-enterprise-sso/verification.md). |

The December 4 handoff reran the resource-policy, SSO-derived permissions and independent-review suites on R17 commit `02405814`. All 45 tests passed.

## Administrator onboarding and upgrades

On a fresh signed group, the trusted management CLI ran against three separate Borders at once. One process created the first administrator. That administrator added a second identity administrator. The second administrator provisioned the ordinary user. One administrator nominated the other to manage resource policy, and that nominee accepted using a separate login. The last-policy-manager safeguard refused removal. Across the same actual quorum, the linked user received site 1 from the group-claims interface, lost access after withdrawal, and received zero group rights by password. The HA exercise supplied controlled verified-claims inputs at the provider boundary. The independent real Keycloak browser exercise followed the complete provider flow on a standalone Border. [Signed provider exercise](review-verification.md#r16-linked-login-with-r17-resource-permissions) · [HA receipt index](receipt-index.json)

Two fresh standalone upgrade exercises ran the R16 CLI from its pinned checkout against private homes and then ran the R17 CLI against those same homes. The existing named administrator kept its subject. The legacy owner claimed the initial named account using its unspent owner ticket and kept its subject. Both initialized revision 1 with zero resource grants and refused a duplicate bootstrap. [Upgrade receipt](receipt-index.json)

## Device and change exercises

A privately enrolled standalone machine received requests through a TLS 1.3 exporter-bound connection. Its fixed diagnostic read used independent live inventory, pinned the endpoint and host key, and entered the existing pyATS/Unicon broker with a frozen `show version` command. After SSH login the child asked the member for another single-use admission. The member checked its own configuration and asked the originating Border to recheck and consume the current operation before the child sent the command.

- For `1a81b215-7905-51c5-9135-2693361f913a`, the loopback IOS-shaped SSH fixture logged one `show version`. Original status recovered the captured response. Moving the device out of the assigned site made the stored output unavailable. The other site produced zero commands.
- A second login reached the fixture. The test withdrew the requester’s diagnostic grant before presenting the CLI prompt. The member recorded a refusal and the SSH transcript contained zero additional commands. The adjacent NetBox metadata operation was `0ddfb298-996d-5737-b4bc-930bf34bdf82`.
- An earlier fixture shut its attachment immediately after the initial RPC deadline. Its command remains recorded as uncertain. Subsequent campaigns used fresh operation identities and status-only recovery. The original operations were never retried for evidence.
- In the original standalone campaign, an OpenClaw machine verified one conditional interface-description edit (`9fd471ab-0532-5093-bf55-55f97a389903`) and one independently reviewed restoration (`21d6a3de-3923-5a30-96b7-6eef1e30fdf6`). A third fixture dropped the device reply after one PUT. Operation `743ac285-9838-51f5-9808-173a836807ef` stayed unknown through status recovery. The final standalone campaign repeated all three cases using new synthetic operations after staged result persistence was added. It also counted one PUT per case. Fresh HA runs independently tested a leader change and a withdrawal at the final permit, each with zero PUTs. [HA and RESTCONF receipts](review-verification.md)
- The production-shaped tests used isolated HTTPS ServiceNow, NetBox and RESTCONF services. The existing Terminal Intent Local/Lab workflow retains its own explicit endpoint designations, private change record, baseline, rollback and APPLY phase. The named RESTCONF writer requires a production-form CR. [Guard tests](../../tests/n2n/test_named_change_control_206.py)

In a separate switch-off exercise both standalone roles disabled named execution after the device had signed a result and the Border had lost its reply. Status recovered the same signed metadata operation over the authenticated connection. A fresh diagnostic request started zero effects. The normal Hermes launcher and HA/peer fixtures also exercised original lookup with execution switched off. The disabled state never resumes an unstarted workflow child. [Original references and signatures](diagnostic-verification.md) · [Device receipt](receipt-index.json)

## Mobile system controls

The ordinary Flutter entrypoint ran on an iPhone 17 Pro simulator with iOS 26.5. XCUITest pressed **Open** on the system URL sheet. The app accepted the inbox URL and refused a substituted approval URL. The authenticated Border counted zero decision requests. After an OS Face ID nonmatch, XCUITest pressed the native **Cancel** button. The requester independently recovered the same pending review revision. A separate OS Face ID match had already qualified the permitted approval. The earlier integration-test harness had mounted a single screen and had observed zero OS links. [Client evidence](client-verification.md) · [Original observations](receipt-index.json)

## Operational boundaries

The recorded device read is fixed to `show version` and the recorded change edits one existing interface description. Named knowledge returns metadata for a published collection. The standalone read-only workflow is two declared IPv4 subnet calculations. External execution was qualified for the signed read. Undeclared tools, arbitrary device commands, additional workflow shapes and cross-organization writes have no named admission in this implementation. The witnesses used synthetic network resources and independently identified test accounts on one host. Customer equipment, tenant-specific ServiceNow interoperability, physical Mobile devices, external custody of a customer’s witness key and human sign-off have no R17 receipt. [Workflow scope](workflow-verification.md) · [Device and audit contract](contracts/authorization.md)

Fresh sign-in with a real isolated provider, distinct accounts and native software covered the tested steps of the guided Administrator/User journey. First-time operator usability without assistance requires an actual new operator. The named feature is off in normal release configurations. This branch does not change a version, package, store listing, release default or R16 task.

## Engineering checks

The dated [receipt index](receipt-index.json) identifies the private originals without publishing credentials, raw device output or private workspace data. The purpose-built tests cover matrix decisions and loss/withdrawal at individual effects. The [bounded Ralph record](checklists/ralph.md) describes the defects found and the checks repeated after repair. Spec Kit prerequisite discovery resolved this feature independently of Spec205.

The final combined run passed **301 Python tests** across R17, inherited identity and approvals, both protected launchers, HA authority and factory, pyATS packaging and production change guards. The final focused JavaScript rerun also passed 37 HUD/SSO/access cases and all four VS Code installer-handoff cases. The focused delegation and legacy run passed 311. These selections overlap. The client runs passed **600 HUD tests** with one skip, **233 extension tests** with three skips and **546 Flutter tests**. Flutter analysis, extension type checking and application builds passed. Five tests initially failed to discover a shared pytest fixture when collected with the legacy suites. Explicit fixture import restored the combined run. An inherited Flutter timing assertion failed during a simultaneous simulator build, then passed in isolation, at the pinned parent, and in the full serial rerun. [Native receipts and test limits](client-verification.md)

The frozen Hermes launch went through the ordinary role validator and executable. The daemon opened zero listening TCP sockets, used its enrolled outbound channel, returned one signed result and exited cleanly. Independent Border and member journals retained the original signature through a Border audit outage and member disconnection. A fresh HA leader also recovered that staged signature with its member attachment offline. [Launcher](diagnostic-verification.md) · [Result retention](review-verification.md)

## Observations at the pinned parent

| Exercise | Observed result | Scope |
| --- | --- | --- |
| Separate worktree and Spec Kit discovery | Branch `206-rbac-delegation-audit` started at `b0d24fc650f443abede1842d7ad1299e8e831497`. Prerequisite checks resolved only Spec206, then found research, data model, contracts, quickstart and tasks. | R16 primary worktree retained its branch and source. Its T008 is open. |
| First-admin management CLI | On a disposable standalone protected Border role/profile/SQLite fixture two simultaneous `bootstrap-local` processes yielded one winner and one `already_initialized` refusal. The winner added a second administrator and an ordinary user through the CLI. Three local password sessions had distinct subjects. The second administrator listed exactly two administrators and one user. The ordinary user's directory read returned `administrator_required`. | Actual trusted CLI and account authority. Local fixture, zero device effects. This run used password sign-in. The R16 provider evidence remains in its own ledger. |
| Existing identity, authorization and audit tests | 104 passed across nine Python suites for local bootstrap, user administration, SSO, group identity, member role, HA admission, owner approval, audit loss and production change gates. | Python 3.10.14 test environment, supported Node 24.19.0 for member-launch subprocesses. Identity, HA and ServiceNow cases here are fixtures. |
| Existing HUD protected ingress | 15 passed, zero skips or failures in `protected-operations.test.js` on Node 24.19.0. | HTTP route regression, no native R17 approval flow. |

The first account-management test run passed 22 cases and failed five member-launch cases before the role guard loaded. The clean worktree lacked the HUD dependency tree and the shell selected Node 25.3.0. Verified the HUD lockfile matched the pinned checkout, copied its installed dependencies into the new worktree and selected Node 24.19.0. The complete rerun passed. The earlier 77-test subset is part of the 104 total.

### Repeat the baseline from the R17 worktree

Use a test environment with the existing federation dependencies and pytest, the checkout's HUD dependencies from its lockfile, and the repository-supported Node on PATH.

```sh
python -m pytest -q tests/n2n/test_border_login_202.py \
  tests/n2n/test_named_account_management_202.py tests/n2n/test_sso_identity_205.py \
  tests/n2n/test_ha_group_identity_202.py tests/n2n/test_protected_role_173.py \
  tests/n2n/test_ha_admission_179.py tests/n2n/test_protected_approvals_171.py \
  tests/n2n/test_protected_audit_171.py tests/unit/test_production_change_gates.py
node --test ui/netclaw-visual/src/hud-server/protected-operations.test.js
```

## Kickoff receipt index

Private directory `~/.local/share/netclaw/spec206-r17-design-20261203/`. Hashes cover the original local files.

| File | SHA-256 |
| --- | --- |
| `first-admin-cli.json` | `162fc4477a17ee15a8aa59f522679a8a03df0f5f0d648d12af0a555a3463f401` |
| `combined-baseline.txt` | `7f945df63a8b4134f5cf77353f3545642324988e697a80e3cfc94bb0fb026c81` |
| `hud-ingress-baseline.txt` | `0e5f80422e55b1acf7380c3b9a0811a5f47c3ea662133eb936682c2afaace87a` |
| `pass-3-stop.txt` | `eeafe36c2ae657ded4c5c9121f44b84c0daf7bb18fb673408eec66606ec92b44` |
