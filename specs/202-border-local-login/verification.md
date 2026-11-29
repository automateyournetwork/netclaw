# Spec202 qualification · November 29, 2026

## Human entry and member behavior

The Border is the only NetClaw human entry point in a Risk. Named sign-in, user administration and emergency recovery require an eligible Border. The enrolled OpenClaw worker initiated its outbound connection and had zero listening TCP sockets on the Mac and GCP hosts. A live enrolled Hermes worker had its machine permission broker and authenticated companion on loopback. Its descriptor contained no operator key. Human session and operator routes refused access. Local ticket and recovery commands against either member refused before creating an owner database. This qualification covers NetClaw application access. Customer-managed host SSH, console and hypervisor access have their own controls.

The role checks cover fresh setup, service-manager starts, stale launch definitions, direct HUD launches, the full federation daemon, and trusted management. Conflicting, missing, duplicate or substituted role records cannot initialize named authority. Upgrading an already-running legacy member requires stopping its previous HUD and interactive gateway and verifying its services and listeners after restart. No existing customer member was upgraded in this campaign. R14 contains the separate signed-work and cold-to-active heartbeat proof after complete Border loss.

## Standalone Border

An isolated on-prem Mac ran the protected operations factory with a real Risk store and private operator bridge. A fresh GCP Ubuntu VM ran the production federation daemon and protected HTTPS ingress. It used an IAP tunnel, no external IP and no service account. Chrome, the VS Code extension client and the Flutter HTTPS client established named sessions on both placements. Separate subjects survived equal display names. Disabling an engineer denied their next request and preserved the administrator's session. The standalone Flutter transport test used a memory secure-store adapter. The standalone editor test exercised the extension client over TLS.

In each placement, two incident drills restricted ordinary sign-in and cut network access to the recovery command. A previously enrolled custodian restored an existing named administrator. Previous factors, grants and credentials were refused, the restored subject was preserved, and rotating the custodian invalidated pending grants. The Mac sandbox denied outbound connections. The GCP command ran inside its own disconnected network namespace. Both drills began from an already trusted management shell. Obtaining a fresh provider console session during an IAM outage requires the customer's independently available host access. R16 owns the future live identity-provider integration.

On the Mac, an unavailable notification receiver retained pending events. After recovery, the receiver authenticated with mutual TLS, acknowledged 33 distinct events and left zero pending. The GCP GAIT projection exported 34 events. The first GCP campaign ran 537 seconds through compute and network retirement. The VM, disk, address, firewall, subnet and network were absent. Its initial key-inventory check missed a nested OS Login public key. A subsequent profile check found the exact campaign key, removed it and verified zero matches in both the actual profile and the nested key inventory. The unrelated fingerprints were unchanged. The separate correction receipt supersedes the original key count.

## HA Border group

Three real etcd 3.6.16 voters and three independent protected Border daemons ran on the Mac host. Each Border had a separate installation, key, private home and HTTPS hostname. The signed manifest selected named local identities. The group used real TLS, authenticated quorum reads and independent per-Border voter connections. A single named account produced the same subject on all three nodes. Each node refused another node's cookie.

With every voter link severed for one Border, that Border refused a new login, an existing session and emergency recovery. A majority-side disable stayed effective when that Border rejoined. After a leader stop, a surviving Border became leader and preserved the subject. Stopping two voters caused sign-in and emergency recovery to fail through all three Borders. After quorum returned, the same account signed in. Under restricted login, one Border issued a custodian grant, another restored an administrator, and the prior credentials and spent grant were refused. A real five-minute grant expired. These were local process and transport faults. The earlier multicloud campaigns remain retired.

A snapshot from before a revocation cannot establish fresh human authority. Supported whole-group disaster restore requires a replacement generation. It discards old identity records and fences identity bootstrap and recovered credentials. The supported recovery path for an ordinary node rejoin is quorum catch-up. Live tests cover normal leader changes and rejoin. The disaster-restore fence is covered by regression tests.

The group identity API admits sign-in, session inspection, logout and named account management. R17 retains the authorization gate for protected execution by new human principals. Named-group member operations stay unavailable. Standalone keeps its verified original owner execution path. A secondary account cannot approve an operation. Its same-name identity cannot read the original owner's history.

## User administration and native qualification

The directory returns only username, immutable subject, display name, role and disabled status. Normal authenticated clients can create accounts, change role or display name, disable or enable a user, revoke their sessions, and reset an eligible operator's password. Account holders can change their own password. Role and account security rules are enforced transactionally on the Border. The final enabled administrator is protected, and peers cannot take over current or former administrators by resetting their passwords. An anonymous request, open-lab session, signed-device session or recovery grant has no remote administration authority.

