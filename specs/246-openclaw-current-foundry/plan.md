# Plan

1. Profile: a Foundry branch in `protected_hosted.validate_profile`, plus `profile_id` and `is_foundry`.
2. Runtime pin: `protected_openclaw.CURRENT`, `CURRENT_IMAGE`, `CURRENT_IMAGE_ENV` and `HOSTED_CURRENT_PROVIDERS`; `image_error`, `diagnostic` and `compatibility_problem`.
3. Contract: `validate_model` limits `CURRENT` to Foundry.
4. Executor:
   - hosted admission by provider;
   - `inspect_agent` for the current image;
   - guard launch and inspection with `--provider foundry --foundry-host`;
   - `inspect_openclaw_image` on the current image;
   - the modern OpenClaw config for `CURRENT`.
5. Tests: `tests/n2n/test_protected_foundry_current_246.py`.
6. Live: a GCP e2-standard-4 VM (x86_64) running the official image, the relay image, the guard image built from this branch, the patched subnet calculator in an isolated venv, and Foundry gpt-oss-120b.
7. Registry entry `provider:microsoft-foundry-responses` to PARTIALLY_SUPPORTED with evidence; update `docs/ENTERPRISE-COMPATIBILITY.md`.

## Tasks
- [x] Foundry hosted profile and runtime pin
- [x] Contract and admission pairing (Foundry↔CURRENT, Anthropic↔legacy)
- [x] Current-image inspection (exact launch, exact environment)
- [x] Foundry guard launch and inspection
- [x] 34 new tests; the protected and HA suites pass
- [x] Live member run on x86_64 against Foundry
- [x] Registry and compatibility doc
- [ ] Entra keyless, Model Router, AC28 (later parts)
