# Implementation Plan: Guided Microsoft Entra ID SSO setup

**Branch**: `227-entra-sso-wizard` | **Date**: 2026-12-15 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/227-entra-sso-wizard/spec.md` (issue #446)

## Summary

This adds a Border-side wizard module and one administrator route. A HUD **Single sign-on** screen drives them. The module keeps a per-Border draft. It prepares the URLs, manifest fragment, permissions and certificate. It imports Microsoft Graph and legacy manifests, and NetClaw exports. It maps groups and app roles to the existing Operator account and the R17 resource roles. It validates against the tenant's own discovery. The wizard reuses the spec 205 `entra` adapter for a staged test sign-in on the real callback. Activation writes the SSO file atomically and swaps the live provider set in place, with history and rollback. The spec 205 adapter, store and routes change only where needed: staged providers, a wizard grant kind, stage codes on failures, and empty provider lists.

## Technical Context

**Language/Version**: JavaScript (Node 24, ES modules) for the HUD server and React 18 client. No Python changes.
**Primary Dependencies**: existing only: `express`, `jose`, Node `crypto`. The `openssl` CLI is used for the self-signed certificate (already used by spec 205 tests).
**Storage**: files under `<border home>/netclaw-hud/sso/` (0700/0600): `wizard/draft.json`, staged credentials, and `wizard/history/*.json`. No new datastore.
**Testing**: `node --test` files next to the existing `sso-*.test.js`, run by `npm test` (`scripts/run-unit-tests.mjs`). An in-process fake of Entra discovery, token and JWKS sits behind the adapter's `request` seam and signs real RS256 ID tokens.
**Target Platform**: protected Border HUD on macOS and Linux.
**Project Type**: web service and web UI, inside `ui/netclaw-visual`.
**Constraints**: no secret in any response, export, log or audit line. Activation is atomic, and the old configuration stays active until it completes. No Graph or Entra administrative call.
**Scale/Scope**: one draft per Border; manifest import at most 64 KiB; at most 32 mapped IDs (spec 205 limit); at most 10 history entries.

## Constitution Check

| Principle | Status |
|---|---|
| Safety / read-before-write | PASS: validation and a test sign-in come before any change. Activation can be rolled back. |
| Change control and audit | PASS: one HUD audit line per wizard action, with no secrets. |
| Security, credentials | PASS: the key is generated on the Border, the secret is write-only, files are 0600, there are no browser paths, and import is strict. |
| Backwards compatibility | PASS: hand-written SSO files load unchanged. An empty provider list is now accepted. |
| Spec-driven | PASS: spec, research, plan, data model, contracts, quickstart, tasks, checklist, verification. |
| Honest qualification | PASS: labelled "not live-validated against a real Entra tenant". |

## Project Structure

```text
specs/227-entra-sso-wizard/            spec, research, plan, data-model, quickstart, contracts/, checklists/, tasks, verification
ui/netclaw-visual/src/hud-server/
  sso-entra-manifest.js                NEW  manifest/export parsing, template, permissions, URLs, mapping → row
  sso-entra-manifest.test.js           NEW
  sso-wizard.js                        NEW  draft store, credential, validation, test hook, activation, rollback, export
  sso-wizard.test.js                   NEW  includes HTTPS mock of Entra and full test sign-in through routes
  sso-store.js                         CHANGED  export provider builder and config document parser; allow empty providers; keep configFile
  sso-routes.js                        CHANGED  staged providers, wizard grant kind, start/finish of a test sign-in
  sso-providers.js                     CHANGED  stage code attached to refusals (no message or body)
  protected-operations.js              CHANGED  mount POST /api/hud/sso/wizard (owner + CSRF)
  protected-server.js                  CHANGED  ingress allow-list for the wizard route
ui/netclaw-visual/src/shared/protected-operations-client.js   CHANGED  api.ssoWizard()
ui/netclaw-visual/src/dashboard/
  EntraSsoWizard.jsx                   NEW  the screen
  sso-wizard-model.js                  NEW  client helpers (messages, mapping rows, certificate bytes)
  sso-wizard-ui.test.js                NEW  jsdom render test of the screen and helpers
  AdminScreens.jsx, identity-model.js  CHANGED  add the Single sign-on screen
docs/ADMIN-GUIDE.md                    CHANGED  wizard flow
```

## Phases

1. Foundations: store refactor, adapter stage codes, manifest module.
2. Wizard module: draft, credential, validation.
3. Routes: staged test sign-in and the wizard route.
4. Activation, rollback, export and import.
5. HUD screen.
6. Docs, verification and gates.

## Risks

- Hot swap correctness: covered by a test that replaces a provider while another provider keeps working.
- In-flight grant for a replaced provider: fails closed by `policyKey` (tested).
- `openssl` missing: an explicit error code, and the client secret path still works.
