# Research: spec 227 guided Entra ID SSO setup

Date: 2026-12-15. Microsoft facts were read from learn.microsoft.com on this date. Sources are listed at the end, numbered [S1]–[S12].

## R1. What spec 205 already provides (reused, not changed in substance)

- `sso-providers.js` `createSsoProvider()` has an `entra` kind. It pins the issuer `https://login.microsoftonline.com/<tenant-guid>/v2.0` and checks the signed `tid`. It verifies the ID token against the tenant JWKS. Credentials are `clientSecretFile`, or `privateKeyFile` + `certificateFile` (PS256 client assertion with an `x5t#S256` header). For group overage, it calls the delegated Graph `/me/checkMemberGroups` in batches of 20.
- The policy (`allow`) keys for `entra` are `tenants`, `groups`, `roles` and `subjects`, or `prelinked: true` with `jit: false`. **Every configured key must pass; within a list, any entry matches.** So `{groups, roles}` means group AND role. This is why the wizard refuses mixed mapped admission.
- `resourceEntitlements` (groups/roles, at most 32 IDs) is how verified group and app-role evidence reaches the Border. There, `resource_policy.py` matches R17 bindings whose subject is `{issuer, client, kind: 'group'|'role', id}`. The R17 roles are Viewer {read, diagnose}, Engineer {read, diagnose, prepare, execute}, Approver {approve}, Auditor {audit}, and Administrator (all seven actions).
- `sso-store.js` `readSsoConfig()` reads the SSO file once at startup. Providers are a `Map` that `mountSso` and `ssoCanonicalRoute` read by reference. Replacing entries in that same `Map` therefore changes the live provider set without a restart. It also keeps the grant store, the login origin and the grant key.
- `scripts/enterprise-setup.py` writes `<home>/netclaw-hud/sso.json` and keeps secrets as 0600 files under `<home>/netclaw-hud/sso/`. Its `hud-config` step adds `sso.configFile` when `sso.json` exists. The wizard uses the same locations.
- `mountSso` grant rows carry a `policyKey`. A changed provider policy makes an in-flight grant fail closed. Activation relies on that.

## R2. Entra app manifest: Microsoft Graph format (current)

- `appId` is the application (client) ID used in protocols. `id` is the object ID, which is read-only and not used in protocols [S1][S3].
- `signInAudience` is one of `AzureADMyOrg` (default), `AzureADMultipleOrgs`, `AzureADandPersonalMicrosoftAccount` or `PersonalMicrosoftAccount` [S1][S3].
- `web` has `homePageUrl`, `implicitGrantSettings{enableIdTokenIssuance, enableAccessTokenIssuance}`, `logoutUrl` and `redirectUris` (a string array) [S1][S4]. `webApplication` v1.0 has no `redirectUriSettings` [S4]. `spa.redirectUris` and `publicClient.redirectUris` are separate string arrays [S1].
- `appRoles[]` items are `{allowedMemberTypes, description, displayName, id, isEnabled, value}` [S1]. `value` must not exceed 120 characters. It allows only `0-9 A-Z a-z` and listed ASCII punctuation, never a space, and may not begin with `.`. `id` is a GUID unique within the collection. `origin` is read-only and must not be sent in POST or PATCH, so the import drops it [S5].
- `groupMembershipClaims` is `None`, `SecurityGroup` (security groups and Entra roles), `ApplicationGroup` (only groups assigned to the app), `DirectoryRole` or `All` [S1][S6].
- `optionalClaims` has `idToken`, `accessToken` and `saml2Token` arrays of `{name, source, essential, additionalProperties}`. A null `source` means a predefined claim [S6].
- `keyCredentials[]` has `customKeyIdentifier, displayName, endDateTime, key, keyId, startDateTime, type, usage`. `key` is returned only with `$select` on a single object, otherwise `null`. `customKeyIdentifier` defaults to the certificate thumbprint [S7]. The manifest example shows `value: null` [S1]. The import accepts either name and discards the blob.
- `passwordCredentials[]` appear with `hint` and `secretText: null` [S1]. A non-null `secretText` is a secret and refuses the import.
- `requiredResourceAccess` is `[{resourceAppId, resourceAccess:[{id, type:"Scope"}]}]` [S1][S3].
- **No tenant ID** appears in either format. `publisherDomain` is read-only (`<tenant>.onmicrosoft.com`) [S1][S3]. The wizard asks for the tenant GUID.

## R3. Legacy Azure AD Graph format

- Renames into the Microsoft Graph format: `replyUrlsWithType` → `redirectUris` under `web`, `spa` and `publicClient`; `logoutUrl` → `web.logoutUrl`; `oauth2AllowImplicitFlow` → `web.implicitGrantSettings.enableAccessTokenIssuance`; `oauth2AllowIdTokenImplicitFlow` → `enableIdTokenIssuance`; `name` → `displayName`; `signInUrl` → `web.homePageUrl`; `allowPublicClient` → `isFallbackPublicClient`; `accessTokenAcceptedVersion` → `api.requestedAccessTokenVersion`; `oauth2Permissions` → `api.oauth2PermissionScopes`. Other attributes stay the same [S2].
- Detection: `replyUrlsWithType` means the AAD Graph format, and `implicitGrantSettings` means the Microsoft Graph format [S2].
- `replyUrlsWithType` items are `{url, type}` with `type` in `Web`, `InstalledClient` or `Spa` [S8]. Legacy `keyCredentials` use `startDateTime`/`endDateTime` and `value` [S8].
- Timeline: from 7 January 2025 the portal no longer lets you view, save, upload or download the AAD Graph manifest. Apps registered with a personal Microsoft account still show it "until further notice" [S2]. Older saved files and MSA apps are the reason legacy import is kept.

