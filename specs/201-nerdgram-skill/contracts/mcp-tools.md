# Contract: NerdGram MCP tools (consumed, not provided)

**Source**: NerdGram1337 `main` (release v2.6.0), `server/src/mcp/server.ts` and `docs/mcp.md`, read 2026-11-29.
NetClaw does not implement these tools. This contract records what the `nerdgram-diagrams` skill
may call, and the offline suite asserts that the skill names exactly these 21 tools.

NerdGram data directory. A hidden path, `.meta`, a null byte, or a path that
goes outside the data directory fails. A diagram file ends in `.mmd`.

## Read tools (8) — `read` and `read-write` tokens

| Tool | Parameters | Result |
| --- | --- | --- |
| `nerdgram_list` | `path` (optional folder; empty is the root) | Folders and diagrams in one folder. No file content. |
| `nerdgram_search` | `q` (required), `names`, `contents` (default true), `regex` | Matches in names and diagram text. Trash is not searched. |
| `nerdgram_get` | `path` | Mermaid source and the content hash. |
| `nerdgram_export` | `path` (optional folder) | Every diagram under the folder, with source. A folder that is too large fails. |
| `nerdgram_lint` | `path` or `source`, not both; omit both to lint the workspace | Errors and warnings. `%% nerdgram: warnings=muted` hides warnings. Errors stay. |
| `nerdgram_render` | `path` or `source`, `format` (`svg` or `png`), `background` (CSS hex) | SVG text, or the path of a PNG file and a resource link. |
| `nerdgram_history` | `path` | Revisions, with baseline name, note, and `instanceName`. |
| `nerdgram_diff` | `path`, `from`, `to` | Diff of two revisions. `from` and `to` are a revision id, a baseline name, or `current`. |

## Write tools (13) — `read-write` token only

| Tool | Parameters | Result |
| --- | --- | --- |
| `nerdgram_create` | `path`, `content` | New diagram. Fails when the path exists. |
| `nerdgram_put` | `path`, `content`, `expectedHash` | Overwrite. A hash mismatch is a conflict, and NerdGram writes nothing. The old text becomes a revision. |
| `nerdgram_mkdir` | `path` | New folder. Fails when the folder exists. |
| `nerdgram_rename` | `from`, `to`, `updateLinks` (default true) | Renamed diagram or folder. `click` links and a sibling data file follow it. |
| `nerdgram_move` | `from`, `toFolder` (empty is the root), `updateLinks` (default true) | Moved diagram or folder. |
| `nerdgram_duplicate` | `path`, `to` (optional), `copyData` | Copy without history. `copyData` is required when a sibling data file exists. |
| `nerdgram_trash` | `path`, `deleteData`, `confirmLinks` (default true) | Diagram or folder in the trash. `deleteData` is required when a sibling data file exists. |
| `nerdgram_generate` | see "Data Parameters" | New diagram from data. Fails when the path exists. |
| `nerdgram_upsert` | see "Data Parameters" | New diagram, or an update to the generated block and data file. Fails on a diagram that was not made from data. |
| `nerdgram_refresh` | `path`, `data` (optional), `edgesText` (optional) | New generated block. Without `data`, NerdGram reads the stored data file. |
| `nerdgram_replace_preview` | `find`, `replace`, `matchCase`, `wholeWord`, `regex`, `includeFrontMatter`, `scope` | Matches and a hash for each diagram. Writes nothing. |
| `nerdgram_replace_apply` | the same fields, plus `files` (`path`, `hash`, `skipMatchIds`) from the preview | Changed diagrams. A file that changed after the preview is skipped. |
| `nerdgram_baseline` | `path`, `name`, `note`, `id` | Named revision. NerdGram keeps names when it drops old revisions. |

`scope` for find and replace has `folder`, `recursive` (default true), and
`paths`. Hidden files, `.meta`, trash, and templates are skipped.

## Data Parameters

`nerdgram_generate` and `nerdgram_upsert` use these fields:

| Field | Meaning |
| --- | --- |
| `path` | Diagram path to write. |
| `data` | Raw text. It is not a file path. |
| `format` | `csv`, `json`, `cdp`, `lldp`, `network`, `route`, or `arpmac`. |
| `view` | `l3`, `l2`, or `layered`. Required for `network`. |
| `includeDown` | Draw shutdown and down interfaces. Off by default. |
| `vlan` | Layer 2 only. Keep links that carry this VLAN (1 to 4094). |
| `direction` | Mermaid direction, such as `LR` or `TB`. |
| `groupBy` | `cdp` and `lldp`: `platform` or `capability`. `network` `l3`: `vrf`. `network` `l2`: `site`, `role`, or `platform`. |
| `localDevice` | Local device name when the paste has no prompt. |
| `hosts` | `route` and `arpmac`: `ports`, `port-counts`, or `vlan-counts`. |
| `title` | Diagram title. |
| `edgesText` | Optional second table of edges. |
| `storeData` | Write the data file next to the diagram. Default is true. |

Format input:

- `cdp`: Cisco `show cdp neighbors detail` (IOS, IOS-XE, NX-OS).
- `lldp`: LLDP neighbor output from any vendor.
- `route`: Cisco `show ip route`.
- `arpmac`: `show ip arp` or `show arp`, plus `show mac address-table`.
  ARP alone never makes a link.
- `network`: NerdGram network JSON, `format: "network"`, `schemaVersion: 1`.
  The schema is at `GET /api/v1/schema/network.json` on the NerdGram server.
- `layered` writes tag lines for both layers. Do not use `groupBy` (other
  than `none`) or `vlan` with `layered`.

## Resources and Prompts

- Resource `nerdgram://diagram/<path>` returns the Mermaid source.
- Prompt `diagram_from_lldp` takes `path`, `text`, and optional
  `local_device`.
- Prompt `lint_and_fix` takes `path`.

Exporters, translators, and the rename or removal of a baseline are not
tools.

## Annotations

| Hint | Tools |
| --- | --- |
| `readOnlyHint: true` | the 8 read tools and `nerdgram_replace_preview` |
| `destructiveHint: true` | `nerdgram_put`, `nerdgram_trash`, `nerdgram_replace_apply` |
| `openWorldHint: false` | all 21 |

## Errors the skill must handle

| Condition | Response |
| --- | --- |
| HTTP 401 | Token missing, unknown or revoked. Operator creates a token on the NerdGram host. |
| HTTP 403 `Forbidden host` / `Forbidden origin` | NerdGram host/origin allowlist (`NERDGRAM_ALLOWED_HOSTS`). |
| Write tool refused / absent from `tools/list` | Token is `read`. Stop and tell the user. |
| `nerdgram_put` conflict | File changed since `nerdgram_get`. Read again; never drop `expectedHash`. |
| Render refused | More than 30 renders a minute for the token. Wait. |
| Save blocked | Diagram open in the NerdGram editor (editor lock). Ask the user to close it. |
