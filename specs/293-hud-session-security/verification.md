# Verification

## Local authentication

In `ui/netclaw-visual`, installed the locked dependencies with
`npm ci --ignore-scripts --no-audit --no-fund`. Ran the following checks with
Node 22 against disposable homes and synthetic users.

```sh
node --test src/security/local-auth.test.js src/security/itential-auth.test.js src/security/route-inventory.test.js
npm test
```

All 21 focused tests passed. Full suite results were 746 passed and one
skipped. The opt-in three-voter test requires a qualified rqlited binary.
Local tests exercised HTTP, WebSocket upgrades, Itential handoffs, key
rotation, migration and replay controls. No production identities, external
platform login, interactive browser, VS Code extension host, Docker or real
device access were used. No live cluster or Windows validation was performed.

## Repository checks

From the repository root, `python3 scripts/verify-spec-artifacts.py` and
`git diff --cached --check` passed. The [operator guide](../../docs/LOCAL-ACCESS-KEYS.md)
covers session migration, recovery and rollback.
