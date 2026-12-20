# Reproducible Foundry qualification and Entra acceptance

Spec 281 · 2.1.58 · [#472](https://github.com/automateyournetwork/netclaw/issues/472) · HUD follow-up for [#481](https://github.com/automateyournetwork/netclaw/issues/481)

## User scenarios and testing

1. An operator without the maintainer's home rebuilds a Linux amd64 member from a reviewed release. They can run one bounded, independently checked calculation against one chosen deployment and share an anonymous result.
2. A named engineer signs in through Entra, receives an explicit grant and approves a read-only analysis. A separate unmapped identity is refused. The owner can withdraw the grant and roll back SSO.
3. A member catalog may return slowly. The HUD must show the review after a successful prepare without a refresh, a second operation or premature missing-operation error.

## Requirements

- FR-001. Publish the secret-free guard template and verified public sources. Verify the archive, binary, policy closure, agent, relay, guard, calculator, schema and Python inputs. Reject changed inputs before using them.
- FR-002. Keep provider secrets out of builds, public evidence, arguments and persistent runtime JSON. Support a managed provider file or a private tmpfs staging path. Refuse untrusted endpoint keys.
- FR-003. Provision a fresh local owner, control-only Border and separately running outbound member over verified TLS. Preserve one-use enrollment outcomes and keep anonymous and mobile entry rules closed.
- FR-004. Require an explicit decision for the fixed paid probe. Bound it to one public calculator call and at most two model attempts. Record claims before execution. Preserve unknowns and refuse replay.
- FR-005. Verify actual Entra admission, denial, grant-scoped read-only execution, signed acknowledgment, rollback and cleanup. Preserve the distinction between dev tenant, customer tenant and independent router validation.
- FR-006. Persist the prepare nonce before send and defer lookup until preparation settles. Never resend an uncertain operation.

## Success criteria

SC-001. Two builds agree on all image IDs and the probe passes against a real deployment. SC-002. Separate services agree on the signed result, attempt and acknowledgment. The disallowed account receives no session. A fresh sign-in fails after rollback. SC-003. A slow browser fixture issues one prepare and one decision. SC-004. A fresh operator has a documented procedure that needs no private maintainer artifacts.

## Assumptions

The approved target is a standalone, single-host pilot. Independent customer adoption, general MCP parity and live Model Router qualification remain separate gates.
