# Runtime qualification decisions

## Exact package and image

The [official Docker guide](https://docs.openclaw.ai/install/docker) identifies the upstream GitHub registry. The [2026.10.35 release](https://github.com/openclaw/openclaw/releases/tag/v2026.10.35) supplied OCI index `sha256:01586bb47e1f37775989e9d3af9727e42ba816af3ada5f39427c45203619846a`. On 2026-12-16 both downloaded platform manifests were independently hashed. An isolated `node /app/openclaw.mjs --version` with no network and a read-only filesystem returned `OpenClaw 2026.10.35 (eff307f)` on each. AMD64 used local emulation.

| Linux | Manifest SHA-256 | Docker configuration SHA-256 |
|---|---|---|
| ARM64 | `688abd410d0721f73ff890c873cc9315a62c66e3d7b658ac6518d0b8b8460678` | `fead2e6fc195c33f61776396622c9a53a51fd0dde04631f3f7ec5c7bc050b94a` |
| AMD64 | `a139127e74e1899852b67bfeaeeaf3f2df790fac11d22180dcfce91dba5eada1` | `3451819cb67e6f6118ffd1a9965a671151a4916a7e5174894347715ba0cbd06b` |

Use the platform manifest digest for acquisition and the exact configuration ID that Docker reports for protected execution. A label, global `--version`, mutable tag or matching version alone cannot establish image identity. The upstream image defaults to a Gateway. Select a single CLI process with a fixed absolute entry point and disable its unrelated Gateway healthcheck. Review the image's constant environment additions only for that exact image. Verify the one-tool model interface with the real runtime. Keep a packet-specific revision over the installed adapter sources, exact image, model placement, guard and relay. Do not accept a known new image under an older label.

## Existing authority

- The [R02 contract](../171-execution-parity/runtime-review.md) signs the approval, result and acknowledgement. The [R05 qualification](../176-ollama-members/verification.md) adds CPU-only Qwen3, a restricted DefenseClaw policy, a model namespace and one calculator call. The independent native result is authoritative if the model misstates arithmetic. Preserve every unknown and one-use claim.
- Enrollment uses installation identity and channel trust. It cannot establish a runtime revision by itself. On an authenticated standalone Border the operator reviews a particular model, tool and arguments before approval. This is the route that exercises the model and guard. Validate the separate direct path for named accounts after migration. The existing named assertion signs a subject, scoped native tool and policy revision. It grants no model invocation. Never weaken the named review gate, use an open lab session as authentication, or attribute the direct route to OpenClaw.
- Keep the installer default for fresh interactive installations and its native channel adapters. Version drift in a global binary does not affect a protected member. Running an installer in a customized home is unnecessary. A new member and a new frozen role packet preserve the interactive home. The adapter source hash changes with this patch, so fresh review and new signed revisions are mandatory even when retaining the old model. Do not silently patch old approvals.
- The existing CPU path is available without a paid provider. The hosted and general-purpose adapters have different request and authorization contracts. A successful CPU test cannot qualify those combinations. Keep their existing pins. Do not activate cloud resources or change provider credentials.

## Evidence and provenance

The local ARM64 DefenseClaw 1.0.4 archive matches the [recorded release digest](../171-execution-parity/verification.md). The gateway binary matched the archive, all 80 policy files matched the verified manifest and the binary reported commit `be69263d5f1fc5d5a9cc2f61769f82056d3b67fe`. The CPU artifact verifier checked both architectures and all five model layers against the [existing lock](../../labs/ollama/model-lock.json) before copying public bytes. Use fresh homes, state, certificates, credentials and operation IDs. No prior operation or private runtime is a fixture.

## Native agent observations

Both public image configurations include fixed Corepack and Playwright directories and a Gateway healthcheck. A protected read never starts the Gateway. Inspect the complete agent command, one-shot entry point, disabled Gateway probe, allowlisted environment and containment before start. Never substitute a different tag or platform.

The [MCP transport options](https://docs.openclaw.ai/cli/mcp/transports) and [tool search documentation](https://docs.openclaw.ai/tools/tool-search) were checked against the installed runtime. The new CLI refused the earlier timeout names. Millisecond request and connection limits preserve the previous durations. Disable both discovery and Code Mode for this single approved tool. An earlier probe offered an additional discovery tool, which the one-tool adapter correctly refused.

A fresh session added a second user-role message with an [OpenClaw runtime context](https://docs.openclaw.ai/concepts/context) envelope. Qualification observed only an empty interrupted-input page and a UTC calendar date. Match that exact structure and position, then apply the existing first-response and tool-evidence checks. An additional user message, a nonempty page, a different role, an invalid date or changed assistant/tool history fails closed. Never forward context as a separate instruction. Prior versions retain their own configuration and history rules.
