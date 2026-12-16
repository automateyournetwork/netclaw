# Slack Network Ops verification

**2026-12-15** · [Operator steps](quickstart.md) · [Gateway setup and rollback](../../docs/NETCLAW-ON-ITENTIAL-GATEWAY.md#request-netclaw-network-ops-from-slack)

## Original problem

Socket Mode delivered the request to the Border. The read-only member could inspect old
sessions. Its search found no exposed automation, and its tool policy excluded execution.
An existing saved agent was accessible through the Platform agent session service. A separate,
opt-in Border plugin can now start that reviewed report without changing the member policy.

## Live check

The owner authorized one read-only session and replies in the original Slack thread.
The original message predated the integration and was outside its five-minute admission
window. The operator test verified that exact message through Slack and used the newly
authorized request to enter the same report handler. It used the original message key
and the configured inventory-counts default. No freshness exception is present in the
installed plugin. A new live Socket Mode message was not sent for this test.

- The Platform returned exactly one matching new parent session. Both delegated agents
  completed. The parent reached the human review step.
- Slack history confirmed the start notice and one link for the visible pending work item
  in the originating thread. The linked item's root matched the new session. The first
  link appeared about 90 seconds after launch.
- A temporary read failure produced one additional status warning. The worker recovered.
  The final implementation waits for two minutes of continuous failures before warning.
  A missing history before the first task is handled separately.
- The review item later reported completion. The parent reached `COMPLETE`, no pending
  items remained, and Slack history confirmed one completion notice. The integration never
  submitted a decision. Session completion alone does not establish the reviewer's choice.
- Only the Slack-enabled Border chat process restarted. Ten supervised services were
  running afterward. The other nine process IDs and the hashes of the member and
  supervisor configuration were unchanged. The second gateway's configuration hashes
  matched their baseline. The Slack socket reconnected and resolved the channel.

The installed gateway used the existing local image with an overlay containing the
initializer and five plugin files. All six file hashes matched the checked source in
the new image and running container. Only the selected gateway's image default changed
in its private Compose file. The gateway health check and the worker's `--check` passed.
The complete container was not recreated. The local release rollback files, session
identifiers, work item, channel details and credentials stay outside the repository.

## Repeatable checks without a live session

Run from the repository root. Set `image` to a Gateway image containing this feature.
The disconnected container needs no secrets and has no network access.

```bash
python3 scripts/run-contract-tests.py --suite itential-gateway --prepare
node --test tests/itential-gateway/slack_ops.test.cjs
docker run --platform linux/amd64 --network none --rm \
  -e OPENCLAW_STATE_DIR=/tmp/netclaw-230 -e HOME=/tmp \
  --mount "type=bind,source=$PWD/tests/itential-gateway,target=/fixtures,readonly" \
  --entrypoint node "$image" /fixtures/slack_ops_image.mjs
```

The Gateway suite passed 128 tests, including the Node test harness. The three Node
tests also passed separately. The image test used the installed OpenClaw Slack adapter,
the dispatch hook, the official stdio transport, the private FastMCP server and synthetic
HTTP responses. A fresh mention and its duplicate created a single session. The worker
delivered the review link, answered a threaded status request and reported completion.
Ordinary chat and a different sender bypassed the launch path.

Fixtures cover changed definitions, untrusted origins, mismatched senders and sessions,
an interrupted start, expired access tokens, missing history, paused tasks, bot rotation,
rate limits, ambiguous delivery, a restart during review, a 24-hour limit and receipt
expiry. The catalog, metadata, release, inventory and spec checks also passed.

The wider unit suite passed 1,131 tests with 3 skips. The setup installer passed 249
tests with 32 skips. The isolated checkout needed the HUD dependencies from its lockfile
for the Hermes home preservation test. On this Mac, a test-only path adjustment supplied
Python 3.12 to the DefenseClaw installer fixture. FastMCP, contract, reconciliation,
skill limits and token budget checks passed.

This feature has a separate source branch. The published 2.1.6 and 2.1.7 releases cover
the Panorama and SolarWinds integrations respectively.

## Gateway source closeout, 2026-12-16

The original Itential Gateway development branch used number 219. Its implementation
landed as [Spec 222](../222-itential-gateway-border/verification.md) in [PR 453](https://github.com/automateyournetwork/netclaw/pull/453).
The final Slack fixes use the channel's `enabled` flag and explicitly enable the external
Slack plugin. The Border still requires both tokens, a channel on the allowlist and a
mention. The disabled report path works without the optional configuration.

The two fixes in isolation passed all 57 Gateway tests on the 2.1.7 base.
With the complete opt-in handler, 128 Gateway tests and three Node tests passed.
The disconnected image test passed again with one start, duplicate suppression,
one verified review link, a status lookup and completion. No additional live
session or Slack message was sent. The source changes leave the local device
inventory and mobile dependencies outside this delivery.
