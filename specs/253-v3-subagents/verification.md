# Verification

## Offline
- `tests/n2n/test_protected_analysis_253.py`: 8 passed.
  - A sub-agent runs as the same user, grant and budget. Its principal and grant equal the parent's, the parent's pool counts both, the audit chain is valid, and another user sees neither.
  - Delegation needs the grant and the approved analysis. The model's attempt without them is refused by policy; a sub-agent cannot delegate again; a resource outside the parent is refused; bad arguments and scopes are refused.
  - The sub-agent spends the parent's pool. Its third read exceeds the shared tool calls, and the parent then has no model calls left.
  - The user cancelling the parent stops the running sub-agent (`operation_revoked`), and both results are withheld.
  - The owner revoking the grant stops a running sub-agent.
  - Disabling the account stops its background analysis (`principal_disabled`).
  - The Border starts a sub-agent only for its authorized delegate step, once.
  - The executor offers `delegate_task` only when approved.
- Specs 249-252 unchanged and passing. Protected, HA, named-access and enterprise suites: 2,472 passed. HUD: 740 passed; build passes.

## Live, 2026-12-19, GCP e2-standard-4, x86_64, Foundry gpt-oss-120b-dz

`labs/foundry/qualify_service.py`: real Border and member services, the production `DockerExecutor` and containers (guard `sha256:200fed16…`), calculator member.

| Scenario | Operations | Observed |
|---|---|---|
| delegate | parent `2c4b838c-…`, sub-agent `ee40ac45-…` | The parent read 10.60.0.0/24 and delegated 10.60.1.0/24. The sub-agent ran in its own containers as the same user (receipt principal matches) and answered 10.60.1.1–10.60.1.254. The parent reported both subnets. Parent pool: 3 tool calls, 5 model calls; sub-agent: 1 and 2. Audit 17 records, valid. |
| cancel | parent `581f26d0-…`, sub-agent `44a57454-…` | The user cancelled their own analysis after the sub-agent's first read (57 s). The sub-agent's next model call was refused (`operation_revoked`), then the parent's. Both ended refused; both results were withheld. Audit 14 records, valid. |

Evidence is kept privately under `~/.local/share/netclaw/spec253-20261219/`; a scan found no Foundry key.
