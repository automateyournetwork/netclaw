# NetClaw member: cml (CML)

Answers questions about the Cisco Modeling Labs controller: labs, nodes, links, images and controller health. Reached only through the Border's delegate tool on cluster `NetClaw`,
with `member` set to `cml`.

## Read capabilities (use these)

| Capability | What the member does with it |
|---|---|
| `cml-admin` | CML administration — user/group management, system info, licensing, resource monitoring. |
| `cml-node-operations` | CML node operations — start, stop, console access, CLI execution, config management, node details. |
| `cml-packet-capture` | CML packet capture — start, stop, download pcaps from CML lab links, integrate with Packet Buddy for analysis. |
| `cml-topology-builder` | Build CML topologies — add nodes, create interfaces, wire links, set link conditioning, add annotations. |

## Write capabilities (never use)

The Border refuses these with `denied` until an approval step exists. Do not delegate them,
and do not rephrase a change as a read to get past the refusal.

- `cml-lab-lifecycle`
