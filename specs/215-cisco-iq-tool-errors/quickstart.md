# Quickstart (spec 215)

Run the diagnosis with the network. This is opt-in, read-only and makes one describe call:

```bash
scripts/cisco-iq-enable.sh diagnose --live
scripts/cisco-iq-enable.sh diagnose --live --no-tool-probe   # initialize + tools/list only
```

Classify a tool result you captured, for example from a gateway log, with secrets removed:

```bash
scripts/cisco-iq-enable.sh explain-error --file result.json
scripts/cisco-iq-enable.sh explain-error --file result.json --seen '[["query.member_not_accessible","/filter"]]'
```

Run the tests offline: `bash tests/cisco-iq/run-tests.sh`.

When a key is available, capture one real error response. The guide's typo example is a good request to use. Then:

1. Replace the fixture nesting with the real one.
2. Remove `unverified-wire-shape`.
3. Record the result, redacted, in `specs/191-cisco-iq-mcp/verification.md`.
