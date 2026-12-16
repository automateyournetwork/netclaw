# Quickstart: Tines stories MCP (spec 231)

1. In Tines, create a team API key for the team NetClaw may work in (Viewer for reads only, Editor
   to let NetClaw create and change stories). Note the team ID (`tines_list_teams` shows it too).
2. Install the component: `./scripts/install.sh --components tines` (or `--add tines`).
3. Set `TINES_TENANT`, `TINES_API_TOKEN` and `TINES_TEAM_ID` (HUD settings card "Tines Stories", or the env file).
4. Check access: `python3 mcp-servers/tines-mcp/probe.py`.
5. Ask NetClaw: "Why did the 'Interface down triage' story fail last night?" (reads only).
6. To let NetClaw build or change stories, set `TINES_ALLOW_WRITES=true`; to let it run stories, set
   `TINES_ALLOW_RUN=true` (optionally `TINES_RUN_STORY_IDS=123,456`). Every write or run is shown as a
   preview first and needs your approval.

Hosted alternative: connect `https://<tenant>.tines.com/mcp` (Tines Stories MCP, OAuth) from an MCP
client that supports remote OAuth servers. NetClaw does not gate it.
