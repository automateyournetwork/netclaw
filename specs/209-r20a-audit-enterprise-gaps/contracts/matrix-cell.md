# Contract: live matrix cell run and receipt (FR-011 to FR-015)

Each cell runner (`labs/cloud/r20a/cell.mjs`) performs these steps in order and records each with a timestamp:

1. `signin`: provider flow through the cell's login origin. The load balancer is in the path for cloud cells.
2. `current_user`: `/api/hud/owner/session` shows the expected display name and roles.
3. `allowed`: one R17 action the mapped role permits succeeds.
4. `denied`: one R17 action outside the role is refused before execution.
5. `revocation` (where scheduled): remove the user or group at the provider, or send a back-channel logout, then poll every Border origin in the group until refused. Pass if refused within 330 s.

The receipt schema is in [data-model.md](../data-model.md).

- **Pass:** a cell is `live` only if every scheduled case passes in a real run.
- **No pass recorded:** missing credentials or a missed owner sitting is recorded as `unqualified`. AWS cross-region is `deferred`.
- **Fixture:** fixture cells cite the deterministic test and the reason from the spec Clarifications.

## Canonical cells (T055a, M2, SC-004)

This table is the single list of matrix cells. `labs/cloud/r20a/matrix.py` reads it and fails if:

- any row has no receipt (`live`) or no test reference (`fixture`);
- a `live` row has no receipt from a real run. It is then reported `unqualified` with its reason, never `live`;
- a receipt names a cell that is not in this table.

Topologies are the ids in [research-cloud.md](../research-cloud.md). Cell ids are `topology/identity/authorization`.
Every cell also runs the local-account cases on the same topology (FR-007 password suspension included).

Planned counts: live 34, fixture 47, deferred 9 (90 cells).

| Cell | Planned | Evidence or reason |
|---|---|---|
| `T1/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3a/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3b/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3c/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4a/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4b/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4c/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4d/local/local-roles` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/local/local-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T1/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T3a/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3b/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3c/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4a/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T4b/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T4c/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T4d/keycloak/oidc-groups` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/keycloak/oidc-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T1/entra/entra-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/entra/entra-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T3a/entra/entra-groups` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3b/entra/entra-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3c/entra/entra-groups` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4a/entra/entra-groups` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4b/entra/entra-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T4c/entra/entra-groups` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4d/entra/entra-groups` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/entra/entra-groups` | live | receipt from a real run (`receipts/<cell>.json`); revocation case scheduled |
| `T1/entra/graph-overage` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3a/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3b/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T3c/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4a/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4b/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4c/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T4d/entra/graph-overage` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/entra/graph-overage` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles, direct groups and Graph overage…" |
| `T1/entra/app-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T3a/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T3b/entra/app-roles` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3c/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4a/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4b/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4c/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T4d/entra/app-roles` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/entra/app-roles` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Microsoft uses signed tenant/roles…"; tests/n2n/test_resource_sso_206.py |
| `T1/google/google-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T3a/google/google-groups` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3b/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T3c/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4a/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4b/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4c/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T4d/google/google-groups` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/google/google-groups` | fixture | provider protocol path is topology-independent but has NO live Google cell (Google refused the automated sign-in; T1/T3a UNQUALIFIED) and rests on the deterministic test only; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Google admits Workspace using signed hd…"; tests/n2n/test_resource_sso_206.py |
| `T1/github/github-org` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3a/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3b/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3c/github/github-org` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4a/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4b/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4c/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4d/github/github-org` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/github/github-org` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T1/github/github-team` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3a/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3b/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T3c/github/github-team` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T4a/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4b/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4c/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T4d/github/github-team` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/github/github-team` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "GitHub and GHES retain numeric ID…"; tests/n2n/test_keycloak_matrix_209.py (protocol fake) |
| `T1/apple/prelinked` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T2/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T3a/apple/prelinked` | live | receipt from a real run (`receipts/<cell>.json`) |
| `T3b/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T3c/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4a/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4b/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4c/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
| `T4d/apple/prelinked` | deferred | FR-014: AWS cross-region stays deferred; never counted as a pass |
| `T5/apple/prelinked` | fixture | provider protocol path is topology-independent and is live-proven elsewhere; topology path is live-proven with Keycloak. Test: sso-providers.test.js "Sign in with Apple verifies nonce and subject…" |
