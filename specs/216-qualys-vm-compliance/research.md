# Research: Qualys VM and Policy Compliance for network devices (spec 216, issue #394)

**Date**: 2026-12-11 | **Validation**: mock-tested, not live-validated (no Qualys subscription or credentials were available)

## R1. Is `qualys-cli-mcp` official, licensed and maintained?

Inspected from PyPI JSON metadata and the downloaded wheels, unpacked in a scratch directory and imported
only from an isolated scratch venv (`python -I`). Nothing was installed into a shared interpreter.

| Question | Finding |
|---|---|
| Publisher | **Qualys, Inc.** `Author-email: Qualys <support@qualys.com>`; maintainers Andrew Nelson and Balaji Venkatesan, both `@qualys.com`; homepage `https://www.qualys.com`; dependency `qualys-cli` has the same author and `Copyright (c) 2026 Qualys Inc` in its MIT licence. Official vendor package, not community. |
| Licence | MIT (`License-Expression: MIT`, both packages). Compatible with NetClaw. |
| Maintenance | `qualys-cli-mcp`: 9 releases 0.1.0 (2026-07-08) to **1.0.0 (2026-12-09)**; `qualys-cli`: 16 releases to 1.0.0 (2026-12-09). Classifier `Development Status :: 5 - Production/Stable`. No public source repository or issue tracker is linked (homepage only), so support is through Qualys support. |
| Python | `Requires-Python >=3.11` (NetClaw's floor is 3.10, so the component venv needs 3.11+; the installer preflight records this). |
| Dependencies | `fastmcp>=3.4.10,<4`, `mcp>=1.30,<2`, `authlib`, `cryptography>=50`, `joserfc`, `pyjwt`, `qualys-cli` (which adds `httpx`, `keyring>=24`, `typer`, `xmltodict`, `pyyaml`, `rich`, `brotli`, `zstandard`). fastmcp 3 / mcp 1.x conflict with NetClaw's FastMCP 4 runtimes, so a **dedicated venv is mandatory** (Constitution XV). Resolved set (74 packages) pinned in `config/python-components/qualys.txt`. |
| Artifacts | `qualys_cli_mcp-1.0.0-py3-none-any.whl` sha256 `fb6050762b566354896fc8a85c5c9a30eb26927720aabb08bb08e9219e7a20cc`; `qualys_cli-1.0.0-py3-none-any.whl` sha256 `b14979ebc2b67dd9805edb63b8de21783d2773484deaaad1d760bd80f4bb8aca`. PyPI shows no attestation/provenance for either file. |
| Architecture | `qualys_mcp/server.py` (1,412 lines) + `tools.py` (454): FastMCP server that runs the `qualys-cli` binary as a subprocess with an argv list (never a shell), adds validation, redaction, response-size truncation, retries and an append-only audit log (`~/.config/qualys-cli/mcp-audit.jsonl`, 0600). |

**Decision**: the package meets the publisher/licence/maintenance requirement. Use it natively; do not build a REST adapter.

## R2. Tool list (verified, not taken from the README)

Importing the package in the scratch venv and calling `mcp.list_tools()` returned **24 tools**:
`qualys_cli`, `qualys_cli_help`, `qualys_status`, `vm_scan_list`, `vm_host_list`, `vm_host_detection`,
`vm_detection_stats`, `vm_kev_qids`, `vm_kb_by_cve`, `vm_kb_by_qid`, `pc_posture_list`, `pm_job_list`,
`pm_patch_list`, `was_finding_list`, `tc_connector_list`, `tc_cdr_findings`, `cs_image_vulns`,
`cs_k8s_namespace_list`, `cs_k8s_pod_list`, `csam_riskiest_assets`, `csam_asset_count`, `ca_agent_list`,
`etm_finding_list`, `etm_asset_list`.

`qualys_cli(command)` takes a free-form command string for any of ~273 endpoints, including `vm scan launch`,
`pc scan launch`, `ca agent uninstall`, `asset ip add`, `user create`, `sub import`. **There is no option to
disable a tool.** The only way to keep it out of the model's reach is to start the server through a launcher
that removes it (R5).

## R3. Write guard

`QUALYS_MCP_DENY_WRITE=1` is read at import time. It uses a default-deny classifier: a command is a read only
when its action verb is in a positive read-verb list and no mutating verb (`launch`, `create`, `delete`,
`cancel`, `update`, `import`, `activate`, `uninstall`, `purge`, `add`, `remove`, `generate`, ...) appears
anywhere. Unknown verbs, wrappers (`watch`, `batch`, `query`) and local mutators (`configure`, `cache`,
`rotate-jwt`) are writes. `QUALYS_MCP_ALLOWED_MODULES` restricts the first token to a module list; both are
applied to curated tools and the pass-through alike, inside the package's single runner `_run_qualys_cli`.
Tested in `tests/qualys/test_launcher.py` (`vm scan launch`, `pc scan launch` denied; `was`, `ca` blocked).

The guard is a floor, not the boundary: NetClaw's allowlist (R5) is the boundary, and the guard still stops
any write the remaining tools could be steered into. Note: `qualys_status` runs the top-level `doctor`
command, so the module allowlist is `vm,pc,doctor`.

## R4. Can the curated tools serve the three workflows? (adapter justification)

| Workflow need | Curated tool | Gap |
|---|---|---|
| VM findings per device: QID, severity, status, observation time | `vm_host_detection(ips, ..., status, limit)` | none |
| CVE where present | detections carry no CVE (Qualys API doc); `vm_kb_by_qid` returns `CVE_LIST` | none (join in the skill/library) |
| PC failed controls, policy, status, last assessment time | `pc_posture_list(policy_id, limit)`; output has `STATUS`, `EVALUATION_DATE`, `POSTURE_MODIFIED_DATE`, glossary `CONTROL_LIST` (`STATEMENT`, `CRITICALITY`), `HOST_LIST` (`IP`, `DNS`, `LAST_COMPLIANCE_SCAN_DATETIME`) | needs approved policy IDs (configuration, R6); no host or status filter, so large policies page (bounded, truncation reported) |
| **Coverage: "assessed, no findings" vs "not assessed" vs "stale"** | `vm_host_list(ips)` returns presence only. The Qualys host list API at its default `details=Basic` returns ID, IP, tracking method, DNS, NetBIOS, OS, **without** `LAST_VULN_SCAN_DATETIME` / `LAST_VM_SCANNED_DATE` (those need `details=All`, which neither the tool nor the CLI's `vm host list` exposes). `vm_host_detection` omits hosts with no matching detections. | **No curated tool can prove that a host with zero findings was scanned, or when.** |

Without a scan time, NetClaw would have to report a clean device as either "no findings" (treating an empty
response as a pass, forbidden by the issue) or "unknown" for every clean device (useless). The generic
`qualys_cli` could run `vm host detection --show-igs`, but it must never be exposed.

**Decision**: one thin, read-only adapter tool, `netclaw_vm_scan_coverage(ips, limit)`, registered by the
launcher. It runs one **fixed** argv through the package's own `_run_qualys_cli` (so the write guard, module
allowlist, redaction, truncation, retries and audit log all apply):
`vm host detection --ips <validated> --qids 45038 --show-igs --no-show-results --status New,Active,Re-Opened,Fixed --limit <≤200>`.
QID 45038 ("Host Scan Time") is an information-gathered detection a scanner-based VM scan records on every
host it scans, so each scanned host returns one small record carrying the host-level `LAST_VM_SCANNED_DATE`,
`LAST_SCAN_DATETIME` and `LAST_VM_AUTH_SCANNED_DATE`. Inputs are validated (digits, dots, commas, slash,
dash only; ≤50 IPs per call). **Live-validation caveat**: that QID 45038 is returned for network devices in
every subscription is from Qualys documentation and practice, not tested here; a host missing from this
result is reported "not assessed / not visible", never clean, so the failure mode is conservative.

The second NetClaw tool, `netclaw_qualys_scope()`, makes no API call: it returns the approved policy IDs, stale
windows, allowlist and pinned version so the skill does not need the user to supply them.

A REST adapter was rejected: it would duplicate the vendor's auth, retry, pagination and redaction code and
lose vendor support.

## R5. NetClaw-side allowlist

`config/qualys-policy.json` lists 8 allowed tools (6 upstream + 2 NetClaw) and names all 18 denied upstream
tools with a reason. `mcp-servers/qualys-mcp/netclaw_qualys_server.py`:

1. forces `QUALYS_MCP_DENY_WRITE=1` and `QUALYS_MCP_ALLOWED_MODULES=vm,pc,doctor` before import;
2. pins `QUALYS_CLI_PATH` to the `qualys-cli` next to the venv interpreter (the package otherwise takes the
   first `qualys-cli` on `PATH`);
3. removes `QUALYS_PASSWORD` / `QUALYS_TOKEN` from the environment (they override the keyring in qualys-cli);
4. refuses to start if `qualys-cli-mcp` or `qualys-cli` is not the pinned 1.0.0;
5. removes every non-allowlisted tool, **including tools a future release adds** (default deny, logged);
6. refuses to start unless the final `tools/list` equals the allowlist exactly.

DefenseClaw tool allow/deny remains available as a third, client-side layer (documented in docs/QUALYS.md).

## R6. Policy Compliance scope

`pc_posture_list` needs a policy ID. Listing policies needs `pc policy list`, which only the generic tool can
run. Rather than add a second adapter, the administrator approves the network-device policies once in
`QUALYS_PC_POLICY_IDS` (comma-separated, discovered with `qualys-cli pc policy list` per docs/QUALYS.md). This
also keeps NetClaw from reporting on server/workstation policies. With none configured, the skill reports PC
as `not_configured`, never as passed.

## R7. OS-keyring credential model

`qualys-cli configure` stores the password with `keyring.set_password("qualys-cli-<profile>", <username>, pw)`
and the username/URL in `~/.config/qualys-cli/config.toml` (0600). Resolution order in `config.get_profile`:
`QUALYS_PASSWORD` env, then the keyring, then a plaintext `password` key in `config.toml`. Two hazards found in
source:

- **Silent plaintext fallback**: if the keyring is unavailable when `configure` runs, `save_profile` writes the
  password into `config.toml` (it warns, but succeeds).
- **Silent miss after restart**: `_kr_get` swallows every keyring exception and returns `""`. On Linux a Secret
  Service collection is locked until the user logs in (PAM unlock); a service account that runs NetClaw from a
  lingering systemd user unit after a reboot therefore gets an empty password and a generic auth failure.

NetClaw's response: the launcher removes env credentials; `scripts/qualys-admin.sh diagnose` reports the
keyring backend, whether the credential is present (never its value), the plaintext fallback, the file mode,
env/`.env` credentials and the registration; `--keyring-selftest` stores, reads from a new process and
deletes a dummy entry. macOS (login keychain) was exercised with the self-test on the build host (see
verification.md). A real Linux service-account reboot was **not** exercised.

This is the issue's requested model. It deviates from NetClaw's usual "secrets in `~/.openclaw/.env`" pattern
on purpose: the package's own guidance and the issue both require the keyring, and `QUALYS_PASSWORD` in `.env`
would silently take precedence. Whether to allow an env fallback for headless Linux is an owner decision
(spec.md, Open decisions).

## R8. Pagination and truncation

`qualys-cli` follows the Qualys `<WARNING><URL>...id_min=...` next-page link until `--limit` rows are collected,
and keeps the **last** page's WARNING in the output when more remain (`paging.py:_merge_into`). The MCP layer
adds `_truncated` when a response exceeds `QUALYS_MCP_MAX_RESPONSE` (800 kB). NetClaw treats either as
incomplete and reports the `id_min` resume point; a device that could be on a later page is `unknown`, not
`unmatched` (tests: `Pagination` in `test_assess.py`, `test_pagination_warning_survives_the_package`).

## R9. Failure signals

`qualys-cli` exit codes: 3 auth (401/403 → `auth_error`), 4 not found, 5 rate limit, 6 timeout, 7 server error;
the MCP returns `exit_code -1` for its own timeout and an `error` string for blocked commands. NetClaw maps them
to `permission_denied` → device state `not_visible`, `blocked_by_policy`, and `service_failure` → `unknown`,
records each **once** per service and counts affected devices. The admin CLI stops calling a service after its
first failure.

## R10. Platform coverage

Qualys documents authenticated VM and PC support per technology in the Authentication Technologies Matrix
(Cisco IOS/IOS-XE/NX-OS/ASA, Juniper Junos, Palo Alto PAN-OS, Fortinet FortiOS, Arista EOS, Check Point among
others), with separate support for VM vs PC per technology. **None was verified here.** The fixtures model
Cisco IOS-XE (router), NX-OS (switch), ASA (firewall), Arista EOS (switch) and AireOS (wireless controller).
docs/QUALYS.md carries the tested-coverage table with every cell labelled mock-tested.

## Alternatives considered

| Option | Rejected because |
|---|---|
| Register `qualys-cli-mcp` directly with a DefenseClaw deny of `qualys_cli` | DefenseClaw is optional; the issue requires NetClaw to allowlist independently. |
| Build a REST/XML adapter | The vendor package already handles auth, retry, pagination and redaction; issue says not to. |
| Expose `qualys_cli` with the write guard | Guard is verb-based; the tool still reaches every module and leaks the full command surface to the model. Forbidden by the issue. |
| Add `pc_policy_list` adapter | Avoided: admin-approved policy IDs serve the workflow with no extra API surface (R6). |
