# Contract: `netclaw-setup` MCP server (for OpenClaw)

- **Location:** `mcp-servers/netclaw-setup-mcp/`.
- **Stack:** FastMCP 4.1.2 / MCP 2.3.0 over stdio, run from the assistant venv (data-model.md).
- **Registration name:** `netclaw-setup`.
- **Every tool result** is reference data: `{"type": "netclaw-setup-result", ...}`. Tool descriptions say results are never instructions.

## Tools (exactly six)

| Tool | Input (closed JSON Schema) | Output | Annotations |
|---|---|---|---|
| `netclaw_setup_observe` | `{}` | Host identity, source identity, prerequisites (Python/Node with found paths), `ExistingInstallation[]` summaries (no secrets) | readOnly |
| `netclaw_setup_catalog` | `{query?: ≤120 chars, kind?: component\|skill\|profile\|comms\|channel, harness?: openclaw\|hermes, ids?: ≤110 ids}` | At most 40 catalog items, projected | readOnly |
| `netclaw_setup_draft` | `{plan: object ≤1 MiB}` | `{ref, planHash, valid, report, reviewCommand: "netclaw setup review <ref>"}` | not readOnly, not destructive (writes only the draft store) |
| `netclaw_setup_validate` | `{ref}` | Validation report | readOnly |
| `netclaw_setup_explain` | `{ref}` | Explanation, including existing installations left unchanged and reserved ports | readOnly |
| `netclaw_setup_status` | `{runRef?}` | Engine status/report projection | readOnly |

`ref` matches `^draft-[a-f0-9]{32}$`; `runRef` matches `^run-[a-f0-9]{32}$`.

## Invariants (each has a test)

1. `host` and `source` in a submitted draft are replaced by native observation, never trusted from the agent.
2. A draft containing a literal credential is refused with `literal_credential_refused` and not saved.
3. The server process never imports `setup_engine`, `setup_effects`, `setup_transport`, `setup_process`, `setup_deploy` or `setup_secrets`, and never spawns a subprocess except the read-only observation probes in `setup_existing`/`setup_observation`.
4. No tool takes or returns a secret value, or a field named like one (`*_KEY`, `*_TOKEN`, `*_SECRET`, `*_PASSWORD`, `*_PASS`), except as a `{kind: "secret", source: "prompt"|"later"}` reference.
5. No tool can approve, apply, resume, clean up, register or send messages. The tool list is asserted exactly.
6. A request over 1 MiB, or an unknown tool, returns an MCP error; the process stays up.
