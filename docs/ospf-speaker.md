# OSPFv2 neighbour speaker (protocol-mcp)

A stdlib-only RFC 2328 OSPFv2 speaker in `mcp-servers/protocol-mcp/ospfv2/`, exposed as four **read-only**
MCP tools. It is a *neighbour*, not a router: it forms adjacencies, holds the LSDB and computes routes for
display. It originates **only its own Router-LSA** (its interfaces plus optional loopback `/32` stubs) and
never redistributes, summarises, injects, or installs anything in a FIB.

Not the same as the older `ospfv3/` package or `ospf_get_neighbors`/`ospf_get_lsdb`, which are untouched.

## What it implements (RFC 2328)

| Area | Sections |
|---|---|
| Packet formats, checksums, null auth | A.3, D.4.3 |
| Packet validation (version, checksum, area, dst, subnet, own ID) | 8.2 |
| Interface states, DR/BDR election | 9.3, 9.4 |
| Neighbor FSM, adjacency decision, Hello | 10.1-10.5 |
| Database exchange: master/slave, DBD retransmit, LSR/LSU | 10.6-10.9 |
| LSA checksum (Fletcher), instance comparison, aging | 12.1.7, 13.1, 14 |
| Router-LSA origination (p2p, transit, stub, loopback host route) | 12.4.1 |
| Flooding, acks, retransmission, self-originated LSAs | 13.2-13.7 |
| SPF: intra-area, inter-area (type 3), external E1/E2 | 16.1, 16.2, 16.4 |

Network types: **broadcast** and **point-to-point**. Section numbers in docstrings were written from
knowledge of RFC 2328, not looked up live (no RFC MCP was available); interoperability with FRR (below) is the
check on the wire behaviour.

### Neighbour-only restrictions (deliberate)

- Router priority is fixed at **0** (validated): never DR/BDR, so it never needs Network-LSAs. On a broadcast
  segment it therefore needs at least one DR-eligible peer, otherwise routers stay 2-Way (correct OSPF behaviour).
- Flags are always 0 (never ABR/ASBR/virtual-link endpoint). Single area. Not a stub area (E-bit set).
- `passive: true` on an interface = advertise it as a stub link only, send no Hellos, form no adjacencies.

## Run it

Raw IP protocol 89 needs **root or `CAP_NET_RAW` on Linux**. Set `NETCLAW_OSPFV2` for protocol-mcp:

```json
{"router_id": "10.255.255.9", "area": "0.0.0.0", "loopbacks": ["10.255.255.9"],
 "interfaces": [{"name": "eth0", "network_type": "broadcast", "cost": 10,
                 "hello_interval": 10, "dead_interval": 40, "passive": false}]}
```

Address, prefix length and MTU are discovered from the interface unless `address`/`prefix_len`/`mtu` are given.
If unset, or if the socket cannot be opened, the tools return `{"error": "OSPFv2 speaker not configured..."}`.

Tools: `ospfv2_get_neighbors`, `ospfv2_get_interfaces`, `ospfv2_get_lsdb(ls_type?, advertising_router?)`,
`ospfv2_get_routes` (always `installed_in_fib: false`). `protocol_summary` gains an `ospfv2` block.

## Tests

```bash
cd mcp-servers/protocol-mcp
python -m pytest tests/test_ospfv2_packets.py tests/test_ospfv2_adjacency.py tests/test_ospfv2_spf.py tests/test_ospfv2_tools.py
```

These use an in-memory segment and a fake clock: no sockets, no root. The raw-socket test
`tests/test_ospfv2_integration.py` is skipped unless `NETCLAW_OSPFV2_INTEGRATION=1` (plus
`NETCLAW_OSPFV2_PEER_ID`, optionally `_IFACE`, `_ROUTER_ID`, `_NETWORK`).

### Reproducing the FRR validation

```bash
docker network create --subnet 172.31.88.0/24 ospfv2-lab-net      # pick an unused subnet
# FRR 10.2.1 with ospfd=yes in /etc/frr/daemons and a frr.conf (router ospf, network ..., redistribute static)
docker run -d --name frr --network ospfv2-lab-net --ip 172.31.88.10 \
  --cap-add NET_ADMIN --cap-add NET_RAW --cap-add SYS_ADMIN -v $PWD/frr:/etc/frr quay.io/frrouting/frr:10.2.1
docker run --rm --network ospfv2-lab-net --cap-add NET_RAW --cap-add NET_ADMIN \
  -v $PWD:/repo:ro -e NETCLAW_OSPFV2_INTEGRATION=1 -e NETCLAW_OSPFV2_PEER_ID=10.255.255.1 \
  -w /repo/mcp-servers/protocol-mcp python:3.12-slim sh -c \
  'pip install -q pytest && python -m pytest tests/test_ospfv2_integration.py'
docker exec frr vtysh -c 'show ip ospf neighbor'
```

## Known gaps

- No authentication other than null (RFC 2328 D.3 simple password / cryptographic MD5 are rejected).
- No NBMA, point-to-multipoint, virtual links, stub/NSSA areas, multiple areas, opaque LSA flooding (the O-bit is
  never advertised, so peers do not send opaque LSAs), demand circuits, graceful restart, or TOS metrics.
- Sequence-number wrap at `0x7fffffff` (premature aging, 12.1.6) is not handled.
- Acknowledgments are always direct unicast (legal, but no delayed-ack batching).
- SPF is simplified: no ASBR-summary (type 4) lookups, no inter-area ABR preference rules, forwarding-address
  resolution is best effort. Routes are display only.
- Interface address discovery uses Linux ioctls; the raw transport is Linux only.
