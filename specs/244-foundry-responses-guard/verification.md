# Verification

## Offline
`pytest tests/n2n/test_protected_foundry.py tests/n2n/test_protected_provider.py tests/enterprise-compat`: 121 passed (37 new Foundry tests, 28 provider tests including the new read-loop regression, 56 enterprise).

## Live, 2026-12-19
Foundry resource (AIServices, eastus2), deployment `gpt-oss-120b` version 3, GlobalStandard, capacity 1 (1K TPM). Run from the owner's Mac through `ResponsesProxy` on loopback.

| Step | Result |
|---|---|
| Plain request | 200, `ok`, 109 tokens |
| Identical retry | 200 from the fence cache; ledger shows one upstream attempt |
| `store: true` | 403 `server_side_storage_refused`, not forwarded |
| Function tool, `tool_choice: required` | first try 429 `no_capacity` from Foundry (peak load at 1K TPM), recorded as a finished call; third request then refused `provider_call_limit` |
| Function tool, new operation | 200, `function_call subnet_calculator {"cidr": "10.20.30.0/24"}`, 237 tokens |

Before the read-loop fix the first live call ended `upstream_outcome_unknown` and the fence refused every later call: fail-closed as designed.

Token spend for this spec: about 450 tokens, well under one cent.

## Not verified
Model Router: `OpenAI.GlobalStandard.ModelRouter` and `DataZoneStandard.ModelRouter` quota are 0 on this subscription in every region checked. Current OpenAI chat models (gpt-5-nano, gpt-4.1-nano) also have 0 quota; the models with quota (gpt-4o-mini 2024-07-18, o4-mini 2025-04-16) are retired. Foundry Local 0.14.0 installed on macOS 26 but its daemon fails registering the WebGPU execution provider (`sdk.eps`, unknown error), so it was not qualified.
