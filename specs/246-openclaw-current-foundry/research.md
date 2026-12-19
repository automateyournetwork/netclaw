# Research

- **Image ID on Docker 29.** The host uses the default containerd image store, where `docker image inspect` reports the platform *manifest* digest (`sha256:2a72…`) as the image ID, not the configuration digest (`sha256:9333…`). The pin uses the reported ID and records the config digest for reference. A host using another store reports a different ID and is refused; the ID is never guessed.
- **Image environment.** The 2026.12.16 image adds `MALLOC_ARENA_MAX=2` to the two constant entries 2026.10.35 had. These are allowlisted by exact value; nothing else is.
- **Foundry capacity.** The first live runs were refused by Azure, not NetClaw:
  - A GlobalStandard deployment with capacity 1 (1K TPM, 1 RPM) cannot carry an OpenClaw agent turn.
  - At 50K TPM, GlobalStandard gpt-oss-120b still returned 429 *"exceeds the maximum usage size allowed during peak load"* for any request over about 1,000 tokens. Direct probes: 77 tokens gave 200; 1,000, 3,000, 12,000 and 25,000 tokens gave 429.
  - A DataZoneStandard deployment in the same account served 3K and 12K-token requests, and the member run on it succeeded.
  - Operators should use a DataZone or Provisioned deployment with at least 50K TPM. A refusal here is a provider condition: the fence records it as one finished call, and the agent's retry is refused by the call limit, as designed.
- **Options considered for AC4.** One was letting the current image run Anthropic too; it was rejected because that is a separate qualification. Another was to reuse the 2026.10.35 pin rules; it was rejected because a different image needs its own exact pin. The current runtime is therefore one exact combination: Foundry, amd64, hosted, this image.
