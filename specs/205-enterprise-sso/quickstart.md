# Configure enterprise sign-in on a Border

Use an existing protected HTTPS Border with named accounts and an enrolled recovery custodian. The callback belongs to the Border. A Risk member has no NetClaw human login. Existing named account setup and custodian commands are in the [R15a operator guide](../202-border-local-login/quickstart.md).

1. Pick the HTTPS origin users can reach. On a standalone Border, use its existing origin. For an HA group, route the shared login origin through the trusted TLS proxy to eligible Borders and retain each Border's existing origin. Preserve the configured Host on the loopback upstream. Forwarded host headers have no authority.
2. Register a confidential web application with each provider. Register the exact redirect `https://<login-host>/auth/sso/callback/<provider-id>`. For a provider with signed back-channel logout, register `https://<login-host>/auth/sso/backchannel/<provider-id>`. For supported provider sign-out, register `https://<login-host>/auth/sso/signed-out` as a post-logout return. The same membership policy and application registration must be available on all participating Borders. [Provider configuration and registration](provider-design.md)
3. Create a private configuration directory owned by the Border service account (0700). Store the provider credential files and a fresh 32-byte binary grant-encryption key there (0600). An HA group's eligible Borders need the same grant key. To rotate it, allow active grants to complete or wait five minutes before replacing it across the group. Issued account sessions are held by the identity authority.
4. Create the private SSO file shown below. Set `sso.configFile` in the existing protected HUD server configuration to its absolute path. For HA also add `cohortFile` to the SSO file, pointing to this Border's private R15b SQL cohort profile for the signed group and generation. Its marker must have the matching namespace and cohort ID. Restart the selected protected HUD with that config.

```json
{
  "schemaVersion": 1,
  "loginOrigin": "https://border.example.com",
  "keyFile": "/srv/netclaw/identity/grants.key",
  "providers": [{
    "id": "company",
    "label": "Company sign-in",
    "kind": "oidc",
    "issuer": "https://id.example.com/realms/company",
    "clientId": "netclaw",
    "clientSecretFile": "/srv/netclaw/identity/company.secret",
    "allow": {"groups": ["netclaw-users"]},
    "jit": true
  }]
}
```

5. Open the HUD on the trusted Border and select its provider button. A permitted first-time user receives an operator account under its admission policy. To use an existing account or an administrator account, sign in as an authorized administrator and explicitly link the provider's issuer and immutable subject in account management. A prelinked-only personal provider uses `"allow":{"prelinked":true},"jit":false`. Names and email addresses are display information.
6. In VS Code, use the verified Border connection and start provider sign-in. Enter the displayed device code in your browser. In Mobile, pick the provider on the saved Border and complete the system-browser handoff. From the CLI run `netclaw sso login --origin HTTPS_ORIGIN --installation UUID --provider PROVIDER_ID`. An HA connection needs its accepted anchor on first use. The CLI also supports `providers`, `renew`, `status` and `logout`.
When a user switches to a different Border hostname in the same HA group, select the same provider there. The browser may reuse its existing provider sign-in and binds a fresh host-only NetClaw cookie to the same named account. Each group independently controls membership.

7. Qualify a permitted account, a rejected account, logout, account disable, renewal, and provider outage with the enrolled custodian before requiring SSO. Under SSO enforcement, a failed provider sign-in cannot create a session. An existing SSO session can run only to its current membership deadline. The custodian can restore an administrator through trusted Border management. [R15a recovery](../202-border-local-login/quickstart.md)

## First Google or Microsoft qualification

The local R16 exercise uses `https://localhost:48205`. The Google authorized redirect is `https://localhost:48205/auth/sso/callback/google`. In Google Auth Platform, choose a **Web application** and add the intended test user to the testing audience. Save the downloaded registration privately outside the source tree. A consumer Google account can test personal sign-in. A managed Workspace identity with permission to check the designated group is required for the organization-specific exercises. [Google setup](https://developers.google.com/identity/openid-connect/openid-connect)

The equivalent Microsoft Web redirect is `https://localhost:48205/auth/sso/callback/microsoft`. The Azure directory used for compute can own this registration if its policy permits the operator to register applications. Qualify its directory user first. Personal Microsoft accounts need an appropriate supported-account setting and a separately pinned consumer-tenant row. GitHub uses its own OAuth registration. Apple requires a Services ID associated with an enabled primary App ID and a registered HTTPS domain. [Microsoft setup](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-register-app) · [Apple setup](https://developer.apple.com/help/account/capabilities/configure-sign-in-with-apple-for-the-web/)
