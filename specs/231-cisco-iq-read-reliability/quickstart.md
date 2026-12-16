# Operator checks

1. Run `bash tests/cisco-iq/run-tests.sh` from the repository root. This uses generated metadata and loopback fixtures.
2. Follow [the operator guide](../../docs/CISCO-IQ.md) to preview a selective workspace update. Check both the specialist and Border with the installed loader. Keep the existing permission policy and a private backup.
3. For a separately authorized read-only tenant, inspect `status` and `diagnose` in the selected home before `qualify`. Require the expected account and check the credential's effective roles with the administrator.
4. Use bounded reads for strict policies. Review the approved inputs before running them. A one-call budget can qualify the account only. Inspect the completion status before interpreting returned evidence.
5. Run the native and synthetic checks in the verification record. Treat any tenant-only behavior as unconfirmed until separately observed. Never use a write probe.
