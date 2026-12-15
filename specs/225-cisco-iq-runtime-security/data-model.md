# Data Model: Spec 225

- Classification: `allowed`, `denied`, `unverified`, `unlisted` (lists of tool names).
- Readiness: `read_only_ready` (bool), `reasons[]`, `enforcement` (string).
- Binding (env): `CISCO_IQ_ACCOUNT_ID` = expected account id (`[A-Za-z0-9][A-Za-z0-9._:-]{0,127}`).
- Qualification: `connectivity`, `read_only`, `binding` (`BOUND`, `ACCOUNT_MISMATCH`, `ACCOUNT_UNVERIFIED`, `BINDING_UNKNOWN`, `CONFIG_OVERRIDE_CONFLICT`, `unknown`), `ready`, `reasons[]`, `expected_account`.
