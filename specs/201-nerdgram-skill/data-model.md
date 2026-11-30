# Data Model: NerdGram integration (spec 201)

NetClaw stores no NerdGram data. These are the entities the skill and the registration handle.

- **Registration** (`config/openclaw.json` `mcpServers["nerdgram-mcp"]`): `url` = `${NERDGRAM_MCP_URL}`; `headers.Authorization` = literal `Bearer ${NERDGRAM_TOKEN}`; `env.NERDGRAM_TOKEN` = `${NERDGRAM_TOKEN}`. Invariant: never a resolved token.
- **Environment** (`~/.openclaw/.env`): `NERDGRAM_TOKEN` (secret), `NERDGRAM_MCP_URL` (optional URL; default from `config/mcp-env-defaults.json`).
- **Token** (NerdGram side): `{name, scope: read | read-write}`. Scope sets `tools/list`: 8 or 21 tools. Created and revoked only on the NerdGram host; NerdGram stores a SHA-256 hash.
- **Diagram** (NerdGram side): `{path: "<folder>/<name>.mmd", content: Mermaid text, hash}`. Optional YAML front matter with a `nerdgram:` key (`layers: true`, `source`, `view`).
  - **Generated block**: lines between `%% nerdgram:generated` and `%% nerdgram:generated end`; replaced by `nerdgram_upsert` / `nerdgram_refresh`.
  - **Data file**: sibling raw input, for example `Core.lldp`, used by `nerdgram_refresh`.
  - **Link**: `click <nodeId> "<relative .mmd path>" "<tooltip>"`; path relative to the diagram's folder.
  - **Layer tag**: `%% nerdgram:tag <ref> <tags>`; ref = node id or `source>target[#n]`; reserved tags `l1`, `l2`, `l3`, `vlan:<ids>`, `vrf:<name>`, `site:<name>`.
- **Revision**: created on every save; optional baseline `name` and `note`; addressed by id, baseline name or `current` in `nerdgram_diff`.
- **Replace preview**: per-file `{path, hash, matches[]}`; `nerdgram_replace_apply` takes the same query plus `files[{path, hash, skipMatchIds}]` and skips files whose hash changed.

## State transitions (one diagram)

absent -> created (`nerdgram_create` / `nerdgram_generate` / `nerdgram_upsert`) -> revised (`nerdgram_put` with `expectedHash`, `nerdgram_refresh`, `nerdgram_replace_apply`) -> baselined (`nerdgram_baseline`, a named revision) -> trashed (`nerdgram_trash`, recoverable from the NerdGram trash).
