# Spec 216 verification: Qualys VM and Policy Compliance for network devices

**Branch:** `216-qualys-vm-compliance` (not pushed). **Date:** 2026-12-11. **Release:** NetClaw 2.0.5. **Issue:** #394.

**Overall status: mock-tested, not live-validated.** No Qualys subscription, user or scanner was available.
Every Qualys response in this verification came from fixtures or from a stub `qualys-cli` executable run
through the real `qualys-cli-mcp` package. No live API call was made, and none is claimed.

**Status values:**
- **PASS:** shown by the evidence cited.
- **MOCK-ONLY:** shown against fixtures or the stub CLI; not live-validated.
- **NOT RUN:** not exercised, with the reason given.

No Docker was used. No cloud resources were created, so there is nothing to tear down.

## 1. Package evaluated

| Item | Value |
|---|---|
| Package | `qualys-cli-mcp` 1.0.0 and its dependency `qualys-cli` 1.0.0 (PyPI) |
| Publisher | Qualys, Inc. (support@qualys.com; maintainers on @qualys.com) |
| Licence | MIT |
| Maintenance | 9 releases from 2026-07-08 to 2026-12-09 |
| Requires | Python >= 3.11, `fastmcp>=3.4.10,<4`, `mcp<2`, `keyring`, `xmltodict` |
| Wheel sha256 (`qualys_cli_mcp-1.0.0`) | `fb6050762b566354896fc8a85c5c9a30eb26927720aabb08bb08e9219e7a20cc` |
| Wheel sha256 (`qualys_cli-1.0.0`) | `b14979ebc2b67dd9805edb63b8de21783d2773484deaaad1d760bd80f4bb8aca` |
| PyPI provenance attestations | None published (recorded, not a blocker; versions are pinned in `config/python-components/qualys.txt`) |
| Upstream tools | 24, including the generic `qualys_cli` command tool; no switch disables a single tool |
| Resolved runtime set | `fastmcp` 3.4.13, `mcp` 1.30.0, `keyring` 25.7.0, `certifi` 2026.11.20 (74 packages frozen) |

Inspection ran in an isolated scratch venv with `python -I` (research.md R1 to R10). Verdict: it qualifies, and
it is integrated natively behind a NetClaw launcher. Two NetClaw tools are added, with the reasons in research.md R4.

## 2. Functional requirements

| FR | Status | Evidence |
|---|---|---|
| FR-001 official package, pinned, dedicated venv | PASS | `mcp-servers/qualys-mcp/requirements.txt`, `config/python-components/qualys.txt`. Installer run `component_install_qualys` exit 0; it created `mcp-servers/qualys-mcp/.venv` (Python 3.14.6) and its post-install `tools/list` printed exactly the 8 tools |
| FR-002 registered only through the launcher; exactly the allowlist | PASS | `config/openclaw.json#qualys-mcp`; `test_stdio_launch_lists_only_allowlisted_tools` (stdio launch of the registered command); `test_tools_list_equals_allowlist`; `test_generic_tool_cannot_be_called`; `test_registration_must_use_launcher` |
| FR-003 write guard and module allowlist forced | PASS | `test_write_guard_and_module_allowlist_forced` checks the package's import-time `_DENY_WRITE`/`_ALLOWED_MODULES` after env overrides |
| FR-004 refuse to start on version or surface mismatch | PASS | `test_version_pin_enforced`; the launcher asserts the final list equals the allowlist |
| FR-005 credentials only from the OS keyring; env credentials stripped | PASS (macOS) / NOT RUN (Linux) | `test_credentials_stripped_and_cli_pinned`; `test_plaintext_password_and_env_secret_fail`; keyring measurements in section 4 |
| FR-006 skill with three workflows from the approved inventory | MOCK-ONLY | `workspace/skills/qualys-network-assessment/SKILL.md`; `test_netbox_export`, `test_nautobot_export`, `test_pyats_testbed`, `test_end_to_end_report_from_tool_responses` |
| FR-007 bounded reads; truncation visible | MOCK-ONLY | `test_scan_coverage_argv_is_fixed_and_bounded`; `test_warning_id_min_marks_incomplete`; `test_mcp_truncation_marker`; `test_pagination_warning_survives_the_package` |
| FR-008 shared deterministic assessment logic | PASS | `mcp-servers/qualys-mcp/qualys_assess.py`, used by `scripts/qualys_netclaw.py report` and the tests |
| FR-009 admin guide, including keyring after restart | PASS (doc) | `docs/QUALYS.md` ("After a restart", troubleshooting, operating without AI) |
| FR-010 offline contract suite | PASS | `tests/qualys`, 45 tests; section 3 |
| FR-011 "mock-tested, not live-validated" label | PASS | skill, `docs/QUALYS.md`, catalog description, README, this file, `docs/releases/2.0.5.md`; `VALIDATION_LABEL` in every report |

| SC | Status | Evidence |
|---|---|---|
| SC-001 `tools/list` equals the 8-tool allowlist over stdio | PASS | `test_stdio_launch_lists_only_allowlisted_tools`; installer post-check; `check-server-startup.py --only qualys-mcp` exit 0 |
| SC-002 findings and controls map to the right device; each coverage state distinct | MOCK-ONLY | `test_known_finding_matched_to_correct_device_with_cve`, `test_failed_control_matched_to_correct_device`, `test_assessed_no_findings_requires_recent_scan`, `test_stale_assessment`, `test_inventory_presence_is_not_assessment`, `test_unmatched_device`, `test_hostname_conflict_is_unmatched`, `test_control_passed_distinct_from_not_assessed`, `test_no_approved_policy_is_not_configured` |
| SC-003 suite passes offline; reconcile and spec gates | PASS, with one pre-existing exception | `reconcile-mcp.py` exits 1 only on the `startup` surface, from 25 servers missing local modules (`fastmcp_tasks`, `networkx`, `tweepy`, `pytz`). The same 25 lines appear on an unmodified `main` checkout in this environment, and `qualys-mcp` is not among them. Every other surface passes, including `skill-limits` |

