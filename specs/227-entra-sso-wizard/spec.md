# Feature Specification: Guided Microsoft Entra ID SSO setup with configuration import and export

**Feature Branch**: `227-entra-sso-wizard`
**Created**: 2026-12-15
**Status**: Implemented (pending maintainer review). Not live-validated against a real Entra tenant (see verification.md).
**Input**: GitHub issue #446, "Enterprise SSO: Guided Microsoft Entra ID setup with configuration import and export". Add a guided Entra ID setup to the HUD. Reuse the native OIDC implementation from spec 205. Prepare and export what the Entra administrator needs. Import an existing app manifest. Map Entra groups and app roles to the existing NetClaw roles. Validate everything, including a real test sign-in, before activation. Export and re-import the non-secret configuration.

## Scope

In scope: one HUD wizard for the existing `entra` provider kind (spec 205), a Border-side draft, validation, a test sign-in, atomic activation with rollback, and non-secret export and import.

Out of scope (from the issue): SAML, new protocols, automated tenant administration, and any change to the authorization model. The wizard never calls Microsoft Graph as an administrator. It never creates or changes an Entra application, service principal, user or group.

## Clarifications

### Session 2026-12-15

Decisions made for this spec. Each has a reason in research.md.

- Q: Where does the wizard live? -> A: In the HUD **Administration** panel, as a new **Single sign-on** screen. Only an identity administrator (the `owner` role) sees it. Every call goes to one route, `POST /api/hud/sso/wizard`. The route needs the administrator's session and its CSRF token, like the existing link route.
- Q: Where is the draft kept? -> A: On this Border, at `<border home>/netclaw-hud/sso/wizard/draft.json` (directory 0700, file 0600). There is one draft per Border. A draft holds no secret. Each change carries the draft revision, and a stale revision is refused with 409.
- Q: How is the credential supplied? -> A: There are two choices. (1) **Recommended.** The Border makes an RSA 3072 key and a self-signed certificate valid for one year. The private key never leaves the Border. The HUD offers only the public certificate for upload to Entra. (2) The administrator types a client secret once. The Border writes it to a 0600 file and never returns it, not even as a hint. The browser can never name a file path on the Border.
- Q: What about Borders that were configured by hand? -> A: **Load active configuration** copies the running Entra row into a draft. It keeps the row's existing credential file references on the server side. Nothing changes until a new activation. Hand-written configuration files keep working unchanged.
- Q: Which manifest formats are accepted? -> A: Both the Microsoft Graph format (current) and the legacy Azure AD Graph format. The format is detected from its markers. A file with both markers, or with neither marker and no `appId`, is refused.
- Q: How strict is import? -> A: The limit is 64 KiB of UTF-8 JSON. A leading BOM is removed. Duplicate keys, more than 64 levels of nesting, and non-object roots are refused. A secret value anywhere in the file refuses the whole import: a non-null `secretText`, or a non-empty string under a key such as `password`, `secret`, `privateKey`, `access_token`, `refresh_token` or `id_token`. The error names the JSON path, never the value. Certificate `key`/`value` blobs are public, but they are dropped and never stored.
- Q: Where does the tenant ID come from? -> A: Neither manifest format carries it. The wizard asks for it as a GUID. It can also come from a NetClaw export. The consumer tenant `9188040d-…` is accepted only with prelinked or subject-only admission (spec 205 rule).
- Q: How are groups and roles mapped? -> A: Admission has three modes. **Tenant** admits any user of the tenant. **Mapped** admits only listed groups or listed app roles. **Prelinked** admits only identities an administrator has linked. Mapped admission uses one kind only, groups or app roles. The spec 205 policy requires every configured restriction to pass, so a mix would mean "group AND role", which surprises people. The wizard refuses a mix and explains why. JIT creates ordinary **Operator** accounts only. SSO never grants the identity administrator role. That still needs an explicit link by an administrator.
- Q: How are resource permissions mapped? -> A: Each mapped group or app role can name one existing R17 resource role: Viewer, Engineer, Approver, Auditor or Administrator. The wizard puts these IDs in the provider's `resourceEntitlements`. It also produces R17 binding rows with all-resource scope. The administrator reviews and applies them in the existing **Named access** policy editor. The wizard never writes the R17 policy itself. The authorization model does not change.
- Q: Which app roles does the template carry? -> A: Six fixed roles with fixed GUIDs, so that re-applying the template never duplicates them: `NetClaw.SignIn`, `NetClaw.Viewer`, `NetClaw.Engineer`, `NetClaw.Approver`, `NetClaw.Auditor`, `NetClaw.Administrator`. The Administrator app role maps to the R17 resource Administrator. It does not make anyone an identity administrator.
- Q: Which claims and permissions? -> A: The default `groupMembershipClaims` is `SecurityGroup`, plus the `groups` optional claim in the ID token. When groups are mapped, the only API permission is the delegated Microsoft Graph `User.Read`. It needs no admin consent, and the existing `checkMemberGroups` overage lookup uses it. `openid` and `profile` are OIDC scopes. The wizard adds no application permission and no admin-consent permission.
- Q: Logout URLs? -> A: The wizard generates the callback `https://<login-host>/auth/sso/callback/<id>` and the post-logout return `https://<login-host>/auth/sso/signed-out`. Both are registered as **Web** redirect URIs. Entra requires a post-logout return to match a registered redirect URI. NetClaw has no front-channel logout endpoint, so the template leaves `logoutUrl` empty. A manifest with a foreign `logoutUrl` gets a warning.
- Q: What does the test sign-in prove? -> A: It uses the real callback URL, the staged provider and the administrator's own browser. It runs the full spec 205 exchange: discovery, token, ID-token signature, tenant, admission and entitlement evidence. It then records the outcome for the current draft. It never issues a NetClaw session, and a refusal never suspends a linked account. A result is valid for 24 hours and only for the exact draft it tested.
- Q: How does activation work? -> A: Activation runs only when every check passes (warnings allowed) and a matching test sign-in succeeded. The Border copies the staged credential under a new file name. It builds the complete new SSO file and validates it with the same parser used at startup. It saves the previous file to `wizard/history/` (0600, last 10 kept), then replaces the file atomically (write, fsync, rename). Finally it swaps the running provider set in place. Until that moment, the old configuration stays active. Other providers are unchanged. In-flight sign-ins for the replaced provider fail closed. **Roll back** restores the newest history entry the same way.
- Q: What if the Border has no SSO yet? -> A: The wizard can prepare, import, map and run static checks. It cannot run a test sign-in, because the sign-in routes are not mounted. **Enable sign-in routes** writes a base `<border home>/netclaw-hud/sso.json` with no providers and a fresh grant key. The operator then re-runs `scripts/enterprise-setup.py hud-config` and restarts the HUD once. This is a one-time step. An HA group without SSO is refused here, because it needs a cohort file that only the operator can name.
- Q: HA groups? -> A: Activation changes only this Border. To configure another Border in the same group, export the configuration, import it there, add a credential, test, and activate. The grant key and the login origin come from each Border's existing file.
- Q: What is audited? -> A: Each wizard action writes one HUD structured audit line, with no secrets: import, credential, validate, test start and result, activate, rollback and export.
- Q: Live validation? -> A: None. There was no tenant access in this task. All results are offline. An in-process fake of the Entra discovery, token and JWKS endpoints sits behind the spec 205 adapter's request seam, and it signs real RS256 ID tokens.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Prepare a new Entra registration (Priority: P1)

