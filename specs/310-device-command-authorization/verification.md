# Verification

In a dedicated Python 3.12 environment installed from the multivendor server
requirements with pytest added, run the following from the repository root.
Set NETCLAW_PY to the absolute interpreter path in that environment.

```sh
bash tests/multivendor/run-tests.sh
"$NETCLAW_PY" -m pytest -o addopts='' -q tests/fastmcp/test_protocol.py -k stdio_real_owned_server_both_protocol_eras
python3 scripts/verify-spec-artifacts.py
python3 scripts/check-dependency-pins.py
python3 scripts/check-catalog-metadata.py
python3 scripts/verify-catalog-coverage.py
git diff --cached --check
```

The multivendor harness passed all 13 suite and isolation checks. Those include
ten new command authorization tests, 46 existing filter assertions, five
security tests, 15 prior hardening tests and 47 inventory assertions. Both
selected local FastMCP stdio protocol tests passed. The existing transport
suite used a loopback-only Paramiko fixture. No live network devices,
production credentials, ServiceNow, Docker labs or change deployments were used.
These checks cover multivendor CLI authorization only. They do not establish
the safety of other vendor-specific integrations or every native CLI verb.

Mocked readiness checks cover all 14 mapped platform identifiers. Cumulus
Linux uses a literal uptime query. A denied probe always reports both TCP
and authentication as unconfirmed. This verifies policy compatibility only.

The agent skills `multivendor-raw-cli`, `multivendor-device-query` and
`multivendor-fleet-ops` now describe the same raw-read forms as the server
README. `python3 scripts/check-skill-limits.py` still covers the shipped
skills. Live device behaviour remains unverified.
