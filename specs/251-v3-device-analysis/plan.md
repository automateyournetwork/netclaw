# Plan

1. `protected_analysis.py`: `V3_SHOW_COMMANDS`, `validate_device_read`, per-tool `validate_step_arguments`, `pyats_policy_revision`.
2. v3 adapter pair in `scripts/`; `invoke_pyats(..., analysis=True)`.
3. `protected_docker.py`: optional `analysis_adapter_sha256`, the combined field set, `analysis_tool_contract_digest`, `analysis_devices`, `analysis_binding`, generalized `validate_analysis_bindings`, catalog, per-tool dispatch, prompt.
4. Tests: `tests/n2n/test_protected_analysis_device_251.py`.
5. Lab: `labs/foundry/prepare_device.py`; `qualify_service.py --device-config`.
6. Live: GCP x86_64 member, workshop CSR1000v over an SSH reverse tunnel from the owner's VPN, Foundry gpt-oss-120b.
7. Docs; release 2.1.28.

## Tasks
- [x] Fixed v3 command set and policy
- [x] Separate pinned v3 adapter; v1 adapter unchanged
- [x] Device and combined bindings; v1 refuses the combined runtime
- [x] Linux x86_64 Unicon manifest qualified for v3
- [x] 21 tests
- [x] Live: concurrent device-centric and cross-integration analyses; revocation
- [ ] Other platforms, multi-device testbeds, NetBox in v3 (later)
