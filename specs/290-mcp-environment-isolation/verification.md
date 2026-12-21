# Verification

Ran the following from the fork worktree. The first group used Python 3.13
with the test and Blender dependencies. The second used the separate Python
3.12 FastMCP test environment.

```sh
python3 -m pytest -o addopts='' -q -rs tests/unit/test_mcp_environment_isolation.py tests/unit/test_installer_followups.py tests/unit/test_pyats_http_bridge.py tests/unit/test_211_labs_scripts_hardening.py tests/test_blender_security.py tests/unit/test_mcp_env_defaults.py tests/unit/test_installer_readiness.py tests/test_pyats_session.py tests/test_pyats_testbeds.py
python3 -m pytest -o addopts='' -q tests/unit/test_threat_intelligence.py
python3 scripts/verify-spec-artifacts.py
python3 scripts/verify-catalog-coverage.py
git diff --cached --check
```

195 tests and 20 subtests passed and one optional native OpenClaw module test skipped in the first
group. All 15 FastMCP tests passed in the second. An earlier combined run
lacked FastMCP in the Blender environment. The separate environment resolved it.

The 25 policy cases use fixture launch commands. Additional tests cover
unrelated process and dotenv secrets, provider access, pyATS device references,
custom commands, override refusal, Hermes projection and failure redaction.
No live credentials, production servers, real devices, Docker, browser, or
full provider installations were used.

## Integration follow-up

The broader installer suite caught a stale call to the former environment
helper. The readiness checker now separates private inspection settings from
per-server probe settings. Both OpenClaw and Hermes probe fixtures verified
that unrelated keys are absent. The pyATS controller retains its selected
runtime on re-exec. The final run above includes the readiness and session
suites. Pytest reported a collection warning about the TestbedError exception.

## Steward follow-up

Head `a1a2f43a` still treated `mcp-call.py` commands that start
`component-launch.py`, and the HUD RAG/Jev/Pal entry points, as custom
launches. Those children received only process keys, so a selected runtime
or HUD data directory was dropped. The client now recognizes those
first-party commands and keeps the allowlist for everything else.

```sh
.contract-test-envs/unit/bin/python -m pytest -o addopts='' -q -rs tests/unit/test_mcp_environment_isolation.py tests/unit/test_installer_followups.py tests/unit/test_pyats_http_bridge.py tests/unit/test_211_labs_scripts_hardening.py tests/test_blender_security.py tests/unit/test_mcp_env_defaults.py tests/unit/test_threat_intelligence.py tests/unit/test_installer_readiness.py tests/test_pyats_session.py tests/test_pyats_testbeds.py
python3 scripts/verify-spec-artifacts.py
python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability
python3 scripts/verify-catalog-coverage.py
```

The affected group reported 210 passed and 3 skipped. Spec artifacts, MCP
reconciliation and catalog coverage passed. GitHub Actions still did not start
on this fork. No live provider, device, Docker or browser coverage was added.