An identity administrator opens **Single sign-on** and picks a provider ID. The HUD shows the exact redirect and sign-out URLs, the app manifest fragment, the required permissions with their purpose, and the certificate to upload. Each value can be copied or downloaded.

**Independent Test**: `prepare` returns the URLs built from the login origin, a Microsoft Graph manifest fragment with six app roles, group claims and `User.Read`, and no secret. After `credential` with `generate`, it returns a PEM certificate and its SHA-1 and SHA-256 thumbprints.

**Acceptance Scenarios**:

1. **Given** login origin `https://border.example.com` and ID `entra`, **Then** the callback is `https://border.example.com/auth/sso/callback/entra` and the sign-out return is `https://border.example.com/auth/sso/signed-out`.
2. **Given** no group mapping, **Then** the permissions list holds only `openid` and `profile`.
3. **Given** a generated certificate, **Then** the private key file is 0600 and is never in any response.

### User Story 2 - Import an existing Entra application (Priority: P1)

The administrator pastes or uploads the app manifest. The wizard extracts the client ID, redirect URIs, app roles, claims and certificate metadata. It asks only for the tenant ID and a credential.

**Independent Test**: `import_manifest` on a Microsoft Graph manifest and on a legacy manifest yields the same extracted record. A manifest with a `secretText` value is refused, and the value is not echoed.

**Acceptance Scenarios**:

1. **Given** a Graph manifest with `web.redirectUris` and an SPA redirect, **Then** only Web URIs count for the callback check, and the SPA one gets a warning.
2. **Given** a legacy manifest with `replyUrlsWithType`, **Then** only `type: "Web"` URLs count.
3. **Given** a 70 KiB file, duplicate keys or a non-object root, **Then** it is refused with a precise code.

### User Story 3 - Map groups and app roles (Priority: P1)

The administrator chooses an admission mode and maps groups or app roles to existing NetClaw roles.

**Independent Test**: `set_mapping` produces the spec 205 `allow` and `resourceEntitlements` and R17 binding suggestions. A mapped admission that mixes groups and roles is refused.

### User Story 4 - Validate and test before activation (Priority: P1)

The wizard checks the tenant discovery, issuer, endpoints, credential, redirect and sign-out URLs, claims and mappings. The administrator then runs a test sign-in and sees what NetClaw would decide.

