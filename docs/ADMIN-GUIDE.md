# NetClaw 2.0 Admin guide

For a named Border and a separately running hosted model member, follow [the protected Foundry pilot](FOUNDRY-QUALIFICATION.md).

This guide is for the person who installs and runs a multi-user NetClaw: who can sign in, what each person may do, how actions are approved and audited, how long data is kept, and how to recover. People who use NetClaw should read the [User guide](USER-GUIDE.md).

Each section gives the steps and links to the detailed reference. Where 2.0 has a known limit, it says so.

## Contents

1. [Deployment shapes](#1-deployment-shapes)
2. [Install with the guided setup](#2-install-with-the-guided-setup)
3. [Identity providers](#3-identity-providers)
4. [People and accounts](#4-people-and-accounts)
5. [Resource roles and grants](#5-resource-roles-and-grants)
6. [Approvals and managed changes](#6-approvals-and-managed-changes)
7. [Named member execution](#7-named-member-execution)
8. [Audit](#8-audit)
9. [Retention](#9-retention)
10. [Break-glass recovery](#10-break-glass-recovery)
11. [High availability](#11-high-availability)
12. [Upgrade and rollback](#12-upgrade-and-rollback)
13. [Revocation: how fast access ends](#13-revocation-how-fast-access-ends)
14. [Limits in 2.0](#14-limits-in-20)

## 1. Deployment shapes

| Shape | Who it is for | Multi-user |
|---|---|---|
| **Single-user** (`install.sh`, or the [raw harness](RAW-HARNESS.md)) | One engineer on their own machine | No. 1.x behaviour; nothing in this guide applies |
| **Standalone Border** | A team on one host | Yes. Named accounts, optional SSO, roles, audit |
| **HA Border group** | Teams that need the Border to survive a host or region loss | Yes. Accounts, roles and audit belong to the group ([§11](#11-high-availability)) |
| **Cloud Borders** (GCP, Azure, AWS; multi-region; multi-cloud) | Distributed organisations | The scripted cloud guides ([GCP](NETCLAW-IN-GCP.md), [Azure](NETCLAW-IN-AZURE.md), [multi-cloud mesh](NETCLAW-MULTICLOUD-MESH.md)) still deploy **open-lab, with no sign-in**: keep those URLs private. Protected multi-user Borders on cloud topologies were qualified in the [R20A matrix](../specs/209-r20a-audit-enterprise-gaps/matrix.md), but the guided cloud tooling does not yet provision them |

The **Border** is where people sign in and where policy is decided. It runs no agent itself (it is *control-only*). **Members** are enrolled NetClaw installations that run tools against your network on the Border's instruction. Credentials for devices and integrations stay on the member that uses them, never on the Border ([integration credentials](INTEGRATION-CREDENTIALS.md)).

Access to a Border never implies administrator rights. Every person starts with no resource rights until an administrator grants them.

## 2. Install with the guided setup

```bash
./scripts/setup.sh            # choose "NetClaw 2.0: multi-user and SSO"
```

The guided setup asks for:

1. **Role.** Choose Border, member or single-user. Single-user keeps 1.x behaviour.
2. **Multi-user.**
   - It creates a private, control-only Border home (default `~/.netclaw/border`), separate from your runtime home.
   - It writes the protected HUD configuration.
   - It refuses if an open-lab (unauthenticated) configuration already exists.
3. **Identity providers.**
   - For each provider you pick, it shows the registration steps and the exact callback address to register.
   - It asks for the client ID.
   - It takes the secret, key or certificate without echoing it. The value is stored as a `0600` file under `<border home>/netclaw-hud/sso/`, and the configuration refers only to that path.
4. **First administrator.** You enter a password of at least 15 characters at a private prompt. The setup skips this if an administrator already exists.
5. **Retention.** It shows the 90-day defaults, which you can change per store ([§9](#9-retention)).
6. **Security layer.** It offers [DefenseClaw](DEFENSECLAW.md).
7. **Summary.**
   - It prints the URL to open and the callbacks to register in each provider console.
   - If you plan to enroll members, it prints the steps for that.
   - No secret is ever printed or logged.

Every step can be re-run safely. To automate the setup, use `setup.sh --enterprise --answers FILE`; the answers file refers to secrets by path only.

A **member** is enrolled from a packet that the Border administrator issues. For a member, the setup prints the `protected-enroll.py` step and records the role.

## 3. Identity providers

People can sign in with a local NetClaw password, or through one or more providers. For each provider, you register an application in its console and give NetClaw the client credential.

**Callback to register (all providers):** `https://<login-host>/auth/sso/callback/<provider-id>`
**Back-channel logout (where the provider supports it):** `https://<login-host>/auth/sso/backchannel/<provider-id>`
**Post-logout return:** `https://<login-host>/auth/sso/signed-out`

| Provider | Register in its console | Give NetClaw | Admission rules |
|---|---|---|---|
| **Microsoft Entra ID** | A Web app registration with the callback; group and app-role claims as needed. [Microsoft guide](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app) | Tenant-pinned issuer `https://login.microsoftonline.com/<tenant>/v2.0`, client ID, and either a certificate (`privateKeyFile` + `certificateFile`, preferred) or a client secret | Tenants, groups (including Graph overage), app roles, subjects |
| **Google** | A Web application OAuth client. For groups, enable the Cloud Identity API. [Google guide](https://developers.google.com/workspace/guides/create-credentials#oauth-client-id) | Client ID and client secret | Workspace domain (`hd`), Cloud Identity groups, subjects |
| **GitHub / GitHub Enterprise Server** | An OAuth App with the callback; organization approval for org and team rules. [GitHub guide](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/creating-an-oauth-app) | Client ID and client secret | Organizations and teams (numeric IDs), subjects |
| **Sign in with Apple** | A Services ID on a primary App ID with your domain and return URL. [Apple guide](https://developer.apple.com/help/account/capabilities/configure-sign-in-with-apple-for-the-web/) | Services ID, team ID, key ID and the P-256 private key | Prelinked accounts or specific subjects only |
| **Generic OIDC (Keycloak and others)** | A confidential web client with code flow and S256 | Issuer, client ID, client secret, the group claim path, and an optional private CA certificate | Groups (from the claim you name), subjects |

**How a person gets an account:**
- **JIT (`jit: true`):** a permitted first-time person gets an ordinary account automatically.
- **Prelinked (`allow: {"prelinked": true}`, `jit: false`):** only people whose provider identity an administrator has explicitly linked can sign in. Use this for personal providers such as Apple and consumer Google.

Names and email addresses are display information. They never create a link.

### Guided Microsoft Entra ID setup in the HUD

An identity administrator can set up Entra sign-in from the HUD instead of editing files. Open **Administration → Single sign-on**. The wizard keeps a draft on this Border. The running configuration does not change until you activate.

1. **Start.** Choose **New Entra draft**, or **Load** an active Entra provider to edit it. You can also import a NetClaw export from another Border. If the Border has no SSO yet, choose **Enable sign-in routes**, run the printed `scripts/enterprise-setup.py hud-config` step, and restart the HUD once.
2. **Register.** Copy the two **Web** redirect URIs: the callback and the sign-out return. Leave the front-channel logout URL empty. **Show manifest, permissions and certificate** gives you a Microsoft Graph manifest fragment to merge. It includes six NetClaw app roles with fixed IDs, group claims and the delegated permissions. No permission needs admin consent, and Microsoft Graph `User.Read` is listed only when groups are mapped.
3. **Import.** Upload the app's manifest. Both the current Microsoft Graph format and the legacy Azure AD Graph format work. The wizard fills in the client ID and checks the redirect URIs, app roles, claims and uploaded certificates. A manifest that contains a secret value is refused, and nothing is stored. Enter the **tenant ID**, which a manifest never contains.
4. **Credential.** **Generate certificate** (recommended). The private key never leaves the Border. Download the `.pem` or `.cer` and upload it under **Certificates & secrets**, then compare the SHA-1 thumbprint. Or store a client secret once. It is never shown again.
5. **Map.** Choose **Tenant**, **Mapped** (only listed groups, or only listed app roles, never both) or **Prelinked**. New people get an Operator account. SSO never makes anyone an identity administrator. Each group or app role can name an R17 role. Copy the suggested bindings into **Named access** and review them there.
6. **Validate and test.** **Validate** checks the tenant's discovery, issuer, endpoints, signing keys, credential, URLs, claims and mappings. Each failure says how to fix it. **Test sign-in** signs in a test account through the real callback. It shows what NetClaw would decide. It creates no session and suspends no account.
7. **Activate.** This is enabled only after a passing validation and a successful test of the same draft, within 24 hours. The Border saves the current SSO file, writes the new one atomically and swaps the provider in place. **Roll back** restores the saved file. From the host, copy a file from `<border home>/netclaw-hud/sso/wizard/history/` over the SSO file (mode 0600) and restart.
8. **Export.** Download the non-secret configuration for backup or for another Border in the same HA group. It holds no secret, key, token or file path. On the other Border, import it, add a credential (a new certificate per Border on the same app), test and activate.

The wizard never calls an Entra or Microsoft Graph administration API, and needs no Global Administrator. Hand-written SSO files keep working. Local password sign-in and custodian recovery do not depend on it. Each wizard action writes one HUD audit line with no secrets. It has not yet been run against a real Entra tenant ([spec 227](../specs/227-entra-sso-wizard/quickstart.md)).

**Reference:**
- [Provider configuration](../specs/205-enterprise-sso/provider-design.md)
- [SSO setup walkthrough](../specs/205-enterprise-sso/quickstart.md)
- [Guided Entra ID setup](../specs/227-entra-sso-wizard/quickstart.md)

## 4. People and accounts

You manage people from the HUD (**Manage Border accounts**), VS Code (**Manage Border accounts**) or Mobile. You can also use the host CLI `scripts/protected-owner.py --home <border-home>`.

| Task | How |
|---|---|
| Add a person | HUD account management, or `add --administrator <you> --name <login> --display-name "<Name>"`. Add `--admin` only for another identity administrator |
| Link a provider identity to an existing account | In the account's **Linked accounts** section, add the issuer and the provider's immutable subject |
| End someone's sessions now | **Revoke sessions**, or `revoke-account` |
| Stop someone signing in | **Disable**, or `disable` |
| Reset an ordinary user's password | **Reset password**. Administrators reset their own, or use recovery ([§10](#10-break-glass-recovery)) |
| Allow a linked account to also use its password | **Allow password fallback** (opt-in, audited, at most 8 hours after the person's last SSO admission). **Revoke password fallback** turns it off |

Two kinds of administration are kept separate:
- **Identity administrators** manage accounts.
- **Policy managers** manage what people may do on resources ([§5](#5-resource-roles-and-grants)).

The last administrator can never be disabled or demoted.

**Reference:** [account lifecycle](../specs/202-border-local-login/quickstart.md)

## 5. Resource roles and grants

What a person may do to network resources comes from **bindings**. Each binding records who (an account, or a provider group or role), a role, the actions, an allow or deny effect, a time window and a scope (sites, members, tools).

**Roles:**
- **Viewer:** read and diagnose.
- **Engineer:** prepare changes.
- **Approver:** approve other people's changes.
- **Auditor:** read the audit.
- **Administrator:** manage policy and delegate.

**Precedence:** a deny always wins over an allow. Absence from an incomplete directory never grants anything.

**First policy manager:** on the host, run `resource-policy seed --administrator <you> --revision 0`.

**Grant or revoke:**
- In the HUD, use **Resource access**, then **Resource assignments**. Pick the person, role, actions, scope and window, then save. The revision number advances.
- On the host: `resource-policy replace --administrator <you> --revision <n> --bindings-file <file>`.

**Delegation:**
- An administrator can delegate a narrower grant, for at most 7 days for group-based delegates.
- A delegated grant stops working as soon as its delegate loses the right to administer, and it appears in **needs review**.

**Provider groups:** a provider group or app role can be bound directly, using the issuer, client, kind and ID. The person must sign in again to pick up a membership change.

**Reference:** [R17 walkthrough](../specs/206-rbac-delegation-audit/quickstart.md) · [grant access classes](N2N-GRANT-ACCESS-CLASS.md)

## 6. Approvals and managed changes

A high-impact change runs only from a **published, frozen template**, and it needs **a different person** to approve it.
- The approver opens their own inbox and checks the before and after values, the resource, the revision, the digest and the change record. Then they approve or reject.
- The requester must still hold the permission when the change runs.
- A lost reply is followed up with the original status reference. It is never re-sent.

On Mobile, an approval is confirmed with Face ID, Touch ID or the device passcode, and the method used is recorded. In VS Code and the HUD, approvals live in the separate reviewer inbox.

**Reference:** [R17 walkthrough](../specs/206-rbac-delegation-audit/quickstart.md#establish-resource-authority)

## 7. Named member execution

[Protected OpenClaw compatibility and migration](PROTECTED-OPENCLAW.md) covers 2026.10.35 on two pinned CPU calculator images. The interactive installation can keep its customized global runtime. A named Viewer may receive a scoped IPv4 diagnostic through the native tool. The owner-only guarded model path is disabled on a named Border.

In 2.0, **a member running device tools on behalf of a signed-in person** is **on by default** wherever a qualified protected role contract allows it. The work runs under that person's identity and roles, so every grant, approval and audit record names them. It sits alongside the rest of multi-user NetClaw: sign-in, private workspaces, personal memory, team knowledge, and role decisions.

The protected launcher decides the value for each installation and writes it into the service environment:
- With no setting in the contract's `environment`, named execution is on. This applies to members, and to Borders whose profile has no access mode or uses `named-local`.
- `"NETCLAW_R17_NAMED_EXECUTION": "0"` turns it off for that installation.
- An explicit `"1"` on a profile that cannot carry named execution is refused at launch.

**Emergency off-switch:** set `"NETCLAW_R17_NAMED_EXECUTION": "0"` in the contract's `environment` and restart. No new named execution starts. Records, claims and signatures are kept, and status lookups of earlier operations still work.

## 8. Audit

Every sign-in, refusal, account change, grant, approval, operation, retention change and recovery step is recorded, with who, what, when and the outcome. Secrets are never recorded.

| Where | What you see |
|---|---|
| HUD → Administration → **Audit** | A paged, filtered table (actor, action, outcome, time) for administrators and auditors |
| Host CLI | `audit --administrator <you> [--after <seq>]`; `flush-audit` projects pending events into GAIT |
| GAIT | The append-only git trail. Sealed segments are exported before any local removal (Constitution IV) |
| Your SIEM | Splunk HEC or OTLP forwarding, and mutual-TLS notifications to a customer auditor |

**Reference:** [Retention and audit export](RETENTION.md) · [auditor notifications](../specs/202-border-local-login/quickstart.md#notify-the-customer-auditor)

## 9. Retention

The default is **90 days** for conversations, personal memory, audit and shared knowledge. You can change it per deployment:
- in the HUD: **Administration → Retention** (administrators; the change is audited);
- on the host: `scripts/retention-config.py write`.

Audit is exported, as a verified `git bundle` in a private archive, before it is pruned locally. With export turned off, nothing is pruned. NetClaw never deletes the archive; how long you keep it is your compliance decision.

**Reference:** [RETENTION.md](RETENTION.md)

## 10. Break-glass recovery

Recovery restores an administrator when every administrator password, or the identity provider, is lost. It is deliberately **host-only**. The browser could be the compromised factor, so the HUD **Recovery** screen shows status only: how many custodians are enrolled, whether a recovery window is open, and the time of the last restore.

**Before you need recovery:**
1. Enroll a custodian:
   `enroll-custodian --administrator <you> --name <custodian> --output /private/path/custodian.factor`
2. Give the factor file to the custodian through your organisation's independent secret store.
3. Rotate it with `rotate-custodian` and remove it with `revoke-custodian`.

**During an outage** (on the Border's trusted console):
1. `open-recovery --name <custodian> --factor-file <file> --scope restore-admin --reason <ticket> --output <grant>`
   The factor works once, and the grant expires after 5 minutes.
2. `restore-admin --name <admin> --grant-file <grant>`, then enter a new password.
3. The restored administrator's resource-policy rights stay suspended until `resource-policy restore`. Until then the HUD shows "No resource role". This is by design.

**Reference:** [recovery walkthrough](../specs/202-border-local-login/quickstart.md#recover-identity-administration)

## 11. High availability

**Provisioning:**
- Provision every Border in the group from the same signed manifest, with `identity_policy` set to `named-local-v1`.
- Give each Border its own trusted HTTPS hostname. Route the shared login hostname to every eligible Border, and use the same SSO registration on all of them.

**What belongs to the group:** accounts, roles, disabled state, recovery custody and audit.
- A person who moves to another Border signs in there afresh.
- A back-channel logout or a provider refusal ends the person's sessions on every Border.

**Quorum and restore:**
- Loss of quorum blocks sign-in and recovery. It never silently allows them.
- A restore into a new generation keeps identity fenced, because an older snapshot cannot prove later revocations.

**Retention in a group:** each Border keeps its own retention file. Change it with `retention-config.py` on each Border. The HUD's Retention screen refuses on a group.

**Reference:** [HA identity](../specs/202-border-local-login/quickstart.md#high-availability) · [GCP](NETCLAW-IN-GCP.md) · [Azure](NETCLAW-IN-AZURE.md) · [multi-cloud](NETCLAW-MULTICLOUD-MESH.md)

## 12. Upgrade and rollback

`scripts/netclaw-upgrade.py` upgrades a 1.x install made by the 1.12 or later installer, keeps all its data, and can roll back.

```bash
python3 scripts/netclaw-upgrade.py status          # what is installed
python3 scripts/netclaw-upgrade.py plan            # dry run: steps, stores to snapshot, any refusal
python3 scripts/netclaw-upgrade.py upgrade --yes   # snapshot, switch source, migrate, verify, finalize
python3 scripts/netclaw-upgrade.py rollback        # restore the verified snapshot and the previous source
python3 scripts/netclaw-upgrade.py resume          # continue an interrupted upgrade
```

**The snapshot:**
- It is a private, sha256-verified copy of every store, kept in `~/.local/share/netclaw/upgrade/<stamp>/`.
- The verify step compares the counts of conversations, memory, knowledge, audit and GAIT before and after. It fails on any decrease.
- Rollback never deletes anything: it sets the current home aside as `<home>.pre-rollback-<stamp>`.

**Refusals:** installs older than 1.12.0 are refused, with the intermediate step named. Upgrade to 1.12 first.

**Rehearsed:** from v1.12.0 and from 1.27.1. In both, every record was kept through the upgrade and the rollback.

See [Upgrading to 2.0](UPGRADE-2.0.md) for what changes.

## 13. Revocation: how fast access ends

| Event | Access ends |
|---|---|
| Local account disabled, or sessions revoked | Immediately |
| Provider explicitly refuses a verified person | Immediately: sessions, bound phones and password fallback |
| Provider back-channel logout | Immediately, on every Border in the group |
| Person removed from a provider group | At the next refresh. SSO sessions are bounded to 5 minutes plus 30 seconds |
| Password fallback or a bound phone on a linked account | At most 8 hours after the last SSO admission |

SCIM provisioning is not part of 2.0.

**Reference:** [IDENTITY-LIFECYCLE.md](IDENTITY-LIFECYCLE.md)

## 14. Limits in 2.0

- **Named member execution** is on by default; `NETCLAW_R17_NAMED_EXECUTION=0` turns it off per installation ([§7](#7-named-member-execution)).
- **Google groups** have no live qualification, because Google refused automated test sign-ins. Deterministic tests cover them.
- **AWS cloud cells** run without a load balancer, because the test account cannot create one. AWS cross-region is deferred; AWS spans three availability zones.
- **Workspace audit** (each person's own workspace actions) is recorded and exported, but the HUD Audit screen shows Border and identity audit only.
- **Retention in an HA group** is set per Border on the host, not from the HUD.
- **Recovery actions** are host-only by design ([§10](#10-break-glass-recovery)).
- **Mobile:** see [Mobile platform limits](MOBILE-PLATFORM-LIMITS.md). Android is declared unqualified.
- **SCIM** is not included ([§13](#13-revocation-how-fast-access-ends)).
- **Hermes:** a Hermes Border is supported, because the Border is control-only. A Hermes *member* in a multi-user deployment is limited to the diagnostic profile, which allows only the subnet calculator tool. Use OpenClaw members for named execution ([evidence](../specs/210-r20b-closure-2-0/evidence/runtimes.md)).
- The **raw harness** is single-user only ([RAW-HARNESS.md](RAW-HARNESS.md)).
