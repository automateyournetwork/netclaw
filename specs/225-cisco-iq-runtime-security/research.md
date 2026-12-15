# Research: Spec 225

- Guide (quoted in #391, #444): "The key acts as its key owner with the owner's current permissions, checked on every call." An account is the authorization boundary (`account` on every entity: "Determines the authorization scope and data partitioning boundary"; OpenAPI).
- `iam.account` is a documented `list:` root (`tests/cisco-iq/fixtures/api-read-routes.json`).
- The native OpenClaw remote MCP registration has one server key and one credential variable per runtime (spec 191). Several accounts in one runtime would need several server keys, which the skill and policy do not model. Separate homes or members are the supported shape.
- Existing behaviour found by the issue: `classify` used names only; `test_policy_docs.test_classification` expected `verified: false` to be allowed. The skill said "send `suggestedRequest`", while the reference asked for a meaning check.

## Decisions

- `ACCOUNT_VAR` is stored in the private `.env` beside the key. It is not secret, but it belongs to the binding.
- The qualification read is the only request before readiness and binding pass. A business query is never sent by `qualify`.
