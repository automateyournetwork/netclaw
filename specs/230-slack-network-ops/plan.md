# Implementation plan for Slack Network Ops

**Branch** `230-slack-network-ops` · **Date** 2026-12-15 · [Requirements](spec.md)

## Summary

Bind a new, opt-in Border plugin to the existing Slack channel. A private stdio MCP owns the single saved report launch, read-only polling and thread delivery. Normal Slack requests and the Itential member keep their current permissions.

## Technical context

**Language/Version**: Python 3.12 and Node 24 in the Itential Gateway image
**Primary Dependencies**: Existing FastMCP, HTTPX, OpenClaw Slack plugin and OpenClaw's official MCP SDK
**Storage**: Private SQLite alongside the Border home. Secret mounts stay read-only.
**Testing**: pytest, Node's test runner, disconnected Slack and Platform fixtures, installed plugin and stdio verification
**Target Platform**: Opt-in Gateway 5 Border with the existing Slack Socket Mode integration
**Constraints**: One approved workspace, channel, operator and reviewed report. Preserve human approval and fail closed on ambiguous launches. Use a short polling interval only while a report is active.

## Constitution check

- I–IV and VIII. No device configuration or Platform permission changes. Preserve the read-only member policy. Capture deployment state, record each decision and verify rollback.
- V–VII and IX–X. The private MCP uses the installed SDK. No new public server or member alias. Scope API calls to the named definition, its children and the session's work items. Store minimal state and post only bounded statuses.
- XI–XIII and XV. Update gateway setup, operating guidance and the server README together. No HUD or generic installer component. No credentials, identifiers or deployment state in the source tree. Disabled deployments keep existing behavior.
- XIV and XVI–XVII. The configured operator requests thread updates. Separate permission governs a live test. All approvals and external announcements remain human decisions. Keep this feature separate from the 2.1.6 and 2.1.7 releases.

## Structure and delivery

Implement in `mcp-servers/netclaw-border-mcp/slack_ops/` with opt-in provisioning under `deploy/itential-gateway/`. Add tests to the existing `tests/itential-gateway` suite. Follow the [contract](contracts/requests.md), [data model](data-model.md) and [operator steps](quickstart.md). Validate in a private installation before activating on the Slack-enabled Border.
