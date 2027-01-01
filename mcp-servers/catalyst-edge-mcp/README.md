# NetClaw Edge MCP

This server runs inside the Edge container. The platform selector controls the tool list. Use the [Catalyst guide](../../docs/catclaw/README.md) for the IOx profile and the [NexusClaw guide](../../docs/nexusclaw/README.md) for the NX-OS profile. Keep the Catalyst default for existing Catalyst installations.

## NX-OS tool surface

Set `NETCLAW_EDGE_PLATFORM=nxos` in the Edge process environment **before** starting [server.py](server.py). It registers the following seven reads as `nexus-edge`. The application answers from its own sample, feed state and audit context.

| Tool | Input | Use |
|---|---|---|
| `edge_status` | None | Check platform, sample age, state and available totals. |
| `edge_facts` | None | Read the same bounded aggregate view without endpoint addresses or device names. |
| `edge_posture` | None | Inspect current findings and missing evidence. |
| `edge_cards` | None | Discover identifiers, availability and source reads. |
| `edge_card` | `id` | Retrieve a specific bounded view, for example `evpn`. Compare returned rows with totals. |
| `nexus_lookup` | `question` | Ask about a tenant, IP, MAC, VLAN, VNI or next hop in the current sample. |
| `feeds_status` | None | Distinguish continuous feeds, event receipt and operator-initiated verification. |

Start by checking `state` and `age_s`. If a sample is stale, wait for a fresh observation before interpreting missing rows. An empty table, a disabled feature and a failed read have different meanings. When addresses overlap, include the VRF. A lookup does not transmit packets.

## Trust boundaries

- The default transport is streamable HTTP on `127.0.0.1:8765/mcp` inside the private application namespace. `NETCLAW_EDGE_MCP_TRANSPORT=stdio` selects a local subprocess. Never publish the internal listener to a browser, management network or untrusted container.
- The [local bridge](mcp_bridge.py) requires loopback and a private service token. It uses the local application at `https://127.0.0.1:8443`. Keep that call inside the same trust boundary. The internal client does not verify the TLS certificate. Browser and switch TLS have separate verification requirements.
- This token confers no operator session. Use the switch-authenticated **Changes** view for a typed proposal and approval. The Nexus registry excludes Catalyst command execution, change, TDR and capture tools.
- An external Border receives the narrower [federation observation](../../deploy/catalyst-edge/nexus/observe.py) through the `nexus-fabric/observe` grant. It does not inherit these seven local tools or the four specialist credentials. A health receipt confirms inventory delivery only.

## Development

Run `python -m pytest -q tests/catalyst_edge tests/nexus_edge` in the repository's isolated Edge environment. The [Nexus contracts](../../specs/9001-nexusclaw/contracts/edge.md) and [verification record](../../specs/9001-nexusclaw/verification.md) describe freshness, role boundaries and the live checks. Test inputs stay outside both application images.
