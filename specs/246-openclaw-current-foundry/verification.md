# Verification

## Offline
- `tests/n2n/test_protected_foundry_current_246.py`: 34 passed.
- `tests/n2n/test_protected*.py tests/n2n/test_ha_*.py` (with `pytest-asyncio`, repo paths on `PYTHONPATH`): 1,729 passed, 0 failed.
- `tests/n2n` (whole directory): 3,869 passed, 18 skipped, 18 failed. 17 of the failures need `chromadb` (replication tests for the RAG MCP server), which is not in the test venv. The other, `test_native_mcp_bounded_full_range_and_independent_arithmetic`, passes when run alone, so its failure in the full run is timing under load. None involve this change.
- `tests/enterprise-compat`: 56 passed (the registry-state assertion is updated for this release).
- `scripts/enterprise-compat.py validate` and `scripts/verify-spec-artifacts.py`: pass.

## Live, 2026-12-19, GCP e2-standard-4, Ubuntu 24.04, x86_64, Docker 29.1.3 (containerd image store)

Driven by `labs/foundry/qualify_member.py run`, which calls the production `DockerExecutor.run`. Approval signature, enrollment and HUD are not exercised; they are unchanged.

| Component | Pin |
|---|---|
| Agent | official OpenClaw 2026.12.16 image `sha256:2a724937…` (amd64) |
| Relay | `specs/171-execution-parity/qualification/Dockerfile.relay`, `sha256:c110bf1c…` |
| Guard | `labs/foundry/Dockerfile.guard` from this branch, `sha256:0d788426…`; DefenseClaw 1.0.4 gateway; policy manifest `855b71de…` |
| Guard config | the qualified R04A hosted config with only its three model strings set to `openai/<deployment>` |
| Tool | subnet calculator patched by `scripts/apply-subnet-summary.py` (source `582f3203…`), isolated venv, binding frozen by `scripts/protected-mcp-profile.py` |
| Model | Foundry `gpt-oss-120b` (version 3) on a DataZoneStandard deployment, 50K TPM, API key in `guard.env` only |

Result, operation `4c78bc9c-…`:

| Check | Observed |
|---|---|
| Admission | profile `hosted-foundry-gpt-oss-120b-dz`, revision `68c10f6e…`, runtime 2026.12.16 |
| Provider calls | 2 of 2 allowed, both 200 (fence receipt); DefenseClaw `mode=action`, PRE-CALL inspection on each |
| Tool | one `subnet_calculator {"cidr":"192.0.2.0/26"}`, approved by the owner gate, `independent_verification: true` |
| Answer | `/26`, mask 255.255.255.192, 64 addresses, 62 usable (`.1`–`.62`), broadcast `.63`, from the tool output |
| Agent containment | read-only root, all capabilities dropped, no-new-privileges, isolated network, uid 1001, 4 GiB, 256 pids, environment names allowlisted |
| Cleanup | no container left running |
| Secrets | the Foundry key is in no evidence file; the guard log shows the `api-key` header only as `[empty]` |
| Time | 42 s |

Earlier runs in the same session were refused upstream with HTTP 429: GlobalStandard capacity 1, then GlobalStandard peak-load limits (see research.md). The fence counted each refused call, and the agent's retry was stopped by the call limit. No run produced a tool effect without the gate.

Token spend: under 20K tokens in total, a fraction of a cent.

## Not verified
Entra keyless auth, Model Router, other MCP kinds, arm64, the HA cluster path, contract v3 multi-user (AC28).