**Independent Test**: against an in-process fake of Entra (behind the adapter's request seam), `validate` passes. The test sign-in through the real callback route records success and the mapped roles present. No session is issued, and the active provider is untouched.

**Acceptance Scenarios**:

1. **Given** a wrong tenant, **Then** discovery fails with an actionable message.
2. **Given** an issuer mismatch, **Then** the check fails and names the expected issuer.
3. **Given** a refused test account, **Then** the result says the account was verified but not admitted. No account is suspended.
4. **Given** any draft edit after a test, **Then** the test result no longer counts.

### User Story 5 - Activate and roll back (Priority: P1)

**Independent Test**: activation replaces the SSO file atomically, keeps other providers, and swaps the running provider. Roll back restores the previous file and provider. Activation without a matching successful test is refused, and the old configuration stays active.

### User Story 6 - Export and re-import for backup and other Borders (Priority: P2)

**Independent Test**: `export` returns a `netclaw-entra-sso` document with no file path, secret, key or token. `import_export` on a second Border restores the draft and asks only for a credential.

### Edge Cases

- The manifest has `signInAudience` for multiple tenants or personal accounts: warning. NetClaw pins one tenant per row.
- An app role in a mapping is missing from the manifest, or is disabled: the claim check fails.
- Group claims are `None` but groups are mapped: the claim check fails and names `groupMembershipClaims`.
- `openssl` is missing: certificate generation fails with `openssl_unavailable`. A client secret still works.
- The certificate expires within 30 days: warning. It has already expired: failure.
- Discovery is unreachable: the check reports that the Entra endpoints could not be reached, and nothing is activated.
- A test sign-in is started on a Border without sign-in routes: refused with `sso_routes_not_enabled` and the one-time enable step.
- A concurrent edit from another administrator tab: 409 `draft_revision_changed`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The HUD MUST offer the wizard only to identity administrators. The server MUST require an `owner` session and CSRF for every wizard action.
- **FR-002**: The wizard MUST generate the callback and sign-out URLs from the configured login origin. It MUST generate a Microsoft Graph format manifest fragment with NetClaw app roles, group claims, the ID-token `groups` optional claim and delegated permissions. Each item MUST be copyable and downloadable.
- **FR-003**: The wizard MUST list each required permission with its type, admin-consent need and purpose. It MUST NOT require any application permission or admin-consent permission.
- **FR-004**: The Border MUST be able to generate a certificate credential whose private key never leaves the Border, and MUST export only the public certificate and thumbprints. A client secret MUST be write-only.
- **FR-005**: Import MUST accept Microsoft Graph and legacy Azure AD Graph manifests. It MUST extract the client ID, redirect URIs, sign-out URL, app roles, group claims, optional claims and certificate metadata. It MUST refuse oversized, non-JSON, duplicate-key and secret-bearing input without echoing any value.
- **FR-006**: The wizard MUST ask only for what it cannot extract (tenant ID, credential, mappings).
- **FR-007**: Mapping MUST target only the existing account roles (JIT Operator) and the existing R17 resource roles. The wizard MUST NOT write the R17 policy, and MUST NOT grant the identity administrator role.
- **FR-008**: Validation MUST check the tenant-specific discovery, issuer, endpoint origins, token authentication method, signing keys, credential, redirect and sign-out registration, claims and mappings. It MUST return an actionable message for each failure.
- **FR-009**: A test sign-in through the real callback MUST be required before activation. It MUST NOT issue a session, MUST NOT suspend accounts, and MUST be bound to the exact draft.
- **FR-010**: Activation MUST be atomic. It MUST keep the previous configuration active until the new one is written and loaded, keep a backup, and support rollback.
- **FR-011**: Export MUST contain only non-secret configuration. Import of an export MUST restore the draft on another Border.
- **FR-012**: No private key, client secret, access, refresh or ID token, or authorization code may appear in any response, export, log, audit line or diagnostic.
- **FR-013**: Existing hand-written SSO configurations and local administrator recovery MUST keep working unchanged.
- **FR-014**: The wizard MUST NOT call any Entra or Microsoft Graph administrative API.

### Key Entities

See data-model.md: Wizard draft, Imported manifest record, Credential reference, Mapping, Validation report, Test result, Activation history entry, NetClaw export document.

## Success Criteria *(mandatory)*

- **SC-001**: The HUD unit suite passes, including new wizard tests, with exit code 0 (`npm test` in `ui/netclaw-visual`).
- **SC-002**: Activation without a matching test leaves the active SSO file byte-for-byte unchanged (tested).
- **SC-003**: No test response, export or audit line contains the secret, private key or token values used in the tests (tested by scanning).
- **SC-004**: verification.md labels the feature "not live-validated against a real Entra tenant".

## Assumptions

- The Border already has named accounts, and an identity administrator can sign in with a local password. Recovery stays on the host CLI.
- `openssl` is on the Border host for certificate generation. The existing spec 205 tests already rely on it.
- Entra accepts `.pem`, `.cer` and `.crt` certificate uploads under **Certificates & secrets**.
