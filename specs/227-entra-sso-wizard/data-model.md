# Data model: spec 227

All files live under `<border home>/netclaw-hud/sso/` (directory 0700, files 0600, owned by the Border service account, no symlinks).

## Wizard draft (`wizard/draft.json`)

| Field | Type | Notes |
|---|---|---|
| `schemaVersion` | 1 | |
| `revision` | integer | Incremented on every change. A request with another value gets 409 `draft_revision_changed`. |
| `providerId` | string | `^[a-z][a-z0-9_-]{0,31}$` (spec 205 rule) |
| `label` | string | 1–80 characters, no control characters |
| `source` | `new` \| `manifest` \| `export` \| `active` | Where the draft started |
| `tenantId` | GUID \| null | Asked for. Never extracted from a manifest. |
| `clientId` | GUID \| null | From `appId`, an export, or typed |
| `manifest` | Imported manifest record \| null | See below |
| `credential` | Credential reference \| null | See below |
| `admission` | `{mode, jit}` | `mode` is `tenant`, `mapped` or `prelinked`. `prelinked` forces `jit: false`. |
| `mappings` | Mapping[] | At most 32 |
| `validation` | Validation report \| null | |
| `test` | Test result \| null | |

The **config digest** is the SHA-256 of the canonical JSON of the login origin, `providerId`, `label`, `tenantId`, `clientId`, the credential reference and thumbprint, `admission` and `mappings`. The validation digest also covers the imported manifest record. A test result counts only while its digest equals the current config digest.

## Imported manifest record (no secrets, no key blobs)

`format` (`microsoft-graph` | `aad-graph`), `appId`, `displayName`, `signInAudience`, `webRedirectUris[]`, `otherRedirectUris[{platform, url}]`, `logoutUrl`, `appRoles[{id, value, displayName, isEnabled, allowedMemberTypes}]`, `groupMembershipClaims`, `idTokenOptionalClaims[]` (names), `graphDelegatedScopes[]` (permission IDs on Microsoft Graph), `keyCredentials[{keyId, displayName, type, usage, startDateTime, endDateTime, customKeyIdentifier}]`, `passwordCredentials[{keyId, displayName, endDateTime}]`, `warnings[]`.

## Credential reference

| `method` | Fields | Notes |
|---|---|---|
| `certificate` | `keyFile`, `certificateFile`, `sha1`, `sha256`, `notAfter`, `subject`, `origin` (`generated` \| `active`) | Generated under `wizard/` as `draft-<random>.key.pem` and `.cert.pem` |
| `secret` | `secretFile`, `origin` (`entered` \| `active`) | Written once and never returned |

File paths are server-side only. The public projection shows the method, origin, readiness and certificate metadata.

## Mapping

`{kind: 'group'|'role', id, label, admit: boolean, resourceRole: null|'Viewer'|'Engineer'|'Approver'|'Auditor'|'Administrator'}`. A `group` ID is a GUID. A `role` ID is an app-role value (at most 120 characters, no spaces, not starting with `.`). IDs are unique per kind.

Derived spec 205 row fields:

- `allow`: `tenant` → `{tenants:[tenantId]}`; `mapped` → `{tenants:[tenantId], groups|roles:[admitted IDs]}` (one kind only); `prelinked` → `{prelinked:true}` with `jit:false`.
- `resourceEntitlements`: `{groups:[every mapped group], roles:[every mapped role]}` (non-empty keys only).
- R17 binding suggestion per mapping with a `resourceRole`: `{subject:{issuer, client:clientId, kind, id}, role, actions, scope:{other:'*'}, effect:'allow', from_ms, until_ms}`, with a 365-day window.

## Validation report

`{digest, at_ms, ok, checks:[{id, status:'pass'|'warn'|'fail'|'not_checked', message, fix?}]}`. `ok` means no `fail`. Check IDs: `tenant`, `client_id`, `credential`, `provider_config`, `discovery`, `redirect_uri`, `signout_uri`, `logout_url`, `sign_in_audience`, `claims`, `permissions`, `mappings`.

## Test result

`{digest, at_ms, ok, stage?, code?, hint?, observed?:{displayName, subjectDigest, tenantMatched, admitted, account, roles:[{id, present}], groups:[{id, present}], resourceRoles[]}}`. `subjectDigest` is the first 12 hex characters of SHA-256(subject). No token, code or raw subject is stored. Valid for 24 hours.

## Activation history entry (`wizard/history/<stamp>-<providerId>.json`)

The entry file is the exact previous SSO file, byte for byte (0600). Its name gives the time and the provider that was activated. The list is read from the directory. At most 10 are kept, and the oldest is removed first. A Border with no previous SSO file records no entry.

## NetClaw export document

```json
{"format":"netclaw-entra-sso","schemaVersion":1,"exportedAt":"2026-12-15T00:00:00Z",
 "provider":{"id":"entra","label":"Microsoft","tenantId":"<guid>","clientId":"<guid>"},
 "loginOrigin":"https://border.example.com",
 "credential":{"method":"certificate","certificate":{"sha1":"…","sha256":"…","notAfter":"…"}},
 "admission":{"mode":"mapped","jit":true},
 "mappings":[{"kind":"role","id":"NetClaw.Engineer","label":"Engineers","admit":true,"resourceRole":"Engineer"}]}
```

Exact keys only, at most 64 KiB. It contains no file path, secret, key or token.
