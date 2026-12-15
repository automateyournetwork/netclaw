# Integration decisions

## Start the saved read-only agent

The installed Itential MCP can list agent automations and trigger exposed routes. The gateway member can see past sessions but its execution tools are deliberately filtered. The operator's account saw no launchable automation in the original Slack turn. The [agent session service](https://docs.itential.com/itential-platform/6/api-reference/agent-session-manager/start-session) accepts a saved definition ID and a request object. The existing OAuth principal can read the agent definition and advertises session start and Work Center read access. A method listing alone cannot prove successful execution.

Use the supported session API through a private gateway stdio MCP for this single agent. Pin the reviewed definition and its two read-only child agents. Keep general member tools, Border routing, approval access and Operations Manager publication unchanged. Exposing a general trigger or passing instructions to a shell would grant unrelated authority.

## Bind the original Slack request

OpenClaw 2026.7.1-2 exposes a pre-model reply dispatch hook after Slack admission. Its context supplies the account, team, Slack user, channel, message timestamp, thread parent and explicit mention flags. Claim only supported Network Ops commands. Confirm the original unedited message with Slack before execution. A second Socket Mode listener could consume other requests. A model tool would lose the authenticated source boundary.

## Route human decisions

The [Work Center guide](https://docs.itential.com/itential-cloud/work-center) describes human review. The deployed Work Center app serves a hash route for each work item. The [official demo](https://www.itential.com/resource/demo/inside-work-center-human-in-the-loop-control-for-flowagents-workflows/) shows individual item links. The installed UI and a historical completed run confirm that the URL uses the work item UUID. The execution URL points to a session, and the view path identifies a renderer. Neither is the approval link. Query context history with the new root session ID. Require a pending item, usable visibility and matching ownership, fetching item metadata when needed. No access to claim, completion or input variables is needed.

## Recovery and confidentiality

Reserve the Slack event in a private SQLite file before the only start attempt. Slack timestamps include the fractional seconds. Reuse the original session after restart, with a bounded monitoring window and one ledger entry per notice. An unknown launch cannot be safely retried. Status replies contain no report content or reviewer comments.
