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
