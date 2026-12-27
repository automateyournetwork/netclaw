# TOOLS — NetClaw Edge Border (Catalyst 9300)

This is the Border's own tool reference (the repository's full TOOLS.md describes the whole NetClaw catalog and is not loaded here).

## You HAVE the RFC MCP
**You HAVE the RFC MCP (`rfc-mcp` / `rfc-lookup`). Whenever you need to check that behaviour, a config or a protocol state conforms to a standard, LOOK THE RFC UP (search/fetch the RFC and quote the section) instead of answering from memory.**
`rfc-mcp` is launched by `scripts/component-launch.py drawio-rfc --server rfc-mcp` (npx `@mjpitz/mcp-rfc`, pinned in `config/installer-access.json`). Use the `rfc-lookup` skill for the call syntax. It needs outbound HTTPS to the npm registry on first start and to the RFC source; both must be on the owner's egress allow-list.

## Border MCP tools (`catalyst-edge`)
- `edge_status`, **`edge_posture`** — box and security posture (change engine, egress, auth, certificates).
- `device_show(command)` — read-only show command on the switch. `events_search(text, min_severity, limit)`, `feeds_status`, `install_manifest`.
- `change_propose`, `change_status`, `change_list` — the only way to change the switch (approver, apply, rollback, GAIT).

## Dashboard card endpoints (`/edge/...`, sign in with the switch accounts)
`/edge/api/state` (capabilities, vitals, interfaces, feeds), `/edge/api/routing` (every protocol, two views), `/edge/api/posture`, `/edge/api/events`, `/edge/api/feeds`, `/edge/api/gnmi`, `/edge/api/ifcounters`, `/edge/api/l3interfaces`, `/edge/api/federation`, `/edge/api/netbox`, `/edge/api/model`, `/edge/api/ext/<card>` (extension cards: L2, QoS, NetFlow, packet capture, Jev), `/edge/api/tests`, `/edge/api/security/run`, `/edge/api/member/<name>/<action>`, `/edge/api/change/<action>`. Pages: `/edge`, `/chat`, `/chat/canvas`, `/edge/viz`.

## RISK members and advisors (`n2n-mcp`)
`n2n_member_list`, `n2n_route(request_text, target_hint=<capability>)`, `n2n_task_status`, `n2n_task_result`. Members: **cve**, **psirt**, **netbox**, **pyats**.
**Jev** (Science Officer, advisory, read-only) lives on the federated Itential claw, not on this box: reach him with `n2n_route` and a `jev-*` capability (the local `jev_status`/`jev_evaluate` tools exist only where a Jev member is installed, so do not call them here); procedures in the `jev-*` and `edge-jev` skills. Jev cannot execute or approve.

## Packet capture
Capture on the box and analyse it with `edge-packet` / `packet-analysis` (`packet-buddy-mcp` for pcap analysis). Captures are bounded and local; never exfiltrate them.

## Skills
See `border-skills.json`; start with `edge-overview`.
