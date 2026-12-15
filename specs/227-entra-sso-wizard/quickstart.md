# Quickstart: set up Microsoft Entra ID sign-in with the HUD wizard

You need a protected Border with named accounts and a local identity administrator. You also need an Entra user who can register applications, or an existing app registration. You do not need a Global Administrator. The wizard asks for no admin-consent permission.

## 0. One time only: enable the sign-in routes

If the Border has never had SSO, open **Administration → Single sign-on** and choose **Enable sign-in routes**. Then run the printed commands on the Border host:

```bash
python3 scripts/enterprise-setup.py hud-config --home <border home>
# restart the protected HUD
```

An HA group without SSO must run `scripts/enterprise-setup.py add-provider` on each Border first, because its SSO file needs the group's cohort file.

## 1. Start a draft

Choose **New Entra draft** and pick a provider ID (for example `entra`) and a button label. To edit a Border that was configured by hand, choose **Load active configuration** instead.

## 2. Prepare or import

- **New registration**: copy the **callback** and **sign-out return** URLs into **Authentication → Web → Redirect URIs**. Download the manifest fragment and merge `appRoles`, `groupMembershipClaims`, `optionalClaims` and `requiredResourceAccess` into the app's manifest. The permissions table says what each permission is for. None needs admin consent.
- **Existing registration**: download the manifest from **App registrations → Manifest** and upload it with **Import manifest**. The wizard fills in the client ID and checks the redirect URIs, app roles and claims.
- **Another Border**: upload a NetClaw export with **Import NetClaw export**.

Enter the **tenant ID** (Directory ID, a GUID). It is never inside a manifest.

## 3. Credential

- **Recommended**: **Generate certificate**. Download the `.pem` and upload it under **Certificates & secrets → Certificates**. Compare the SHA-1 thumbprint with the one Entra shows.
- Or paste a **client secret** once. It is stored as a 0600 file and never shown again.

## 4. Map groups and app roles

Pick an admission mode:

- **Tenant**: any user of the tenant can sign in.
- **Mapped**: only listed groups, or only listed app roles.
- **Prelinked**: only identities an administrator linked.

For each group (object ID) or app role (value), optionally choose an R17 resource role. Copy the suggested bindings into **Named access → Policy bindings** and review them there. SSO never makes anyone an identity administrator.

## 5. Validate and test

Choose **Validate**. Fix every failed check. Warnings are allowed. Then choose **Test sign-in** and sign in with a test account. You return to a static page. Go back to the HUD to see the result: what was verified, whether the account was admitted, and which mapped groups and roles it holds. The test creates no NetClaw session and suspends no account.

## 6. Activate, or roll back

**Activate** is enabled only after a successful test of the current draft. The previous SSO file is saved, the new file is written atomically, and the provider is swapped in place. Existing sessions keep their spec 205 limits. **Roll back** restores the previous file.

If the HUD is unreachable, restore the backup on the host and restart:

```bash
ls <border home>/netclaw-hud/sso/wizard/history/
cp <border home>/netclaw-hud/sso/wizard/history/<entry>.json <sso.configFile>   # keep mode 0600
```

Local password sign-in and custodian recovery (`scripts/protected-owner.py`) do not depend on the wizard.

## 7. Export

**Export** downloads a non-secret JSON file for backup or for another Border. Import it there, add a credential (generate a new certificate per Border and upload it to the same app), test, and activate.

## Offline check

```bash
cd ui/netclaw-visual
node --test src/hud-server/sso-entra-manifest.test.js src/hud-server/sso-wizard.test.js src/dashboard/sso-wizard-ui.test.js
```
