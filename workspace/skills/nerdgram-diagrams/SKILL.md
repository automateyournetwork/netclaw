---
name: nerdgram-diagrams
description: "Keep network diagrams as Mermaid files in your own NerdGram1337 library: list, search, read, lint, render SVG/PNG, diff revisions, and (with a read-write token) create or refresh diagrams from CDP, LLDP, show ip route, ARP/MAC, CSV or JSON data, link site diagrams and tag L1/L2/L3/VLAN/VRF layers. Use when the user names NerdGram or wants a saved, editable topology diagram."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["NERDGRAM_TOKEN"] } } }
---

# NerdGram Diagram Library

[NerdGram1337](https://github.com/NetworkNerd1337/nerdgram1337) is a local,
self-hosted app that keeps network diagrams as Mermaid `.mmd` files in one
workspace folder, with a revision for every save. Other diagram skills draw a
picture once. This one keeps a **library**: diagrams that NetClaw can read,
regenerate from new device data, link together and compare over time.

NerdGram never logs in to a device. Device data comes from NetClaw's
read-only skills (`pyats-topology` for CDP/LLDP, the platform routing skills
for `show ip route`) or from output the user pastes.

## Remote, token-scoped

`nerdgram-mcp` is a remote HTTP MCP registered in `config/openclaw.json`.
There is no local server. It points at **your own** NerdGram
(`NERDGRAM_MCP_URL`, default `http://127.0.0.1:8787/mcp`) with the header
`Authorization: Bearer ${NERDGRAM_TOKEN}`.

- Every `/mcp` request needs the token, also on loopback. No token: HTTP 401.
- The operator creates the token **on the NerdGram host** (Settings > Tokens
  on Node.js, or
  `docker exec nerdgram1337 nerdgram token create --name netclaw --scope read`).
  NetClaw cannot create one.
- Scope `read` shows **8 tools**. Scope `read-write` shows **21 tools**.
  `tools/list` returns only the tools the token may call.
- Recommend a `read` token unless the user wants NetClaw to change diagrams.
- Never ask the user to paste a token into chat. Never write a token into a
  diagram, a memory, a file or a reply.
- For a NerdGram on another host the NerdGram side must opt in (`HOST=0.0.0.0`
  on Node.js; publish `<lan-ip>:8787:8787` and set `NERDGRAM_ALLOWED_HOSTS` on
  Docker). `/mcp` is plain HTTP: trusted networks only, never the internet.

If a write tool is not in `tools/list`, the token is `read`. Tell the user a
`read-write` token is required for that change. Do not look for another way
to write the file.

## Client-side allowlist

The tool filter is enforced with the DefenseClaw CLI, not a config block.
Read token:

```bash
defenseclaw tool allow nerdgram-mcp nerdgram_list
defenseclaw tool allow nerdgram-mcp nerdgram_search
defenseclaw tool allow nerdgram-mcp nerdgram_get
defenseclaw tool allow nerdgram-mcp nerdgram_export
defenseclaw tool allow nerdgram-mcp nerdgram_lint
defenseclaw tool allow nerdgram-mcp nerdgram_render
defenseclaw tool allow nerdgram-mcp nerdgram_history
defenseclaw tool allow nerdgram-mcp nerdgram_diff
```

Read-write token, in addition:

```bash
defenseclaw tool allow nerdgram-mcp nerdgram_create
defenseclaw tool allow nerdgram-mcp nerdgram_put
defenseclaw tool allow nerdgram-mcp nerdgram_mkdir
defenseclaw tool allow nerdgram-mcp nerdgram_rename
defenseclaw tool allow nerdgram-mcp nerdgram_move
defenseclaw tool allow nerdgram-mcp nerdgram_duplicate
defenseclaw tool allow nerdgram-mcp nerdgram_generate
defenseclaw tool allow nerdgram-mcp nerdgram_upsert
defenseclaw tool allow nerdgram-mcp nerdgram_refresh
defenseclaw tool allow nerdgram-mcp nerdgram_replace_preview
defenseclaw tool allow nerdgram-mcp nerdgram_baseline
defenseclaw tool block nerdgram-mcp nerdgram_trash
defenseclaw tool block nerdgram-mcp nerdgram_replace_apply
```

The two `block` lines keep delete and bulk replace off until the operator
allows them. Even when allowed, ask the user before each call.

## Tools

A `path` is a workspace path such as `Sites/Atlanta.mmd`. A hidden path,
`.meta`, or a path outside the workspace fails.

| Tool | Scope | Use |
|---|---|---|
| `nerdgram_list` | read | Folders and diagrams in one folder (`path`, empty = root) |
| `nerdgram_search` | read | Match names and diagram text (`q`, `names`, `contents`, `regex`) |
| `nerdgram_get` | read | Mermaid source **and content hash** of one diagram |
| `nerdgram_export` | read | Every diagram under a folder, with source |
| `nerdgram_lint` | read | Errors and warnings for `path` or `source` (omit both: whole workspace) |
| `nerdgram_render` | read | `format: svg` returns SVG text; `png` writes a file **on the NerdGram host** |
| `nerdgram_history` | read | Revisions, baseline names and notes |
| `nerdgram_diff` | read | Diff two revisions (`from`/`to`: revision id, baseline name, or `current`) |
| `nerdgram_create` | read-write | New diagram from Mermaid; fails if the path exists |
| `nerdgram_put` | read-write | Overwrite; pass `expectedHash` from `nerdgram_get` (destructive hint) |
| `nerdgram_mkdir` | read-write | New folder |
| `nerdgram_rename` | read-write | Rename; `click` links follow (`updateLinks` default true) |
| `nerdgram_move` | read-write | Move to `toFolder`; links follow |
| `nerdgram_duplicate` | read-write | Copy without history (`copyData` if a data file exists) |
| `nerdgram_trash` | read-write | To the NerdGram trash (destructive hint) — **approval first** |
| `nerdgram_generate` | read-write | New diagram from data; fails if the path exists |
| `nerdgram_upsert` | read-write | Create, or update the generated block of a data-built diagram |
| `nerdgram_refresh` | read-write | Regenerate from new `data` or the stored data file |
| `nerdgram_replace_preview` | read-write | Find/replace preview with per-file hashes; writes nothing |
| `nerdgram_replace_apply` | read-write | Apply the preview (destructive hint) — **approval first** |
| `nerdgram_baseline` | read-write | Name a revision (`name`, `note`) |

Data fields for `nerdgram_generate` / `nerdgram_upsert`: `path`, `data`
(raw text, **not** a file path), `format` (`cdp`, `lldp`, `route`, `arpmac`,
`csv`, `json`, `network`), `view` (`l3`, `l2`, `layered`; required for
`network`), `localDevice`, `groupBy`, `vlan`, `direction`, `hosts`
(`ports`, `port-counts`, `vlan-counts`), `title`, `edgesText`, `storeData`.
`cdp` is Cisco `show cdp neighbors detail`; `lldp` is any vendor's LLDP
neighbor output; `route` is Cisco `show ip route`; `arpmac` is `show ip arp`
plus `show mac address-table`.

MCP prompts: `diagram_from_lldp` (`path`, `text`, `local_device`) and
`lint_and_fix` (`path`). Resource: `nerdgram://diagram/<path>`.

## Workflow: diagram from device data

1. Collect neighbor output with a read-only skill, or use what the user pasted.
2. Pick `format`. Put the raw text in `data`.
3. Call `nerdgram_upsert` with `path`, `data`, `format`. Set `localDevice`
   when the output has no device prompt. Use `nerdgram_generate` only when the
   path must not exist.
4. Call `nerdgram_lint` with `path`. Report the path and any warnings.

`nerdgram_upsert` and `nerdgram_refresh` replace only the block between
`%% nerdgram:generated` and `%% nerdgram:generated end`. Hand notes outside
it stay. After `nerdgram_refresh`, tell the user which devices and links
dropped off.

## Workflow: hand edit (read before write)

1. `nerdgram_get` — keep the hash.
2. Change the source. Add no device the user or the data did not give you.
3. `nerdgram_lint` with `source` — fix every error.
4. `nerdgram_put` with `expectedHash`. On a conflict, read again. **Never
   drop `expectedHash` to force a write.**

Bulk change: `nerdgram_baseline` first, then `nerdgram_replace_preview`, show
the matches, get approval, then `nerdgram_replace_apply` with the preview's
`files` hashes. A file that changed since the preview is skipped.

## Links and layers

- A node opens another diagram with a `click` line. The path is relative to
  the current diagram's folder:
  `click Atlanta "Sites/Atlanta.mmd" "Open Atlanta"` in `WAN.mmd`, and
  `click WAN "../WAN.mmd"` in `Sites/Atlanta.mmd`. Only `.mmd` paths in the
  library are links; never `http`, `file:` or absolute paths.
- Layers need `layers: true` under `nerdgram:` in the YAML front matter.
  Tags are comment lines: `%% nerdgram:tag core-rtr l1 l3 site:atl` or
  `%% nerdgram:tag core-rtr>dist-sw#0 l2 vlan:10,20`. Reserved tags: `l1`,
  `l2`, `l3`, `vlan:<ids>`, `vrf:<name>`, `site:<name>`. `#n` is the 0-based
  index of that link pair. `view: layered` on `network` data writes the tags.
- To remove a link, delete the edge line and its tag lines; to remove a
  `click` link, delete the `click` line; to clear a layer, delete that tag.
  Lint, then `nerdgram_put` with `expectedHash`.

## Verify and record

After every write: `nerdgram_lint` (zero errors), `nerdgram_get` (the change
is there), `nerdgram_history` (a new revision). Record the write with
`gait-session-tracking`: tool, path, source of the data, revision.

Diagram files are documentation, not network configuration, so no ITSM
change ticket is needed. Approval is still required for `nerdgram_trash` and
`nerdgram_replace_apply`.

## Boundary — when to use something else

| Question | Skill |
|---|---|
| "Keep / update / link / compare our topology diagrams" | **this skill** |
| "Give me a draw.io file" | `drawio-diagram` |
| "UML, nwdiag, rackdiag, packet diagram" | `uml-diagram` |
| "Mind map of the OSPF areas" | `markmap-viz` |
| "Stylized or 3D picture of the topology" | `comfyui-topology-viz`, `threejs-network-viz` |
| "Collect CDP/LLDP neighbors" | `pyats-topology` (then this skill draws it) |

## Never

- Never put a token in a diagram, a file, memory or a reply.
- Never invent devices or links that are not in the data.
- Never call `nerdgram_trash` or `nerdgram_replace_apply` without explicit approval.
- Never say a PNG is attached: `nerdgram_render` `png` writes the file on the NerdGram host.

## Failure Behavior

- 401: `NERDGRAM_TOKEN` is missing, unknown or revoked. The operator creates a new token on the NerdGram host.
- 403 `Forbidden host` / `Forbidden origin`: NerdGram's host allowlist (`NERDGRAM_ALLOWED_HOSTS`) does not include the address in `NERDGRAM_MCP_URL`.
- Connection refused: NerdGram is not running or the URL is wrong. Report it; do not guess diagram content.
- Render refused: more than 30 renders a minute for this token. Wait, then retry once.
- Save blocked: the diagram is open in the NerdGram editor. Ask the user to close it.
- On any other tool error, report the message to the user rather than fabricating results. A write that timed out may have happened: `nerdgram_get` and `nerdgram_history` before retrying.
