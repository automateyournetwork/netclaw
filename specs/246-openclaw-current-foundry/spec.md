# Spec 246: the current OpenClaw for the hosted Foundry profile (issue #472, AC4) — 2.1.25

#472 stays open. This lets a protected member run a hosted Microsoft Foundry model on the current OpenClaw release, OpenClaw 2026.12.16, on native x86_64. It is qualified live end to end. The Anthropic hosted profile, the Ollama calculator on 2026.10.35 and every legacy path keep their own rules.

- FR-1 (7.3, AC4): `protected_hosted.py` adds a `microsoft-foundry` provider. A Foundry profile names a deployment (`[A-Za-z0-9][A-Za-z0-9._-]{0,63}`) and a Foundry host (`*.openai.azure.com`, `*.services.ai.azure.com`, `*.cognitiveservices.azure.com`). Its profile id is `hosted-foundry-<deployment>`. Credential-looking values are refused without echo, as before.
- FR-2: `protected_openclaw.py` pins `CURRENT = 2026.12.16` (build `012a457`) and its amd64 image by digest. That runtime accepts only `microsoft-foundry` hosted profiles: no Ollama placement, no Anthropic profile, and no other image. The current image under any other version is refused. The signed contract (`protected_contract.validate_model`) enforces the same pairing.
- FR-3: admission (`protected_docker.runtime_profile_revision`). A hosted profile must name the configured provider, deployment and profile id. Foundry requires `CURRENT`; Anthropic requires the legacy runtime. A non-hosted runtime cannot claim `CURRENT`.
- FR-4: containment. The current image runs only the reviewed CLI launch (`node /app/openclaw.mjs agent --local --json …`, healthcheck NONE). Its environment must be exactly the reviewed agent keys plus the image's three constant entries (`COREPACK_HOME`, `PLAYWRIGHT_BROWSERS_PATH`, `MALLOC_ARENA_MAX=2`).
- FR-5: the guard. For a Foundry profile the executor starts `protected-guard.py --provider foundry --foundry-host <egress_host>` and inspection requires exactly that. The DefenseClaw config must name `openai/<deployment>` (spec 245).
- FR-6: `labs/foundry/qualify_member.py` is a maintainer tool. It drives the production `DockerExecutor` with real containers and an owner gate that approves only the reviewed call.

Not delivered: Entra keyless auth, Model Router (quota pending), MCP kinds other than `subnet_summary`, arm64, the HA cluster path, and AC28 (contract v3 multi-user).