Chrome 158 verified the signed group and signed in at two distinct HTTPS hosts. Chrome's live HUD account form created and edited an operator, reset its password, revoked sessions, disabled and re-enabled it, and signed out. VS Code 1.147 opened a real extension host, verified the signed group, used native masked password input at two distinct Borders and signed out. The native credential stayed with its issuing node.

The actual VS Code management command listed users, created an operator, disabled and re-enabled it, revoked its sessions and verified the final directory state. A second VS Code run at another group node reset a disposable operator's password, edited its display name, promoted it, and signed in as that account. The account holder proved the current password to self-demote, lost the previous session, changed their own password as an operator, and signed in again under the original subject. The administrator then disabled the test account.

A legacy build of the HA directory had stored names as hashes. In the live group, a pre-directory administrator first received a reauthentication requirement. Reauthenticating the original account made its name available on all three nodes. The completed directory contained the same subjects and roles at each Border. Simultaneous same-name creation committed one account. The competing request received the already-exists response.

A second fresh GCP Border ran the production daemon and protected HTTPS HUD. Chrome connected through IAP, signed in, created and edited an operator, disabled and re-enabled the account, and verified the ordinary operator's view. Nine HTTPS checks also covered session revocation, an operator's refused management request, administrator password reset of an eligible operator and that operator's own password change. The subject survived both changes. The guest recorded 24 identity audit events. Seven installed production source hashes matched the tested build.

On an iPhone 17 Pro simulator running iOS 26.5, the Mobile app verified the signed enrollment anchor, accepted a named administrator through the masked native sign-in form and loaded the group directory. In **Manage Border accounts**, the administrator created a named operator and disabled it. The app displayed the disabled account, signed out, verified a second Border, and signed in and out with the same group account. The runner used the native Keychain and CryptoKit with a campaign trust root and an isolated DNS mapping. The test transcript and ingress records independently show both successful sign-ins and sign-outs. Flutter removed the test app and its private result at teardown. The indexed host receipt is reconstructed from those retained records. Physical handset qualification remains open.

## Closure

All eight R15a delivery tasks passed. The federation suite finished with 2,904 passing and 14 skipped, and 70 focused identity regressions passed. The HUD suite passed all 557 tests. VS Code passed 229 with three skipped. Mobile passed all 529 tests and its analyzer reported no issues. The installer regression run passed 249 with 32 skipped. The focused installer run passed 18 with one skipped. These counts overlap where suites share tests.

The cloud account-management campaign ran 529 seconds through verified retirement. Independent GCP queries returned zero campaign VMs, disks, firewalls, subnets, networks, addresses, forwarding rules, routers and routes, and zero campaign OS Login keys. Combined with the first 537-second campaign, the conservative allocation for both was USD 0.52218 against the approved USD 2 ceiling. Actual charges await provider billing. All ten local HA processes, their 31 recorded listener ports, the dedicated client HTTPS frontend and the campaign simulator were also verified absent.

## Requirement coverage

| Requirement | Acceptance evidence |
| --- | --- |
| FR01 · Border-only entry | Live OpenClaw and Hermes members, direct launch checks, service-manager regressions and trusted CLI refusal. |
| FR02–FR03 · Named identity and migration | Standalone login on both placements, original-owner claim, stable subjects, equal display names and independent histories. |
| FR04 · Session boundaries | Cookie and origin binding, CSRF, targeted revocation, final response authorization and cross-node rejection. |
| FR05–FR06 · Emergency recovery | OS-isolated recovery on both placements, custodian rotation, grant redemption across a majority, actual expiry and audit delivery. |
| FR07 · Client authority | HUD, VS Code and Mobile use the same protected session contract. A session belongs to the issuing Border and selected principal. |
| FR08 · Placement and outages | Standalone GCP and on-prem, a three-voter on-prem HA group, minority and majority loss, restoration and the separate R14 heartbeat qualification. |
| FR09 · Client administration | Live Chrome and native editor account management, Mobile account controls and server-side administrator, operator and custody tests. |

## Evidence

The [receipt index](acceptance-20261129.json) records SHA-256 digests of the private originals. It contains no login credentials, cookies, operator keys or private network configuration. See the [operator procedure](quickstart.md), [account and recovery contract](contracts/login.md), [verification loops](checklists/ralph.md) and the [R14 independent outage proof](../201-enterprise-border-authority/verification.md). Package publication and coordinated 2.0 release are separate owner decisions.
