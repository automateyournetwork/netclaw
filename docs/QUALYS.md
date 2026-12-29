# Qualys VM and Policy Compliance for network devices

**Spec 216 · NetClaw 2.0.5 · Status: mock-tested, not live-validated.** Every workflow was exercised against
mocked responses of the real `qualys-cli-mcp` package; none has been run against a Qualys subscription. Treat
results as unvalidated until you have run the [live acceptance check](#live-acceptance-check) on your own
subscription.

This guide is written so an administrator can install, operate and troubleshoot the integration **without AI**.

## What it does

NetClaw answers three questions in ordinary chat, using its approved inventory (NetBox, Nautobot or the pyATS
testbed) automatically:

1. *Which of our known network devices have vulnerabilities?* — device, QID, CVE where Qualys has one, severity,
   status and observation time (Qualys VM/VMDR detections).
2. *Which routers, switches or firewalls fail our configuration policies, and why?* — device, policy, failed
   control, status and last assessment time (Qualys Policy Compliance posture).
3. *Which devices lack a recent assessment?* — each device per assessment type is `assessed`, `stale`,
   `not_assessed`, `unmatched`, `not_visible` (permissions) or `unknown` (outage or incomplete result).

It never launches scans, changes policies, adds exceptions or remediates.

## How it is built

```
skill qualys-network-assessment ──► qualys-mcp (stdio)
                                     mcp-servers/qualys-mcp/netclaw_qualys_server.py   ← NetClaw launcher
                                       └ qualys-cli-mcp 1.0.0 (official, Qualys, MIT)   ← in .venv, pinned
                                           └ qualys-cli 1.0.0 ──HTTPS──► Qualys API (Basic auth for VM/PC)
                                                └ password from the OS keyring
```

Safety layers, from the outside in:

| Layer | What it enforces |
|---|---|
| NetClaw allowlist (`config/qualys-policy.json`) | Only 8 tools exist. The generic `qualys_cli` command tool, `qualys_cli_help` and 16 other upstream tools are removed. Tools a future release adds are removed by default. The server refuses to start unless its tool list equals the allowlist. |
| Package write guard | `QUALYS_MCP_DENY_WRITE=1` forced: any command whose verb is not a known read is refused. |
| Package module allowlist | `QUALYS_MCP_ALLOWED_MODULES=vm,pc,doctor` forced. |
| Version pin | The launcher refuses any `qualys-cli-mcp` / `qualys-cli` other than 1.0.0. |
| Least-privilege Qualys user | Reader-level account, API access, scoped to the network device asset groups. |
| DefenseClaw (optional) | `defenseclaw tool allow qualys-mcp <tool>` for the 8 tools; leave everything else blocked. |

The 8 tools: `qualys_status`, `vm_host_list`, `vm_host_detection`, `vm_kb_by_qid`, `vm_kb_by_cve`,
`pc_posture_list` (upstream, unchanged) and two NetClaw tools: `netclaw_vm_scan_coverage` (a fixed read of the last
VM scan time per IP, needed because no upstream tool proves that a device with zero findings was scanned) and
`netclaw_qualys_scope` (local settings, no API call). Why each upstream tool is or is not exposed is recorded in
`config/qualys-policy.json`; the evaluation is in `specs/216-qualys-vm-compliance/research.md`.

## 1. Prepare a least-privilege Qualys account

In Qualys (Users → New User), ask your Qualys administrator for:

- role **Reader** (no scan, no remediation, no policy edit rights);
- **API access** enabled;
- **VM/VMDR** and **Policy Compliance** module access;
- asset-group scope limited to the groups that hold your routers, switches and firewalls.

Anything this account cannot see is reported as `not_visible`, never as clean. Verify the exact role names in
your subscription; they are not validated by NetClaw.

## 2. Install

```bash
./scripts/install.sh --components qualys        # or pick "Qualys VM & Policy Compliance" in the setup TUI
```

This creates `mcp-servers/qualys-mcp/.venv` (Python 3.11+), installs the two pinned packages under
`config/python-components/qualys.txt`, then runs `scripts/integrations/qualys-admin.sh policy-check`, which starts the launcher
in-process and confirms its tool list equals the allowlist. No credential is read or written by the installer.

## 3. Store the credential in the OS keyring

Run this **as the operating-system account that runs NetClaw (the OpenClaw gateway)**, in a normal login session,
with that account's real `HOME`:

```bash
mcp-servers/qualys-mcp/.venv/bin/qualys-cli configure --profile default
```

It asks for the username and password, detects your Qualys platform from the username, writes
`~/.config/qualys-cli/config.toml` (mode 0600, username and URLs only) and stores the password in the OS keyring
under service `qualys-cli-default`, account `<username>`.

Do **not** put `QUALYS_PASSWORD` or `QUALYS_TOKEN` in `~/.openclaw/.env` or the registration: qualys-cli prefers
environment credentials over the keyring, so the launcher removes them and `diagnose` fails if it finds them.

Then confirm:

```bash
scripts/integrations/qualys-admin.sh diagnose                     # offline checks, never prints a secret
scripts/integrations/qualys-admin.sh diagnose --keyring-selftest  # store / read from a new process / delete a dummy entry
scripts/integrations/qualys-admin.sh diagnose --live              # adds a read-only `qualys-cli doctor` against Qualys
```

### Platform notes

| Platform | Keyring backend | Behaviour |
|---|---|---|
| macOS | login Keychain | Unlocked at login. **Measured on the build host:** a password stored by one process was resolved by `qualys-cli` in a new process; after deletion qualys-cli silently got an empty password. With `HOME` pointing anywhere other than the account's real home, the Keychain call **blocked** waiting for a prompt (the diagnose probe times out after 30 s and says so). |
| Linux desktop | Secret Service (GNOME Keyring / KWallet) | Unlocked by PAM at graphical or SSH login when `pam_gnome_keyring` is configured. Not exercised by NetClaw. |
| Linux headless / WSL2 | Secret Service needs a D-Bus session and an unlocked collection | Not exercised by NetClaw. See *After a restart*. |

### After a restart

A restart is where keyring setups fail, and qualys-cli makes the failure quiet: it swallows keyring errors and
continues with an empty password, so the symptom is a generic authentication error. After every restart of the
NetClaw host:

1. `scripts/integrations/qualys-admin.sh diagnose` as the NetClaw account. Look at the `keyring backend ...; credential ...`
   line:
   - `present` → the credential is readable; continue with `--live`.
   - `absent` → the entry is gone or the profile username changed; run `configure` again.
   - `keyring error` / `timed out` → the keyring is locked or not reachable from this session.
   - `no usable keyring backend (fail.Keyring)` → no Secret Service at all; `configure` would have fallen back to
     a plaintext password in `config.toml` (diagnose reports that as FAIL).
2. **macOS**: log in to the account once after the reboot (or keep the login keychain unlocked); make sure the
   gateway runs as that user with its real `HOME`.
3. **Linux with a desktop or PAM-unlocked keyring**: log in once (SSH with `pam_gnome_keyring`, or the console)
   so PAM unlocks the collection; then restart the gateway so it inherits `DBUS_SESSION_BUS_ADDRESS`.
4. **Linux headless with a lingering `systemd --user` gateway**: nothing unlocks the collection at boot. Until an
   administrator logs in and unlocks it (for example `gnome-keyring-daemon --replace --unlock --components=secrets`
   reading the keyring password from the terminal, inside the user's `/run/user/<uid>/bus` session), Qualys
   answers are reported as one failure (`not_visible` / `unknown`), never as clean. Verify this procedure on your
   distribution before relying on it; NetClaw has not.
5. `scripts/integrations/qualys-admin.sh diagnose --live` must end `RESULT: OK` before you trust chat answers again.

Decided 2026-12-12: NetClaw offers **no** environment-password fallback. Qualys credentials stay in the OS keyring, as issue #394 requires; on a headless host the operator either unlocks a Secret Service collection for the service account (procedure above) or Qualys answers are reported as one `not_visible`/`unknown` failure.

## 4. Approve the compliance policies

`pc_posture_list` needs a policy ID, and only policies you approve for network devices should be reported:

```bash
mcp-servers/qualys-mcp/.venv/bin/qualys-cli --profile default pc policy list --format json --limit 100
```

Pick the IDs of your router/switch/firewall policies and set them (not a secret) in `~/.openclaw/.env`:

```
QUALYS_PC_POLICY_IDS=1001,1002
QUALYS_VM_STALE_DAYS=30
QUALYS_PC_STALE_DAYS=30
```

With no IDs set, Policy Compliance is reported as `not configured`, never as passing. Restart the gateway after
changing `.env`.

## 5. Operate without AI

```bash
scripts/integrations/qualys-admin.sh tools                       # the allowlist and why each other tool is denied
scripts/integrations/qualys-admin.sh policy-check                # allowlist vs the installed package (no API call)
scripts/integrations/qualys-admin.sh report --inventory devices.json --live --policy-ids 1001
scripts/integrations/qualys-admin.sh report --inventory testbed.yaml --live --json > qualys-report.json
```

`report --live` runs the same fixed read-only commands the MCP tools run, in batches of ≤50 IPs, stops calling a
service after its first failure, and prints each failure once. Inventory files: a JSON list of
`{name, ip, serial, platform, role}`, a NetBox or Nautobot `/api/dcim/devices/` JSON export, or a pyATS testbed
YAML. Exit code 1 means at least one failure or an empty inventory.

Direct read-only qualys-cli commands for spot checks (the write guard does not apply outside the MCP server, so
use only these read verbs):

```bash
Q=mcp-servers/qualys-mcp/.venv/bin/qualys-cli
$Q --profile default vm host detection --ips 10.0.0.1 --no-show-results --format json
$Q --profile default vm host detection --ips 10.0.0.1 --qids 45038 --show-igs --no-show-results --format json  # last scan time
$Q --profile default vm kb list --ids 316160 --format json
$Q --profile default pc posture list --policy-id 1001 --limit 200 --format json
```

Audit: every MCP tool call is appended to `~/.config/qualys-cli/mcp-audit.jsonl` (0600, secrets redacted).

### Reading the states

| State | Meaning | What to do |
|---|---|---|
| `assessed` | Matched by IP (and hostname when Qualys has one), assessed inside the window | — |
| `stale` | Last assessment older than the window | Check the scan schedule / authentication record |
| `not_assessed` | Qualys knows the IP but has no VM scan, or no posture for the policy | Add the device to a scan or policy |
| `unmatched` | No Qualys host for the IP, or the Qualys hostname conflicts with the inventory | Fix the IP/name in Qualys or the inventory |
| `not_visible` | Qualys refused (permission / module) | Check the account's role and asset-group scope |
| `unknown` | Outage, timeout, or truncated result | Re-run; narrow the batch; see the failure line |
| `not_configured` | PC only, no approved policy IDs | Section 4 |

Truncated results (`WARNING` with `id_min=...`, or `_truncated`) are printed as `INCOMPLETE` with the resume point.

## 6. Tested coverage by platform and assessment type

Qualys support for one platform or assessment type does not imply another; check the Qualys Authentication
Technologies Matrix (Qualys support article 000006761) for your versions. NetClaw's own evidence:

| Platform (role) | VM/VMDR detections | Policy Compliance posture | Coverage states | Evidence |
|---|---|---|---|---|
| Cisco IOS-XE (router) | mock-tested | mock-tested (failed + passed controls) | mock-tested | fixtures `tests/qualys/fixtures` |
| Cisco NX-OS (switch) | mock-tested (assessed, no findings) | mock-tested (all passed) | mock-tested | fixtures |
| Cisco ASA (firewall) | mock-tested (stale) | mock-tested (not assessed against policy) | mock-tested | fixtures |
| Arista EOS (switch) | mock-tested (known, not assessed) | mock-tested | mock-tested | fixtures |
| Cisco AireOS (wireless controller) | mock-tested | mock-tested (stale, evaluation error) | mock-tested | fixtures |
| Juniper Junos, Palo Alto PAN-OS, Fortinet FortiOS, Check Point | not tested | not tested | logic is platform-independent | — |

**Live-validated: none.** Authenticated scanning of network devices needs a Qualys authentication record per
technology (for Cisco see the Qualys "Cisco IOS authentication" documentation); that is configured in Qualys and is
outside NetClaw.

## Live acceptance check

With a read-only account and existing findings only (never launch a scan for this):

1. `scripts/integrations/qualys-admin.sh diagnose --live` → `RESULT: OK`.
2. Pick one device with a known existing detection and one with a known failed control.
3. `scripts/integrations/qualys-admin.sh report --inventory <file> --live --policy-ids <id>` → the detection and the failed
   control appear under the correct device, and a device you know has not been scanned is not `assessed`.
4. Ask the three chat questions; the answers must agree with the report.
5. Record the result in `specs/216-qualys-vm-compliance/verification.md` before removing the "mock-tested" label.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `refusing to start` in the gateway log | Package version changed, or tool list differs from the allowlist | Re-run the installer; review the new release before changing the pin |
| Every answer `not_visible` | 401/403: wrong password, locked keyring, or missing module rights | `diagnose`, then `diagnose --live` |
| `keyring error` / `timed out` | Keyring locked, or `HOME` is not the account's real home | *After a restart* |
| `plaintext 'password' in config.toml` | `configure` ran without a working keyring | Fix the keyring, re-run `configure`, confirm the key is gone |
| `INCOMPLETE` in reports | More hosts/rows than the bounded page | Smaller inventory batches; for PC, a narrower policy |
| PC `not_configured` | No `QUALYS_PC_POLICY_IDS` | Section 4 |
| Device `unmatched` but it is in Qualys | IP differs, or the Qualys DNS name conflicts with the inventory name | Correct the record; NetClaw does not guess |

## Upgrading the package

1. Read the upstream release notes; download the new wheels into a scratch directory and diff the tool list and
   the write-guard code.
2. Update `config/python-components/qualys.txt`, `mcp-servers/qualys-mcp/requirements.txt` and the versions in
   `config/qualys-policy.json` together; classify any new tool as allowed or denied with a reason.
3. Re-run the installer component, `scripts/integrations/qualys-admin.sh policy-check` and `bash tests/qualys/run-tests.sh`.
