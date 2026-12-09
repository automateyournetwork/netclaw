# Raw harness: NetClaw skills and MCP servers without a gateway

A **raw harness** is a coding-agent CLI, such as Claude Code or Codex, that loads NetClaw skills and MCP servers directly. No OpenClaw or Hermes gateway and no Border are involved. It is the quickest way for one engineer to use NetClaw on their own machine.

## What this mode is, and is not

**Single-user.** The raw harness runs as you, with your credentials, on your machine. NetClaw 2.0 makes **no multi-user claim** for it:
- **No sign-in or identity:** whoever runs the CLI is the operator.
- **No RBAC or delegated grants:** R17 roles, approvals and resource policies are enforced by a Border, and there is none here.
- **No per-user audit attribution:** GAIT logging still works where a skill uses it, but entries are not tied to a named account.
- **No isolation between people:** do not share one raw-harness checkout or one `.env` between users.

To give more than one person access, deploy a Border with multi-user turned on (see the [Admin guide](ADMIN-GUIDE.md)). Do not point a raw harness at a multi-user Border's home or state directory. That is unsupported, and the harness does not present itself as a multi-user client.

## Install the MCP servers you want

Run the installer once to fetch components and their dependencies, for example `./scripts/install.sh` with the profile you want. Or follow one component's install step in `scripts/lib/install-steps.sh`. Each server's command line is the `mcpServers` entry in [`config/openclaw.json`](../config/openclaw.json); the raw harness uses the same command.

## Claude Code

1. **Skills.** Copy or symlink the NetClaw skills you want into your project's `.claude/skills/`, or into `~/.claude/skills/` for every project. Each NetClaw skill is a `SKILL.md` with `name` and `description` front matter, which is the format Claude Code loads.

   ```bash
   mkdir -p .claude/skills
   ln -s "$NETCLAW_DIR/workspace/skills/subnet-calculator" .claude/skills/subnet-calculator
   ```

2. **MCP servers.** Add them to `.mcp.json` in the project, or with `claude mcp add`:

   ```json
   {
     "mcpServers": {
       "subnet": {
         "command": "python3",
         "args": ["/path/to/netclaw/mcp-servers/subnet-calculator-mcp/servers/subnetcalculator_mcp.py"]
       }
     }
   }
   ```

   Servers that need credentials read them from their own environment. Put them in the `env` block of the entry, or export them before starting `claude`. Never commit them.

3. **Use them.** Interactively, or headless:

   ```bash
   claude -p "Use the subnet-calculator skill: wildcard mask for 192.168.4.0/22?" \
     --mcp-config .mcp.json --allowedTools "mcp__subnet__subnet_calculator,Skill"
   ```

## Codex

Codex reads MCP servers from `~/.codex/config.toml`:

```toml
[mcp_servers.subnet]
command = "python3"
args = ["/path/to/netclaw/mcp-servers/subnet-calculator-mcp/servers/subnetcalculator_mcp.py"]
```

NetClaw skills are plain Markdown. Point Codex at the skill's `SKILL.md` from your `AGENTS.md`, or paste the parts you need. This is documentation-only for 2.0: Claude Code is the verified raw harness.

## Safety still applies

Skills keep their own guardrails:
- read before write;
- change-request gating where a skill requires it;
- the dry-run defaults.

DefenseClaw does not wrap a raw harness. If you need runtime guardrails, run NetClaw through the OpenClaw gateway with DefenseClaw enabled ([DefenseClaw](DEFENSECLAW.md)).

## Verified

Spec 210 (T037) verified this mode with Claude Code on macOS. One NetClaw skill (`subnet-calculator`) and one stdio MCP server (the subnet calculator) answered correctly with no gateway. Evidence is in `specs/210-r20b-closure-2-0/evidence/runtimes.md`. CI keeps a stdio smoke test (`tests/unit/test_raw_harness_210.py`): an in-repo NetClaw MCP server must start over stdio and list its tools, and every skill must keep loadable front matter.
