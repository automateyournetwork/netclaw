# Feature Specification: NerdGram Mermaid Diagram Library (remote MCP + skill)

**Feature Branch**: `201-nerdgram-skill`
**Created**: 2026-11-29
**Status**: Implemented (pending maintainer review)
**Input**: The NetClaw maintainer invited a pull request that ships a NerdGram skill with NetClaw. "Create the skill and every other requirement so that NetClaw gets the right NerdGram skill: a SKILL.md that gives NetClaw the MCP instructions to work with NerdGram." NerdGram1337 (https://github.com/NetworkNerd1337/nerdgram1337, MIT) is a local, self-hosted app that keeps network diagrams as Mermaid `.mmd` files and serves an MCP server at `/mcp`.

## Contract Provenance *(read first)*

Every NerdGram fact below is quoted from the NerdGram source at `main` on 2026-11-29: `server/src/mcp/server.ts` (tool names, scopes, annotations, parameters), `docs/mcp.md` (transports, tokens, security, troubleshooting), `docs/features.md` (linked diagrams, layers) and `docs/generate-from-data.md` (data formats, generated block). Nothing is invented.

| Item | Value |
|---|---|
| Transport | Streamable HTTP at `/mcp` on the app port (default `8787`); legacy SSE is not served |
| Default endpoint | `http://127.0.0.1:8787/mcp` (loopback bind by default) |
| Authentication | `Authorization: Bearer <token>` on every `/mcp` request, including loopback. Missing/unknown/revoked token is 401 |
| Token scopes | `read` (8 tools) and `read-write` (21 tools). `tools/list` returns only the tools the token may call |
| Token creation | Only on the NerdGram host (socket-address check): Settings page on Node.js, or `docker exec nerdgram1337 nerdgram token create --name <n> --scope read|read-write`. Shown once; only a SHA-256 hash is stored |
| Tools | 21, all prefixed `nerdgram_`; no tool calls out to the network (`openWorldHint: false`) |
| Destructive hint | `nerdgram_put`, `nerdgram_trash`, `nerdgram_replace_apply` |
| Prompts | `diagram_from_lldp`, `lint_and_fix` |
| Install | Docker image `ghcr.io/networknerd1337/nerdgram1337`; npm package `nerdgram1337` (command `nerdgram`, includes the stdio proxy `nerdgram mcp`) |

## Clarifications

### Session 2026-11-29

- Q: Vendor a server, or register the remote endpoint? -> A: Register the operator's own NerdGram `/mcp` endpoint in `config/openclaw.json` as a remote url+headers entry (same shape as `topolograph-mcp` and `globalping-mcp`). NerdGram is an operator-run app developed upstream; nothing is cloned or pip-installed.
- Q: Which variables? -> A: `NERDGRAM_TOKEN` (secret, required) and `NERDGRAM_MCP_URL` (optional, default `http://127.0.0.1:8787/mcp` through `config/mcp-env-defaults.json`). The header is the template `Bearer ${NERDGRAM_TOKEN}`, never a resolved value. The name `NERDGRAM_TOKEN` matches NerdGram's own CLI variable.
- Q: Read-only or read-write? -> A: Read token by default (8 tools, observation only). A read-write token is an explicit operator opt-in. Writes change diagram files only, never a network device, so ITSM change gating does not apply; read-before-write, verification and GAIT logging still do.
- Q: How are write tools gated? -> A: In layers, described honestly: the token scope removes write tools from `tools/list`; DefenseClaw `tool allow`/`tool block` scopes the client; the skill requires `expectedHash` on overwrite, preview before bulk replace, and human approval before `nerdgram_trash` or `nerdgram_replace_apply`.
- Q: Where does device data come from? -> A: From existing read-only skills (for example `pyats-topology` CDP/LLDP, or a pasted `show` output). NerdGram never logs in to a device.
- Q: Curated profile membership? -> A: None. The component is in the `full` profile automatically. It needs an operator-run NerdGram, so adding it to `minimal`/`recommended`/vendor profiles would select an integration that most installs cannot reach.
- Q: Skill name? -> A: `nerdgram-diagrams`. The `nerdgram-` prefix maps the skill to the HUD node.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Diagram from device neighbor data (Priority: P1)

A network engineer asks NetClaw to draw the topology of a site. NetClaw collects CDP or LLDP neighbor output through an existing read-only skill (or uses output the engineer pastes), then creates or updates a NerdGram diagram with `nerdgram_upsert`, and returns the diagram path.

**Why this priority**: This is why a network engineer connects NerdGram to NetClaw.

**Independent Test**: With a read-write token, ask "Draw a NerdGram diagram of the Atlanta core from this LLDP output". Expect one `nerdgram_upsert` call with `format: lldp`, the raw text in `data`, and a lint-clean diagram.

**Acceptance Scenarios**:

1. **Given** a read-write token, **When** the engineer supplies LLDP or CDP output, **Then** NetClaw calls `nerdgram_upsert` with the raw text in `data` (never a file path) and the matching `format`.
2. **Given** output with no device prompt, **When** NetClaw generates the diagram, **Then** it sets `localDevice`.
3. **Given** an existing generated diagram, **When** new output arrives, **Then** NetClaw calls `nerdgram_refresh` and reports the devices and links that dropped off.
4. **Given** a read token, **When** the engineer asks for a new diagram, **Then** NetClaw says a read-write token is required and does not look for another write route.

---

### User Story 2 - Connect NetClaw to NerdGram safely (Priority: P1)

An operator enables the integration: creates a token on the NerdGram host, puts it in `.env`, optionally sets `NERDGRAM_MCP_URL`, and confirms the tool count (8 or 21).

**Why this priority**: Nothing works without the connection, and the token is the only secret.

**Independent Test**: Offline: `bash tests/nerdgram/run-tests.sh` proves the registration references the token by name and that the default endpoint is loopback. Live (opt-in): `tools/list` returns 8 tools with a read token and 21 with a read-write token.

**Acceptance Scenarios**:

1. **Given** no `NERDGRAM_TOKEN`, **When** the installer runs, **Then** it explains how to create a token and warns that `/mcp` returns 401 without it.
2. **Given** the token is set, **When** NetClaw starts, **Then** the registration sends `Authorization: Bearer ${NERDGRAM_TOKEN}` resolved at runtime; no tracked file contains a token.
3. **Given** a NerdGram on another LAN host, **When** the operator sets `NERDGRAM_MCP_URL=http://<lan-ip>:8787/mcp`, **Then** the same registration works; the skill and docs state the NerdGram-side opt-in (`HOST=0.0.0.0` or `NERDGRAM_ALLOWED_HOSTS`) and that `/mcp` is plain HTTP for trusted networks only.

---

### User Story 3 - Maintain diagrams: edit, link sites, tag layers (Priority: P2)

The engineer asks NetClaw to fix a diagram, link a WAN overview to site diagrams, or tag L1/L2/L3/VLAN/VRF/site layers. NetClaw reads first, lints, and saves with `expectedHash`.

**Independent Test**: Ask "Link the Atlanta site diagram to the WAN overview". Expect `nerdgram_get`, a `click Atlanta "Sites/Atlanta.mmd"` line, `nerdgram_lint`, then `nerdgram_put` with `expectedHash`.

**Acceptance Scenarios**:

1. **Given** the file changed after the read, **When** `nerdgram_put` returns a conflict, **Then** NetClaw reads again and never drops `expectedHash` to force the write.
2. **Given** a bulk rename, **When** NetClaw uses find and replace, **Then** it names a baseline, calls `nerdgram_replace_preview`, gets human approval, then calls `nerdgram_replace_apply` with the preview hashes.
3. **Given** a request to delete a diagram, **When** NetClaw would call `nerdgram_trash`, **Then** it asks for explicit approval first.

---

### User Story 4 - Read, render and compare (Priority: P3)

The engineer asks what a diagram shows, for an SVG or PNG, or what changed since a baseline. NetClaw uses read tools only (works with a read token).

**Acceptance Scenarios**:

1. **Given** a read token, **When** the engineer asks for an SVG, **Then** NetClaw calls `nerdgram_render` with `format: svg`.
2. **Given** a PNG request, **When** NetClaw renders, **Then** it reports that the PNG file is on the NerdGram host, not attached bytes.

### Edge Cases

- NerdGram not running or wrong URL: transport failure; NetClaw reports it and stops, it does not guess state.
- 401: token missing, unknown or revoked; create a new token on the NerdGram host.
- 403 `Forbidden host` / `Forbidden origin`: NerdGram-side host/origin allowlist; NetClaw sends no Origin.
- Hidden path, `.meta`, or a path outside the workspace: NerdGram rejects it.
- Render limit: more than 30 renders a minute for one token are refused.
- A diagram open in the NerdGram editor holds the editor lock and can block a save.
- `view: layered` with `groupBy` (other than `none`) or `vlan`: refused by NerdGram.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST register `nerdgram-mcp` in `config/openclaw.json` as a remote entry: `url` `${NERDGRAM_MCP_URL}`, header `Authorization: Bearer ${NERDGRAM_TOKEN}`, no local command.
- **FR-002**: `NERDGRAM_MCP_URL` MUST default to `http://127.0.0.1:8787/mcp` via `config/mcp-env-defaults.json`.
- **FR-003**: No tracked file may contain a token value. `.env.example` lists the names with descriptions and no values.
- **FR-004**: A skill `workspace/skills/nerdgram-diagrams/SKILL.md` MUST document purpose, MCP tools used, workflow steps, required environment variables and example usage (Principle XII), including all 21 tools with their token scope.
- **FR-005**: The skill MUST apply read-before-write (`nerdgram_get` + `expectedHash`), verify-after-write (`nerdgram_lint`, `nerdgram_get`, `nerdgram_history`) and GAIT logging of every diagram write.
- **FR-006**: The skill MUST require human approval before `nerdgram_trash` and `nerdgram_replace_apply`, and a preview before any bulk replace.
- **FR-007**: The skill MUST recommend a read token by default and give DefenseClaw allow/block commands for both scopes.
- **FR-008**: The skill MUST state that NerdGram never touches devices and route device data collection to existing read-only skills.
- **FR-009**: The skill MUST describe linked diagrams (`click` lines), layer tags (`%% nerdgram:tag`), the generated block, and how to remove a link or a layer.
- **FR-010**: Every Principle XI surface MUST be updated in this PR: README (description, table row, counts), catalog (`config/components/catalog.json` -> generated `scripts/lib/catalog.sh` and HUD `env-map.js`), `component_install_nerdgram()`, `plan-steps.sh` route, `effects.json` pin, HUD node in `ui/netclaw-visual/server.js`, SOUL.md, SOUL-SKILLS.md, `.env.example`, TOOLS.md, and the setup fixture.
- **FR-011**: An offline contract suite `tests/nerdgram/run-tests.sh` MUST be declared in `tests/contract-suites.json` and pass with no network and no credentials.
- **FR-012**: The completed spec MUST carry a minor version bump with changelog and release notes.

### Key Entities

- **Registration**: `mcpServers["nerdgram-mcp"]` = `{url: "${NERDGRAM_MCP_URL}", headers: {Authorization: "Bearer ${NERDGRAM_TOKEN}"}, env: {NERDGRAM_TOKEN: "${NERDGRAM_TOKEN}"}}`.
- **Token**: NerdGram automation token, scope `read` or `read-write`, created on the NerdGram host.
- **Diagram**: `.mmd` file at a workspace path with a content hash, revisions, optional generated block, data file, `click` links and layer tags.
- **Component**: catalog id `nerdgram`, category `Analysis & Diagrams`, server `nerdgram-mcp`, skill `nerdgram-diagrams`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `bash tests/nerdgram/run-tests.sh` passes offline.
- **SC-002**: `verify-spec-artifacts`, `reconcile-mcp` (declaration surfaces), `build-catalog` parity (py and mjs), `check-catalog-metadata`, `verify-catalog-coverage`, `check-skill-limits` and `prepare-release --check` pass.
- **SC-003**: Every tool name in the skill exists in NerdGram `server/src/mcp/server.ts`; all 21 are listed.
- **SC-004**: Zero token values in the diff.
- **SC-005**: Counts read 244 skills, 131 registered MCP servers and 184 MCP integrations everywhere they appear.

## Assumptions

- The operator runs NerdGram 2.6.0 or later. The 21-tool catalog was read from `main` at release v2.6.0 (2026-11-29); earlier releases can expose fewer tools.
- The OpenClaw gateway resolves `${VAR}` in `url` and `headers` for remote entries, as it does for `topolograph-mcp`.
- No live NerdGram instance or token is available to this work; live behaviour is marked unverified in `verification.md`.
