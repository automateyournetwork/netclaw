# Cross-user isolation report

Commit `b920ebbb7864e9b7e011243170ae8731b6d93606` · 2026-12-09T19:25:03Z · Keycloak: yes

| Consideration | Status | Tests (pass/total) | Evidence |
|---|---|---|---|
| Authorization on every endpoint (`endpoint-authz`) | PASS | 6/6 | live+fixture [T3b__local__local-roles](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T3b__local__local-roles.json) |
| Authorization on every WebSocket (`websocket-authz`) | PASS | 5/5 | FIXTURE-ONLY |
| Cross-user memory and knowledge retrieval (`cross-user-retrieval`) | PASS | 7/7 | live+fixture [T3b__local__local-roles](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T3b__local__local-roles.json) |
| Temporary files and terminals (`temp-files-terminals`) | PASS | 2/2 | FIXTURE-ONLY |
| Credentials and tokens (G4) (`credentials-tokens`) | PASS | 8/8 | live+fixture [T1__keycloak__oidc-groups](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T1__keycloak__oidc-groups.json) |
| Unauthorized MCP execution (`unauthorized-mcp`) | PASS | 4/4 | live+fixture [T3a__local__local-roles](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T3a__local__local-roles.json) |
| Indirect access through agent tools (`indirect-tool-access`) | PASS | 4/4 | FIXTURE-ONLY |
| Retention and deletion (`retention-deletion`) | PASS | 5/5 | FIXTURE-ONLY |
| Concurrent use (`concurrency`) | PASS | 6/6 | FIXTURE-ONLY |
| Delegation carries user authority (`delegation-authority`) | PASS | 5/5 | FIXTURE-ONLY |
| Border access never implies administrator (`border-not-admin`) | PASS | 5/5 | live+fixture [T2__local__local-roles](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T2__local__local-roles.json) [T4a__local__local-roles](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T4a__local__local-roles.json) |
| SSO session lifecycle (logout, revocation, group removal, refresh) (`sso-session-lifecycle`) | PASS | 14/14 | live+fixture [T4a__keycloak__oidc-groups](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T4a__keycloak__oidc-groups.json) [T5__entra__entra-groups](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T5__entra__entra-groups.json) [T3b__entra__app-roles](../../../specs/209-r20a-audit-enterprise-gaps/receipts/T3b__entra__app-roles.json) |

Recorded locally on the merged R20B branch with the real Keycloak fixture. CI runs the same gate on every PR (`.github/workflows/isolation-ci.yml`); its first CI run passed (Actions run 48385028856, PR #398). Seeded-leak proof: [ralph.md TG1 iteration 3](../checklists/ralph.md) (12/12 caught).
