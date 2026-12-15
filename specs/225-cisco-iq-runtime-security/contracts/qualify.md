# Contract: `qualify`

```
scripts/cisco-iq-enable.sh qualify [--expect-account ID] [--json] [--home DIR]
```

Order (stops at the first failure; nothing after it is sent):

1. `OPENCLAW_CONFIG_PATH` outside the home gives `CONFIG_OVERRIDE_CONFLICT` (no network).
2. No expected account gives `BINDING_UNKNOWN` (no network).
3. `initialize` + `tools/list` gives connectivity.
4. Classification and readiness: not ready ends here (no tool call).
5. One `query`: `{"from": "entity:iam.account", "select": ["id"], "orderby": "id asc", "max": 2}`.
6. Exactly `[expected]` gives `BOUND`. Otherwise `ACCOUNT_MISMATCH`, or `ACCOUNT_UNVERIFIED` on a tool error.

Exit 0 only when `ready` (bound and read-only-ready). The key is never printed.
