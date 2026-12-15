# Tasks: Guided Microsoft Entra ID SSO setup (spec 227)

**Input**: spec.md, research.md, plan.md, data-model.md, contracts/
**Tests**: required (SC-001 to SC-003). Write them with each phase.

## Phase 1: Foundations

- [X] T001 `sso-store.js`: export a provider-set builder and an SSO document parser shared by startup and the wizard; accept `providers: []`; keep `configFile` on the loaded object
- [X] T002 `sso-providers.js`: attach a fixed stage code to refused or unavailable exchanges (no message, body or identifier)
- [X] T003 [P] `sso-entra-manifest.js`: URLs, fixed app roles, manifest fragment, permissions, strict manifest import (both formats), export document build and parse, mapping → `allow`/`resourceEntitlements`/R17 bindings
- [X] T004 [P] `sso-entra-manifest.test.js`: both formats, secret refusal without echo, size/duplicate/depth/root limits, warnings, mixed admission refusal, export round trip

## Phase 2: Wizard module (US1–US4)

- [X] T005 `sso-wizard.js`: private directory checks, draft store with revisions, public projection without paths
- [X] T006 Certificate generation (Node RSA 3072 key + `openssl req -x509`), write-only client secret, `load_active`
- [X] T007 Validation checks: tenant, client ID, credential, provider config (spec 205 adapter), discovery/issuer/endpoints/auth method/JWKS, redirect and sign-out URIs, logout URL, audience, claims, permissions, mappings
- [X] T008 Staged provider set and test result hook bound to the config digest

## Phase 3: Routes (US4)

- [X] T009 `sso-routes.js`: wizard grant kind through launch/authorize/callback; staged provider resolution; no session, no denial suspension; static completion page
- [X] T010 `protected-operations.js` + `protected-server.js`: `POST /api/hud/sso/wizard` (owner + CSRF), ingress allow-list
- [X] T011 `sso-wizard.test.js`: route authorization (operator refused, CSRF), in-process fake of Entra, validate passes and fails with precise checks, full test sign-in through the real callback, refusal recorded without `owner.sso_denied`

## Phase 4: Activation and portability (US5, US6)

- [X] T012 Activation: preconditions, credential promotion, whole-document parse, history backup, atomic write, in-place provider swap
- [X] T013 Rollback from history; `enable_routes` base file
- [X] T014 Export (draft or active) and `import_export`
- [X] T015 Tests: activation refused leaves file byte-identical; activation swaps the provider while another provider keeps working; in-flight grant fails closed; rollback; export has no secret/path; secret scan of every response and audit line

## Phase 5: HUD (US1–US6)

- [X] T016 `protected-operations-client.js` `ssoWizard()`; `identity-model.js` and `AdminScreens.jsx` add **Single sign-on**
- [X] T017 `EntraSsoWizard.jsx` and `sso-wizard-model.js` (copy/download helpers, mapping rows, check labels) with `sso-wizard-ui.test.js`
- [X] T018 `npm run build` succeeds

## Phase 6: Docs and verification

- [X] T019 `docs/ADMIN-GUIDE.md` wizard section
- [X] T020 `verification.md` with exact commands and exit codes; "not live-validated against a real Entra tenant"
- [X] T021 Gates: `npm test`, `python3 scripts/verify-spec-artifacts.py`, `python3 scripts/prepare-release.py --check`
