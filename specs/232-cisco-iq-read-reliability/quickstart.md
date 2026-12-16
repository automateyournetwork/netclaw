# Operator checks

1. Run `bash tests/cisco-iq/run-tests.sh` from the repository root. This uses generated metadata and loopback fixtures.
2. Follow [the operator guide](../../docs/CISCO-IQ.md) to preview a selective workspace update. Check both the specialist and Border with the installed loader. Keep the existing permission policy and a private backup.
3. For a separately authorized read-only tenant, inspect `status` and `diagnose` in the selected home before `qualify`. Require the expected account and check the credential's effective roles with the administrator.
4. Use bounded reads for strict policies. Review the approved inputs before running them. A one-call budget can qualify the account only. Inspect the completion status before interpreting returned evidence.
5. Run the native and synthetic checks in the verification record. Treat any tenant-only behavior as unconfirmed until separately observed. Never use a write probe.

## Reproduce local runtime qualification

Use a disposable environment and a supported Node runtime. The Gateway harness uses new temporary
homes and only loopback application endpoints. No user config is copied. The normal suite
requires Python 3.10+ and Git. The published run used Python 3.12.

```bash
runtime="$(mktemp -d)"
npm install --prefix "$runtime" --save-exact --ignore-scripts --no-audit --no-fund openclaw@2026.10.35
python3 tests/cisco-iq/gateway_acceptance.py "$runtime/node_modules/openclaw/openclaw.mjs"
python3 tests/cisco-iq/test_scale.py
```

For comparable serialized token counts use isolated `tiktoken==0.14.0`, pre-cache
`cl100k_base` and add `--tokens` to the Gateway command. Omit this option for a dependency-free
tokenizer path. Missing token measurements are null. The local provider has no cache.

For a contract refresh, follow the commands in `tests/cisco-iq/extract_openapi_fields.py`
and `extract_read_routes.py`, including the pinned historical fixture. Run the existing
`render_read_routes.py` into `workspace/skills/cisco-iq/references/api-coverage.md`, then
rerun the suite. Only extracted names, actions and document hashes belong in source.
