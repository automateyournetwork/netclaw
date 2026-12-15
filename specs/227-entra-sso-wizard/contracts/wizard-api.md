# Contract: `POST /api/hud/sso/wizard`

Served only by a protected named Border (not open-lab, not ordinary federation). The protected-operations checks apply: the `X-NetClaw-Installation` header pins the installation (plus the cluster headers in HA), `Origin` must be the HUD origin, and the body must be strict JSON of at most 72 KiB. The caller needs a current session whose principal has the `owner` role, plus a matching `X-NetClaw-CSRF`. Otherwise the reply is 401, 403 `csrf_refused` or 403 `administrator_required`.

The body is `{"action": "<name>", ...}`. Unknown keys are refused with 400 `invalid_wizard_request`. Every mutating action needs `revision`, which must equal the current draft revision. A mismatch returns 409 `draft_revision_changed`.

| Action | Body | Result |
|---|---|---|
| `status` | `{}` | `{state}` (see the projection below) |
| `start` | `{providerId, label, replace?}` | New draft, `source:"new"`. An existing draft needs `replace:true`. |
| `load_active` | `{providerId, replace?}` | Draft from the active `entra` row. Returns 409 `active_row_not_representable` if the row uses `subjects`, mixed group+role admission, `endpointOrigins` or `caFile`. |
| `discard` | `{revision}` | Removes the draft and its staged credential files |
| `set_details` | `{revision, tenantId?, clientId?, label?}` | GUIDs required |
| `import_manifest` | `{revision, manifest}` | `manifest` is the file text. Refusals: `manifest_too_large`, `manifest_invalid_json`, `manifest_not_object`, `manifest_format_unknown`, `manifest_format_ambiguous`, `manifest_contains_secret` (with `path`), `manifest_invalid_field` (with `field`). It fills `clientId` from `appId` when empty, and returns 409 `client_id_conflict` if it differs. |
| `import_export` | `{revision, document}` | Strict NetClaw export. `export_invalid` with `field`. Also needs `start`/`replace`. |
| `credential` | `{revision, method:"generate"}` or `{revision, method:"secret", secret}` | `secret` is 1–1024 printable characters. The response never contains it. `openssl_unavailable` if certificate generation cannot run. |
| `set_mapping` | `{revision, admission:{mode, jit}, mappings:[…]}` | `mapping_invalid` with `index`/`field`; `mixed_admission` |
| `prepare` | `{}` | `{urls:{callback, signedOut}, manifest, permissions, certificate?, bindings}` |
| `validate` | `{revision}` | `{state}` with `validation`. Fetches discovery and JWKS from `login.microsoftonline.com` (no Graph call, no token request). |
| `test` | `{revision}` | `{authorizationUrl}`, a same-origin `/auth/sso/launch?request=…` URL. Sets a `__Host-` return cookie. Needs `validation.ok` for the current digest. `sso_routes_not_enabled` when the Border has no SSO file loaded. |
| `activate` | `{revision}` | `{activated:true, providerId, restartRequired, state}`. Refusals: `validation_required`, `test_required`, `test_expired`, `activation_invalid`, `routes_required_for_activation`. |
| `rollback` | `{}` | `{restored:true, state}`; `no_history` |
| `export` | `{source:"draft"}` or `{source:"active", providerId}` | `{document, filename}` |
| `enable_routes` | `{}` | `{written:true, next:[…]}`. Writes `<home>/netclaw-hud/sso.json` with `providers: []` and a fresh grant key if no SSO file exists. Refused on HA groups and when SSO is already loaded. |

## State projection (never contains file paths or secrets)

```json
{"revision":3,"loginOrigin":"https://border.example.com","routes":true,"cluster":false,
 "active":[{"id":"entra","label":"Microsoft","kind":"entra"}],
 "history":[{"id":"20261215T101500Z-entra","at_ms":0,"providerId":"entra"}],
 "draft":{"providerId":"entra","label":"Microsoft","source":"manifest","tenantId":"…","clientId":"…",
  "manifest":{…imported record…},
  "credential":{"method":"certificate","origin":"generated","ready":true,"certificate":{"sha1":"…","sha256":"…","notAfter":"…","subject":"…"}},
  "admission":{"mode":"mapped","jit":true},"mappings":[…],
  "validation":{…},"test":{…},"configDigest":"…","activatable":false}}
```

## Test sign-in (changes to the spec 205 routes)

- `GET /auth/sso/launch` accepts grant kind `wizard` with the same return-cookie binding as a browser grant.
- `GET /auth/sso/authorize` and `GET /auth/sso/callback/{id}` resolve the provider from the staged set when the grant is marked `staged`. The staged `policyKey` includes the config digest.
- On callback, a wizard grant never calls `owner.sso_login`, `owner.sso_refresh` or `owner.sso_denied`. It records the result through the wizard hook and shows a static page on the login origin: "Test sign-in finished. Return to the HUD."
- A refused or failed exchange records `{ok:false, stage, code, hint}`. Stage codes: `discovery`, `token`, `id_token`, `tenant`, `admission`, `groups`, `entitlements`, `unavailable`.

## Audit lines (HUD structured stderr, `{"audit": "...", "at_ms": ...}`)

`sso_wizard_start`, `sso_wizard_import`, `sso_wizard_credential` (method only), `sso_wizard_mapping`, `sso_wizard_validate` (ok and failed check IDs), `sso_wizard_test_started`, `sso_wizard_test_result` (ok and stage), `sso_wizard_activate`, `sso_wizard_rollback`, `sso_wizard_export`, `sso_wizard_enable_routes`, `sso_wizard_discard`. Each carries the actor subject and the provider ID. None carries a secret, path, token or manifest content.
