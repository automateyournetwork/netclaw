# Research: NerdGram remote MCP + skill (spec 201)

## R1. Integration kind
- **Decision**: pre-registered remote endpoint in `config/openclaw.json` (url + headers), not vendored.
- **Rationale**: NerdGram is an operator-run app developed upstream (MIT). It already serves Streamable HTTP MCP at `/mcp`. `docs/ADDING-AN-MCP.md` and the `topolograph-mcp` / `globalping-mcp` precedents use exactly this shape. A vendored client would duplicate upstream and break Principle VII.
- **Alternatives**: stdio via `nerdgram mcp` (npm `nerdgram1337`) — rejected as default because it adds a Node package to the host and passes the token through the process environment; documented as an option in TOOLS.md. `docker exec ... nerdgram mcp` — same, and the token is visible in the process list (NerdGram `docs/mcp.md`).

## R2. Authentication facts
- `/mcp` requires `Authorization: Bearer <token>` on every request, also on loopback (`docs/mcp.md`, Security). The browser `/api` routes are not a fallback.
- Token routes accept only a TCP connection from the NerdGram host (socket address), so NetClaw cannot create tokens. The operator creates one: Settings on Node.js, or `docker exec nerdgram1337 nerdgram token create --name <n> --scope read|read-write`.
- Scope: `read` -> `tools/list` has 8 tools; `read-write` -> 21. A read token that calls a write tool is refused (not 401).

## R3. Tool catalog (from `server/src/mcp/server.ts`)
- Read (8): `nerdgram_list`, `nerdgram_search`, `nerdgram_get`, `nerdgram_export`, `nerdgram_lint`, `nerdgram_render`, `nerdgram_history`, `nerdgram_diff`.
- Write (13): `nerdgram_create`, `nerdgram_put`, `nerdgram_mkdir`, `nerdgram_rename`, `nerdgram_move`, `nerdgram_duplicate`, `nerdgram_trash`, `nerdgram_generate`, `nerdgram_upsert`, `nerdgram_refresh`, `nerdgram_replace_preview`, `nerdgram_replace_apply`, `nerdgram_baseline`.
- `destructiveHint`: `nerdgram_put`, `nerdgram_trash`, `nerdgram_replace_apply`. `nerdgram_replace_preview` is read-only/idempotent but needs a read-write token. `openWorldHint` is false on every tool.
- Full parameters: `contracts/mcp-tools.md`.

## R4. Safety mapping to the constitution
- Principle I (device safety): NerdGram has no device access. Device data comes from existing read-only skills.
- Principle II/VIII: `nerdgram_get` + `expectedHash` before `nerdgram_put`; `nerdgram_baseline` before a bulk replace; lint + get + history after a write. NerdGram keeps the previous text as a revision on every save.
- Principle III (ITSM): not applicable — diagram files are not production network configuration. Stated in SOUL.md and the skill.
- Principle IV (GAIT): the skill records each diagram write with `gait-session-tracking`.
- Principle IX/XIII: least privilege by read token; token only in `.env`; header by reference.

## R5. Installer behaviour
- **Decision**: `component_install_nerdgram()` installs nothing. It logs the registration, checks `NERDGRAM_TOKEN` presence (never prints it), prints the Docker run and token-create commands, and the DefenseClaw allowlist note — the same shape as `component_install_topolograph()`.
- The catalog entry copies the topolograph installer metadata (`mode: scoped`, `effects: [runtime-home]`, adapter `isolated-shell`).

## R6. Surfaces (Principle XI, ADDING-AN-MCP, model PRs #206, #260, #352)
- Canonical catalog: `config/components/catalog.json` (component, skill, `surfaceAliases`, `full` profile). Generated: `scripts/lib/catalog.sh`, `ui/netclaw-visual/env-map.js` (`scripts/build-catalog.py`), skill descriptor hash (`scripts/build-catalog.mjs`).
- Installer: `scripts/lib/install-steps.sh`, `scripts/lib/plan-steps.sh` route, `config/components/effects.json` (function and file SHA-256 pins), `tests/fixtures/setup/catalog-baseline.json`.
- Defaults: `config/mcp-env-defaults.json` (+ count assertion in `tests/unit/test_mcp_env_defaults.py`).
- HUD: node in `ui/netclaw-visual/server.js` and keyword routes; settings card via generated `env-map.js`.
- Docs: README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example`.
- Not applicable: `mcp-servers/<name>/README.md` (not vendored); `EXTERNAL_INTEGRATIONS` (it is registered); `.gitignore` negation (no vendored dir).

## R7. Name collisions and boundaries
- `drawio-diagram` (draw.io XML/browser), `uml-diagram` (Kroki render), `topology-diagram-mcp` (deterministic image for ComfyUI/World Labs), `markmap-viz` (mind maps). NerdGram is the only persistent Mermaid diagram library with revisions, generated-from-data refresh, cross-diagram links and layers. The skill has a boundary table.

## R8. Skill budget
- `config/skill-limits.json`: `maxSkillsPromptChars` 122000, current use 98996 (81%). The new description is about 400 characters. No limit change is needed.
