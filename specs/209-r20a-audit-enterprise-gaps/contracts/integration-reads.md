# Contract: member-side integration reads (FR-023, FR-024)

| Method (Border → member) | Assertion fields | Member result (signed) |
|---|---|---|
| `execution/named-inventory-resolve` | `operation_id, subject, revision, border, member, purpose:'classify'|'verify', devices[≤128], issued_ms, expires_ms(≤60 s)` | `{rows:[{device, site, role, tags, last_updated}], groups, origin, instance, ca_roots_sha256}` |
| `execution/named-knowledge-fact` | `operation_id, subject, revision, border, member, profile:{policy_id, mac, network_device, failure_code, condition_sha256}, issued_ms, expires_ms` | `{release, policy_name, policy_state, condition_sha256, matched, ise_roots_sha256}` |

- **Border signature:** the member verifies it and checks `machine_permits(subject, 'read', integration)`.
- **Claim-back:** the Border re-checks the session's `diagnose` permission on the returned rows.
- **No secret on the Border:** a Border configuration containing `token_file`, `credential_file` or `ca_file` for an integration refuses to start (`integration_secret_on_border`).
- **Rate limits:** verify is limited to 1 per subject+entry per 60 s and 20 per subject per 10 min. Over the limit returns 429 `verify_rate_limited`.
