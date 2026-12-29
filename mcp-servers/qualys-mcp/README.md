# qualys-mcp — official Qualys MCP behind a NetClaw allowlist (spec 216)

**Status: mock-tested, not live-validated.**

NetClaw does not vendor Qualys code. This directory holds the launcher, the assessment library and the pinned
requirements; the installer component `qualys` installs the official PyPI packages into `.venv/` here.

| | |
|---|---|
| Upstream | [`qualys-cli-mcp`](https://pypi.org/project/qualys-cli-mcp/) 1.0.0 + `qualys-cli` 1.0.0 — Qualys, Inc., MIT |
| Runtime | dedicated venv, Python 3.11+, pins in `config/python-components/qualys.txt` (fastmcp 3 / mcp 1.x) |
| Transport | stdio |
| Registered command | `.venv/bin/python -u mcp-servers/qualys-mcp/netclaw_qualys_server.py` (key `qualys-mcp`) |
| Policy | `config/qualys-policy.json` |
| Credentials | OS keyring via `qualys-cli configure` (never `.env`, never the registration) |
| Skill | `workspace/skills/qualys-network-assessment/SKILL.md` |
| Admin guide | `docs/QUALYS.md` |

## Files

- `netclaw_qualys_server.py` — launcher. Forces `QUALYS_MCP_DENY_WRITE=1` and `QUALYS_MCP_ALLOWED_MODULES=vm,pc,doctor`,
  pins `QUALYS_CLI_PATH` to the venv's `qualys-cli`, strips `QUALYS_PASSWORD`/`QUALYS_TOKEN`, refuses other package
  versions, removes every non-allowlisted tool (default deny for tools a future release adds), adds two NetClaw tools,
  and refuses to start unless `tools/list` equals the allowlist.
- `qualys_assess.py` — standard-library assessment logic (states, failures once, truncation, identity checks), used by
  `scripts/qualys_netclaw.py report` and the tests.
- `requirements.txt` — the two pinned packages.

## Tools (8)

| Tool | Origin |
|---|---|
| `qualys_status`, `vm_host_list`, `vm_host_detection`, `vm_kb_by_qid`, `vm_kb_by_cve`, `pc_posture_list` | upstream, unchanged |
| `netclaw_vm_scan_coverage(ips, limit)` | NetClaw: fixed `vm host detection --qids 45038 --show-igs` through the package's runner (last VM scan time per IP) |
| `netclaw_qualys_scope()` | NetClaw: approved policy IDs, stale windows, allowlist; no API call |

Never exposed: `qualys_cli`, `qualys_cli_help` and 16 other upstream tools (see the policy file for each reason).

## Environment

| Variable | Default | Notes |
|---|---|---|
| `QUALYS_PROFILE` | `default` | qualys-cli profile in the OS keyring |
| `QUALYS_PC_POLICY_IDS` | empty | approved network-device policy IDs; empty = PC not configured |
| `QUALYS_VM_STALE_DAYS` / `QUALYS_PC_STALE_DAYS` | 30 / 30 | stale windows |
| `QUALYS_MCP_DENY_WRITE` / `QUALYS_MCP_ALLOWED_MODULES` | forced `1` / `vm,pc,doctor` | set by the launcher regardless |
| `QUALYS_MCP_TIMEOUT`, `QUALYS_MCP_MAX_RESPONSE`, `QUALYS_MCP_AUDIT_LOG` | 120 s, 800000 B, `~/.config/qualys-cli/mcp-audit.jsonl` | upstream tuning |

## Install and check

```bash
./scripts/install.sh --components qualys
mcp-servers/qualys-mcp/.venv/bin/qualys-cli configure --profile default   # as the NetClaw account
scripts/integrations/qualys-admin.sh policy-check
scripts/integrations/qualys-admin.sh diagnose --live
```

Tests: `python3 scripts/dev/run-contract-tests.py --suite qualys --prepare`, then run the suite (see `tests/qualys/run-tests.sh`).
