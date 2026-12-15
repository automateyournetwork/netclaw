# Verification: spec 227 guided Entra ID SSO setup

Date: 2026-12-15. Host: Apple Silicon macOS. Node v24.24.0 (`/opt/homebrew/opt/node@24`, the CI major). OpenSSL 4.1.1.
Branch `227-entra-sso-wizard`. Exit codes were read directly (`cmd > log 2>&1; echo $?`), never through a pipe.

## Honest status

| Area | Status |
|---|---|
| Manifest import (Microsoft Graph and legacy), secret refusal, limits, template, permissions, mappings, export | **Offline unit tests** (`sso-entra-manifest.test.js`, 8 tests) |
| Wizard route, authorization, draft, certificate generation (real `openssl`), client secret, validation, test sign-in through the real spec 205 routes and adapter, activation, hot swap, fail-closed in-flight grant, rollback, export/import, enable routes | **Offline integration tests** (`sso-wizard.test.js`, 7 tests). Entra is an in-process fake behind the adapter's `request` seam. It signs real RS256 ID tokens and verifies the PS256 client assertion against the generated certificate. |
| HUD screen and helpers | **jsdom render test** (`sso-wizard-ui.test.js`, 2 tests) |
| Real Microsoft Entra tenant (portal manifest download/upload, certificate upload, consent, real sign-in, group overage) | **Not live-validated against a real Entra tenant.** No tenant access in this task. |
| HA group activation | **Not exercised.** Activation changes one Border and keeps its `cohortFile`. The standalone path is tested. |

## Commands and exit codes

| Command (from `ui/netclaw-visual` unless noted) | Exit | Result |
|---|---|---|
| `npm ci` | 0 | |
| `node --test src/hud-server/sso-routes.test.js src/hud-server/sso-providers.test.js` (before any change) | 0 | 33 passed (baseline) |
| `node --test src/hud-server/sso-entra-manifest.test.js src/hud-server/sso-wizard.test.js src/dashboard/sso-wizard-ui.test.js` | 0 | 17 passed |
| `node --test src/hud-server/sso-wizard.test.js src/hud-server/sso-routes.test.js src/hud-server/sso-providers.test.js src/hud-server/sso-entra-manifest.test.js src/hud-server/protected-server.test.js src/hud-server/protected-operations.test.js` | 0 | 88 passed |
| `npm test` (HUD CI step) | 0 | 728 tests: 727 passed, 0 failed, 1 skipped. The skip is the existing rqlite voter test, gated on `NETCLAW_TEST_RQLITED`, which CI installs. |
| `npm run build` | 0 | |
| `python3 -m unittest discover -s tests -p test_workspace_runtime_203.py` (repo root, HUD CI step) | 0 | 8 tests OK |
| `bash tests/canvas-terminal/run-tests.sh` (repo root, HUD CI step) | 0 | |
| `python3 tests/hermes-hud/run_real_fixture.py` (HUD CI step) | not run | Needs `uv` and the controlled Hermes provider. It does not touch SSO. |
| `python3 scripts/verify-spec-artifacts.py` (repo root) | 0 | after rebase on main with #454 (the `221-netops-skills` draft is a named legacy exception) |
| `python3 scripts/prepare-release.py --check` (repo root) | 0 | `Release metadata: PASS (2.1.5)` |

Re-run after rebasing onto main and stacking on spec 226 (2026-12-15): `npm ci` 0, `npm test` 0 (733 tests: 732 passed, 1 skipped), `npm run build` 0.

## What the tests prove

- Only an `owner` session with its CSRF token reaches the wizard. An operator gets 403 `administrator_required`, a wrong CSRF token gets 403 `csrf_refused`, and no session gets 401.
- Activation is refused without a current validation and a successful test of the same draft. The active SSO file stays byte-for-byte unchanged.
- The test sign-in goes through `/auth/sso/launch`, `/auth/sso/authorize` and the real `/auth/sso/callback/entra`, with S256 and the exact redirect URI. It never calls `owner.sso_login`, `owner.sso_refresh` or `owner.sso_denied`. A refused account is reported at stage `admission`, and no account is suspended.
- Any draft edit invalidates the validation and the test. A stale revision gets 409.
- Activation writes 0600 credential copies and the new file. It keeps the unchanged provider's live entry and adds the Entra provider. Roll back restores the previous file byte for byte.
- A real sign-in started against the activated provider fails closed once the provider is rolled back.
- No response, export or audit line contains the client secret, an access or ID token, the Border home path, `PRIVATE KEY` or a `.secret` file name. The staged credential files are removed after activation.
- A manifest with a non-null `secretText` is refused with its JSON path and without the value.

## First live run (to do with a tenant)

Follow quickstart.md against a test tenant. Record the following, then replace this section with dated receipts:

- the portal manifest import in both formats, where available;
- the certificate upload and its thumbprint match;
- a real test sign-in, for an admitted account and a refused one;
- the group overage with `User.Read`;
- activation, sign-in, roll back and sign-out.
