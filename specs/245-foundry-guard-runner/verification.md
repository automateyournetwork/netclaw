# Verification

## Offline
- `pytest tests/n2n/test_protected_foundry.py tests/n2n/test_protected_provider.py tests/n2n/test_protected_ollama_guard_176.py tests/enterprise-compat`: 161 passed.
- `pytest tests/n2n/test_protected*.py`: 905 passed, 2 failed. The same 2 fail on main without this change (`test_real_fixed_bridge_consumes_ticket_and_refuses_unknown_method`, `test_native_mcp_discovery_over_uds_preserves_rebinding_defense`; both start real local processes on macOS).

## Live, 2026-12-19, GCP e2-standard-4, Ubuntu 24.04, x86_64, Docker 29.1.3
1. Probe. DefenseClaw 1.0.4 (installed from the reviewed installer, sha256 `9d92f34c…`) with model `openai/gpt-oss-120b` and a capture server as `base_url`: Chat Completions forwarded as `POST /v1/chat/completions` with `max_completion_tokens`, function tools and no `stream`; a Responses request was blocked as a private-address passthrough.
2. Guard image `nc-foundry-guard:spec245` from `labs/foundry/Dockerfile.guard` (official gateway binary, 1.0.4 policy pack, manifest sha256 `855b71de…`). Run read-only, all capabilities dropped, no-new-privileges, loopback-only publish, as `protected-guard.py --provider foundry --model gpt-oss-120b --foundry-host <resource>.openai.azure.com`.
3. Through DefenseClaw on loopback with `X-DC-Auth`:

| Step | Result |
|---|---|
| Tool request (system + user, one function tool) | 200, `tool_calls approved__subnet_calculator {"cidr": "192.0.2.0/26"}`, 219 tokens |
| Tool result round | 200, final answer: 64 total addresses, 62 usable, 282 tokens |
| Third request | refused by the fence (`provider_call_limit`); DefenseClaw returned 502 |

DefenseClaw logged `mode=action` and a PRE-CALL verdict for every request. The ledger holds exactly two finished claims (200/200). The Foundry key appears in no file in the guard home except `guard.env`, and not in container logs.

Token spend for this spec: about 1,050 tokens (two runs). Cumulative across specs 244-245: about 1,500 tokens.

## Not verified
Model Router (no quota). A protected member running OpenClaw 2026.12.16 against this guard (next part).
