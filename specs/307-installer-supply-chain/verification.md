# Verification

## Local regression checks

Run from the repository root with the test dependencies and HUD dependencies
installed. Set NETCLAW_SETUP_HERMES_PYTHON to an isolated pinned Hermes
interpreter to exercise the optional config loader.

```bash
python3 -m pytest -o addopts='' -q -rs tests/unit/test_installer*.py tests/test_setup_{catalog,components,deploy,registration,harness}.py tests/test_blender_security.py tests/unit/test_hermes_hud_installer.py tests/unit/test_211_labs_scripts_hardening.py
python3 scripts/verify-spec-artifacts.py
python3 scripts/check-dependency-pins.py
python3 scripts/build-catalog.py --check
python3 scripts/check-catalog-metadata.py
python3 scripts/verify-catalog-coverage.py
python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability
bash scripts/install.sh --list
git diff --cached --check
```

All 317 tests and 20 subtests passed with the Hermes loader enabled. All
listed checks passed, along with bash -n on each changed shell script.

## Network and isolated installation checks

- Downloaded all eight uv and gtrace archives, checked their SHA-256 values
  and selected the expected binaries without executing the downloaded files.
- Fetched the 35 component revisions and compared FETCH_HEAD with the pins.
  Separately installed the pinned Hermes checkout twice in a disposable macOS
  home under sandbox-exec. Verified MCP import and hermes --version. Hermes
  rejects ordinary wheel builds and requires the verified source to remain in place.
- Ran npm ci --ignore-scripts --no-audit --no-fund for Check Point, Markmap,
  Sketchfab and ComfyUI in disposable directories. Some dependencies emitted
  deprecation warnings. No production builds or package vulnerability audit.
- Compared GitHub MCP and Batfish manifest bytes with the recorded OCI digests.
  No image execution or Docker daemon required.

## Limits

No full machine provisioning, privileged changes, Linux execution, live browser,
VNC, production credentials, network devices or external service onboarding.
Pins identify selected bytes or revisions. No independent publisher signature
validation or comprehensive review of transitive dependencies was performed.