### Required scenarios (issue #394)

| Scenario | Tests |
|---|---|
| Pagination: truncation and `id_min` | `test_warning_id_min_marks_incomplete`, `test_device_on_later_page_is_unknown_not_unmatched`, `test_mcp_truncation_marker`, `test_pagination_warning_survives_the_package` |
| Unmatched devices | `test_unmatched_device`, `test_hostname_conflict_is_unmatched`, `test_device_without_ip_is_unmatched` |
| Permission denial | `test_permission_denial_reported_once_and_not_visible`, `test_permission_denial_through_the_package`, `test_permission_denied_report_exits_nonzero_once` |
| Service failure, reported once | `test_service_failure_once_never_a_pass`, `test_service_failure_through_the_package`, `test_live_report_through_stub_cli_and_single_failure` |
| Stale assessments | `test_stale_assessment`, `test_stale_compliance_and_error_rows` |
| Empty response is never a pass | `test_empty_response_is_never_a_pass`, `test_empty_response_through_the_package`, `test_empty_inventory_is_a_failure_not_a_pass` |
| Routers, switches and firewalls first | `test_routers_switches_firewalls_first` |

## 3. Gates

Exit codes were read with `cmd >/dev/null 2>&1; echo $?`, never through a pipe.

| Command | Exit |
|---|---|
| `python3 scripts/run-contract-tests.py --suite qualys --prepare` | 0 (PASS; NEEDS_LIVE_CREDENTIALS: `QUALYS_PROFILE`) |
| `python3 scripts/run-contract-tests.py --suite qualys` | 0 |
| `bash tests/qualys/run-tests.sh` (contract env, Python 3.12.12) | 0 (test_assess 22, test_admin 9, test_launcher 14) |
| `python3 scripts/reconcile-mcp.py` | 1 (startup surface only; identical to `main`; see SC-003) |
| `python3 scripts/reconcile-mcp.py --surface skill-limits` | 0 |
| `python3 scripts/reconcile-mcp.py --surface docs` / `catalog` / `portability` / `dependencies` | 0 / 0 / 0 / 0 |
| `python3 scripts/check-server-startup.py --only qualys-mcp` | 0 |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/build-catalog.py --check` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 (120 components, 246 skills) |
| `python3 scripts/verify-inventory-counts.py` | 0 |
| `pytest tests/unit/test_mcp_env_defaults.py` | 0 (10 passed, 1 skipped) |
| `pytest tests/test_setup_catalog.py` | 0 (2 passed) |
| `pytest tests/test_readme_traceability_210.py` | 0 (3 passed) |
| `pytest tests/unit/test_plan_steps_routing.py` | 0 (9 passed) |
| `node --check ui/netclaw-visual/server.js`; `bash -n scripts/lib/install-steps.sh` | 0; 0 |

The pytest runs used a scratch Python 3.12 venv with pytest, because the system interpreter has no pytest.

## 4. Keyring measurements (macOS, this host)

| Check | Result |
|---|---|
| `scripts/qualys-admin.sh diagnose --keyring-selftest` with the real HOME | PASS: store, read back from a new process, delete |
| Store with `keyring` in one process, resolve via `qualys-cli` config in a fresh process, then delete | store 0, resolve matched, delete 0, empty after delete; the temporary `~/.config/qualys-cli` was removed afterwards |
| Same with a temporary HOME | The macOS keychain call hung (no unlocked keychain for that HOME). This became the documented "locked or missing keyring" failure, and `_venv_run` now ends with exit 124 and a keyring message instead of hanging |
| Survives a reboot | NOT RUN. A macOS login keychain normally persists across a reboot; not measured here |
| Linux (Secret Service / headless) | NOT RUN. A headless Linux service account typically has no unlocked Secret Service; `docs/QUALYS.md` documents the options. Owner decision open (section 6) |

No Qualys password was entered anywhere. The self-test value is a random throw-away string that is never printed.

## 5. Live verification

Nothing ran against a live Qualys platform. The opt-in live check is declared in `tests/contract-suites.json`:
`QUALYS_PROFILE` set and `scripts/qualys-admin.sh diagnose --live` (a read-only `qualys-cli doctor`). It reported
NEEDS_LIVE_CREDENTIALS. The acceptance steps for an owner with a subscription are in `docs/QUALYS.md` ("Live
acceptance check") and `quickstart.md`.

Tested platform coverage is fixture-only: Cisco IOS-XE (router), NX-OS (switch), ASA (firewall), Arista EOS
(switch) and AireOS (wireless controller), for both VM and PC. Every cell is labelled mock-tested in `docs/QUALYS.md`.

## 6. Open items and owner decisions

1. **Live validation.** It needs a read-only Qualys user with VM and PC API access and at least one scanned network device.
2. **Headless Linux keyring.** Choose between a Secret Service with an unlocked keyring for the service account, a
   file keyring (`keyrings.alt`, encrypted), or accepting `QUALYS_PASSWORD` from the private env file. The last
   option contradicts the issue's keyring requirement and is not implemented.
   **Decided 2026-12-12:** no env-password fallback; keyring only (unlocked Secret Service on headless hosts).
3. **Policy IDs.** `QUALYS_PC_POLICY_IDS` has to be set by an administrator. No `pc_policy_list` tool is exposed by design (R6).
4. **Upstream requests (optional).** A per-tool disable switch in `qualys-cli-mcp` would remove the need to prune
   tools in the launcher. PyPI provenance attestations would allow verifying the release.