## R4. Tokens, claims and permissions

- Above 200 groups in a JWT, the `groups` claim is left out. The token carries `_claim_names: {"groups": "src1"}` with `_claim_sources`, or `hasgroups: true` [S9]. Spec 205 already handles both by calling `checkMemberGroups`.
- `roles` is a string array of assigned app roles. `tid` is the tenant GUID, and personal accounts carry `9188040d-6c67-4c5b-b112-36a304b66dad` [S9].
- `POST /me/checkMemberGroups` needs at least delegated `User.Read` (work or school accounts only), with up to 20 groups per request [S10]. Personal accounts and application permissions are not supported [S10].
- Delegated Microsoft Graph permission IDs [S11], none needing admin consent: `openid` `37f7f235-527c-4136-accd-4a02d197296e`, `profile` `14dad69e-099b-42c9-810b-d002981feec1`, `User.Read` `e1fe6dd8-ba31-4d61-89e7-88639da4683d`. The Microsoft Graph resource appId is `00000003-0000-0000-c000-000000000000` [S11]. A v2.0 ID token does not need `User.Read` [S11].
- `end_session_endpoint` `post_logout_redirect_uri` is recommended. "This URL must match one of the redirect URIs registered for your application in the app registration portal" [S12]. So `/auth/sso/signed-out` is registered as a Web redirect URI.
- `web.logoutUrl` is used for front-channel, back-channel or SAML sign-out [S1]. NetClaw serves none of these for Entra: Entra sends no back-channel logout to NetClaw (`docs/IDENTITY-LIFECYCLE.md`). The template leaves it unset.

## R5. Decisions

| # | Decision | Reason |
|---|---|---|
| D1 | One admin route `POST /api/hud/sso/wizard`, action-dispatched, under the protected-operations router | Gets the existing origin, installation, cluster and JSON checks. One route keeps the ingress allow-list small. |
| D2 | Draft file per Border, revisioned | No new datastore. The HA authority is not used for draft data that is not identity state. |
| D3 | Border-generated certificate as the recommended credential; secret write-only; no browser-supplied paths | The private key never crosses the network. File paths from a browser would let an administrator session read arbitrary Border files. |
| D4 | Mixed group+role mapped admission refused | spec 205 AND semantics (R1). |
| D5 | R17 bindings suggested, not written | The issue says do not replace the authorization model. The existing policy editor already reviews and replaces revisions. |
| D6 | Fixed app-role GUIDs | Re-applying the template does not create duplicates (ids must be unique, R2). |
| D7 | `SecurityGroup` default | `ApplicationGroup` depends on group assignment to the enterprise app, which needs licensing the wizard cannot check. It is still accepted on import. |
| D8 | Test sign-in reuses the real callback with a staged provider | It proves the exact redirect registration and the full spec 205 exchange. No second URI is registered. |
| D9 | Hot swap by replacing entries in the existing provider `Map` | Atomic from the event loop. Grant store and keys are kept. The grant `policyKey` fails in-flight grants closed (R1). |
| D10 | First-time enable writes a base file and needs one restart | Mounting sign-in routes at runtime would duplicate the startup checks in `protected-server.js`. |
| D11 | Diagnostics by stage code, not upstream bodies | Upstream bodies can echo codes and identifiers. A fixed stage code plus a fixed hint cannot leak a secret. |

## R6. Not live-validated

There was no Entra tenant in this task. All behavior is exercised against an in-process fake of discovery, token and JWKS. It sits behind the adapter's existing `request` test seam and signs real RS256 ID tokens. The real HTTPS client (`readJson`) is unchanged and already covered by the spec 205 tests. A first tenant run should follow quickstart.md and record the result in verification.md.

## Sources

- [S1] https://learn.microsoft.com/en-us/entra/identity-platform/reference-microsoft-graph-app-manifest
- [S2] https://learn.microsoft.com/en-us/entra/identity-platform/azure-active-directory-graph-app-manifest-deprecation
- [S3] https://learn.microsoft.com/en-us/graph/api/resources/application?view=graph-rest-1.0
- [S4] https://learn.microsoft.com/en-us/graph/api/resources/webapplication?view=graph-rest-1.0
- [S5] https://learn.microsoft.com/en-us/graph/api/resources/approle?view=graph-rest-1.0
- [S6] https://learn.microsoft.com/en-us/entra/identity-platform/optional-claims
- [S7] https://learn.microsoft.com/en-us/graph/api/resources/keycredential?view=graph-rest-1.0
- [S8] https://learn.microsoft.com/en-us/entra/identity-platform/reference-app-manifest
- [S9] https://learn.microsoft.com/en-us/entra/identity-platform/id-token-claims-reference
- [S10] https://learn.microsoft.com/en-us/graph/api/directoryobject-checkmembergroups?view=graph-rest-1.0
- [S11] https://learn.microsoft.com/en-us/graph/permissions-reference
- [S12] https://learn.microsoft.com/en-us/entra/identity-platform/v2-protocols-oidc
