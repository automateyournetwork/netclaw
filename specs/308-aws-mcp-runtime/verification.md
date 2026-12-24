# Verification

## Automated checks

Run with the repository test dependencies installed. For the optional real
Hermes loader test, set NETCLAW_SETUP_HERMES_PYTHON to the pinned interpreter.

```bash
python3 -m pytest -o addopts='' -q -rs tests/unit/test_aws_mcp_runtime.py tests/unit/test_installer*.py tests/test_setup_{catalog,components,deploy,registration,harness}.py tests/test_blender_security.py tests/unit/test_hermes_hud_installer.py tests/unit/test_211_labs_scripts_hardening.py tests/unit/test_mcp_env_defaults.py tests/n2n/test_member_{mcp_mappings_183,spec_184}.py
python3 scripts/verify-spec-artifacts.py
python3 scripts/check-dependency-pins.py
python3 scripts/build-catalog.py --check
python3 scripts/check-catalog-metadata.py
python3 scripts/verify-catalog-coverage.py
python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability
bash scripts/install.sh --list
git diff --cached --check
```

## Installation and local protocol checks

Both the legacy component and scoped adapter installed from PyPI into disposable
macOS homes with uv and Python 3.12.13. The resolved macOS environment contained
95 packages. Generated six registrations with install-mcp-config.py.

Using sandbox-exec with network access blocked and a disposable HOME, selected
a synthetic profile and provided unrelated dummy ambient credentials. The SDK
resolved the named profile's temporary key, secret and session token. Checked
that the ambient marker did not appear in the captured discovery streams.

For each installed command, sent MCP initialize, waited for the response, sent
notifications/initialized and tools/list, then closed stdin after receiving
the list. All six exited successfully. The IAM startup log confirmed read-only
mode. Tool counts are discovery evidence, not authorization decisions.

| Registration | Tools |
| --- | ---: |
| Network | 27 |
| CloudWatch | 19 |
| IAM | 29 |
| CloudTrail | 5 |
| Cost Explorer | 1 |
| Diagram | 1 |

Called generate_diagram with two labels and one edge and received SVG.
No cloud APIs, live credentials, SSO refresh, role assumption, live browser,
Docker, Linux execution or production service deployment were tested.

## Results

542 tests and 20 subtests passed, including 25 AWS regression cases. Seven
checks skipped because the native OpenClaw environment module was unavailable
and OpenClaw was not installed globally. The remaining commands above and
bash -n for all modified shell scripts passed. The scoped installation also
passed the launcher's file verification command.
