# Verification

## Offline
- `tests/n2n/test_protected_analysis_device_251.py`: 21 passed. The command set is fixed, sorted and the same in both places; 11 refused argument shapes; v1 still refuses anything but `show version`; the v3 adapter widens only the command and restores the v1 policy; the v3 broker differs from v1 only in its policy lines; device and combined bindings; no binding without the v3 adapters; one-device testbed; testbed pin; v1 refuses the combined runtime; the prompt names the commands only for device analyses; exactly two Unicon manifests, restored afterwards.
- Protected, HA, named-access and enterprise suites: 2,455 passed. `scripts/lib/protected_pyats.py` and `scripts/protected-tool-broker.py` unchanged from main.

## Live, 2026-12-19, GCP e2-standard-4, Ubuntu 24.04, x86_64

`labs/foundry/qualify_service.py --device-config` (prepared by `labs/foundry/prepare_device.py`): real Border and member `ProtectedOperations`, named accounts, the production `DockerExecutor`, Foundry `gpt-oss-120b-dz`, guard `sha256:200fed16…`. Device: the workshop Cisco CSR1000v (`poc-1kv`, IOS-XE 17.3.5), read-only, over an SSH reverse tunnel from the owner's VPN. pyATS/Unicon/Genie 25.2 in an isolated venv.

| Scenario | Operations | Observed |
|---|---|---|
| concurrent | alice `bfcaa698-…`, bob `ed805cba-…` | Two named operators at the same time. **Alice (cross-integration):** `show ip route` on the device (parsed), then `subnet_calculator` on the connected network it returned (10.0.0.0/20); answer matched the evidence. **Bob (device-centric; his scope excludes the calculator):** `show version` and `show ip interface brief` (both parsed); answer reported version 17.3.5 and the up interface. Both completed, 3 model calls each, receipts verified and acknowledged. Bob could not read Alice's analysis (`operation_not_found`) or use her grant (`unknown_grant`). Audit 21 records, valid chain. 88 s. |
| revoke | alice `281df8a1-…` | The owner revoked the grant after the first device read (26 s). Stopped with `grant_revoked`; the signed receipt carries the `show ip route` evidence. Audit 7 records, valid. |
| before the fixes | 4 operations | `native_dependency_source_changed`, then a hostname mismatch at login: each stopped with `step_outcome_unknown`, no replay. See research.md. |

Evidence is kept privately under `~/.local/share/netclaw/spec251-20261219/`; a scan found no Foundry key and no device password. The device credential on the VM was shredded.
