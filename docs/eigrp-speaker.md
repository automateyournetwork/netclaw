# EIGRP neighbour speaker (protocol-mcp)

A stdlib-only EIGRP speaker (RFC 7868, classic metrics, IPv4) that lets NetClaw appear as an
EIGRP *neighbour*: it forms adjacencies, exchanges prefixes, runs reliable transport and DUAL
bookkeeping, and exposes read-only state over MCP. It lives next to the BGP / OSPFv3 code in
`mcp-servers/protocol-mcp/eigrp/`.

It **never redistributes learned routes**. It advertises only the prefixes it is configured to
originate (typically one loopback), and it never installs anything in the host FIB.

## What is implemented

| Area | RFC 7868 | Module |
|---|---|---|
| Header, checksum, TLV codec (PARAMETER, SEQUENCE, SOFTWARE_VERSION, MULTICAST_SEQUENCE, PEER_TERMINATION, AUTHENTICATION, IPv4 INTERNAL; others skipped) | 6.5–6.8 | `packets.py` |
| Classic vector metric and composite formula, K-values | 5.5, 5.6.1, 6.8.2 | `metric.py` |
| Reliable transport: global sequence (0 reserved, wraps to 1), one packet in flight per neighbour, RTO estimator, 16 retransmissions then reset, duplicate detection, CR flag / SEQUENCE TLV receive side | 5.2 | `rtp.py`, `speaker.py` |
| Neighbour discovery: multicast HELLO to 224.0.0.10 (proto 88), K-value and AS match, hold time, pending → up via INIT NULL UPDATE, goodbye (all-255 K-values), restart detection (INIT while up) | 5.3 | `speaker.py`, `neighbor.py` |
| Topology table, RD/CD/FD, Feasibility Condition (RD < FD, strict), PASSIVE/ACTIVE, successor selection | 3.2, 3.3, 5.4 | `dual.py` |
| UPDATE / QUERY / REPLY, ACTIVE flag, SIA-QUERY / SIA-REPLY, active timer with three half-interval rounds then reset of the silent neighbour | 3.4, 4.4.1 | `dual.py`, `speaker.py` |
| Raw-socket transport (Linux, `CAP_NET_RAW`), asyncio runner | 6.1 | `transport.py` |

MCP tools (read-only, `server.py` → `eigrp/mcp_tools.py`): `eigrp_get_neighbors`,
`eigrp_get_topology`, `eigrp_get_routes`. `protocol_summary` gains an `eigrp` entry.

## Configuration

`NETCLAW_EIGRP` (JSON, read once, lazily, on the first tool call):

```json
{"asn": 100, "interface": "eth0", "originate": ["192.0.2.2/32"]}
```

Optional: `address`, `router_id`, `hello_interval` (5), `hold_time` (15). Needs `CAP_NET_RAW`;
without it the tools return the init error instead of crashing the server. Not set → tools say
"EIGRP not configured".

Standalone (lab) run, same engine:

```bash
cd mcp-servers/protocol-mcp
python -m eigrp --asn 100 --interface eth0 --originate 192.0.2.2/32 \
    --report-after 30 --state-file /tmp/eigrp.json -v
```

Metrics default to a Cisco loopback for originated prefixes (8 Gb/s, 5000 µs → composite 128256)
and a 1 Gb/s, 10 µs link for the receiving interface.

## Tests

```bash
cd mcp-servers/protocol-mcp
python -m pytest tests/test_eigrp_*.py                     # no privileges, no network
NETCLAW_EIGRP_INTEGRATION=1 python -m pytest tests/test_eigrp_integration.py -v -s   # Docker + FRR
```

The unit tests cover codec and checksum (including three packets captured from FRR 10.2.1 that
re-encode byte for byte), metric maths, RTP, DUAL feasibility/active/SIA, and the speaker state
machine over a fake transport. The integration test builds a private Docker bridge, runs FRR
`10.2.1` (`eigrpd=yes`) and the speaker (`python:3.12-slim`, `--cap-add NET_RAW --cap-add NET_ADMIN`),
checks both sides, and removes everything it created (`NETCLAW_EIGRP_KEEP=1` keeps it).

## Validation against FRR 10.2.1

Adjacency up and prefix exchange seen from both sides (AS 100, FRR `10.77.0.10`, speaker
`10.77.0.20`, speaker originates `192.0.2.2/32`, FRR originates `203.0.113.1/32` on `lo`):

```
frr# show ip eigrp neighbor
H   Address           Interface            Hold   Uptime   SRTT   RTO   Q     Seq
0   10.77.0.20        eth0                 14     0        0      2    0      2
frr# show ip eigrp topology
P  192.0.2.2/32, 1 successors, FD is 130816, serno: 0
       via 10.77.0.20 (130816/128256), eth0
P  203.0.113.1/32, 1 successors, FD is 28160, serno: 0
       via Connected, lo
```

FRR computed reported distance 128256 for our loopback, exactly the value this speaker
advertises. From the speaker (`eigrp_get_neighbors` / `eigrp_get_routes`):

```
{"address": "10.77.0.10", "state": "up", "hold_time": 15, "k_values": [1,0,1,0,0,0], "software": "10.2/1.2", ...}
{"prefix": "203.0.113.1/32", "next_hop": "10.77.0.10", "metric": 28416, "feasible_distance": 28416, "hop_count": 1}
```

Also exercised live: K-value mismatch drops the adjacency; FRR's goodbye is understood; the
speaker's goodbye (SIGTERM) removes it from FRR immediately; removing EIGRP from FRR's link
flushes the neighbour and its routes.

### Where FRR deviates from RFC 7868 (observed)

These came out of packet captures and `debug eigrp packets all` on FRR. In each case the RFC
text, not FRR, was followed here.

1. **FRR does not acknowledge a reliable packet on first receipt.** Section 5.2: "A receiver will
   acknowledge each packet individually" (the only exception is a duplicate whose ACK is already
   queued). FRR sends no ACK for our INIT UPDATE or for our later UPDATEs; it ACKs only when
   the packet is retransmitted (debug log shows `Queueing [Hello] Ack Seq [2]` only after the
   second `Processing Update ... seq [2]`). Effect: every packet we send to FRR costs one RTO
   (1 s initially), which is why `retransmissions` is 2 right after start-up and adjacency
   completes about a second late.
2. **FRR treats a retransmitted (duplicate) INIT UPDATE as a peer restart.** Same section:
   duplicates are discarded and ACKed. FRR logs `Neighbor ... is down: peer restarted` when
   our unacknowledged INIT (same sequence number) is retransmitted, tears down, and re-sends its
   INIT with ACK 1. The adjacency then settles; you see one bounce on FRR at start-up.
3. **FRR does not advertise a withdrawal** for `no network <prefix>`: no UPDATE/QUERY is sent
   (no `Enqueuing Update` in the debug log) although it removes the prefix from its topology.
   The route stays in this speaker's table until the adjacency drops. Unreachable UPDATEs are
   handled (unit-tested), they just never arrive from FRR in this case.
4. FRR's IPv4 internal TLV carries MTU `1` (`00 00 01`). MTU is not in the composite metric
   (5.6.1), so it is harmless; the captured bytes are kept as a regression vector.
5. FRR-only behaviour, not an RFC question: after `no network <connected subnet>` (or
   `no router eigrp`) and re-adding, `show ip eigrp interfaces` no longer lists the interface, so
   FRR never re-forms the adjacency until it is restarted. Its CLI `metric weights` also puts its
   first ("TOS") number into the K1 position on the wire; the wire format itself is RFC-correct
   (`K1..K6`).

Environment note: on OrbStack, a single `sendto` to a multicast group (even plain UDP) appears
on the bridge twice, so our HELLOs are seen twice. HELLOs are idempotent; this is not the
speaker.

## Known gaps / deliberate simplifications

- Classic metrics, IPv4, one interface per speaker, VRID 0 only. No wide metrics, IPv6, SAF or
  multiprotocol TLVs, no external (0x0103) or community routes (skipped on receive).
- No authentication: a packet carrying an AUTHENTICATION_TYPE TLV is discarded.
- Graceful restart (RS flag) and EOT sending are not implemented; EOT/RS bits are not acted on.
- All reliable packets are unicast per neighbour (never multicast), so the speaker never sends
  CR-flag packets or SEQUENCE TLVs; it does honour them on receive. ACKs are always explicit,
  never piggybacked. Only an exact repeat of the last sequence number counts as a duplicate
  (gaps are legitimate because the sender's counter is shared across its neighbours).
- DUAL is the neighbour-grade subset: PASSIVE/ACTIVE with one set of outstanding REPLYs, no
  per-origin oij sub-states, no split horizon (nothing learned is re-advertised). QUERYs for
  prefixes we do not originate are answered "unreachable", which is correct for a non-transit
  node but means we never offer a path to a neighbour.
- SIA: SIA-QUERY goes out at each half of the active time (default 180 s, three rounds), and a
  neighbour still silent afterwards is reset. The rounds are time-driven; an SIA-REPLY with the
  ACTIVE bit does not by itself reset the timer.
- Queries, replies and SIA exchanges are unit-tested only. Triggering them against FRR was not
  practical here (FRR sends no withdrawal, see deviation 3), so the live Docker validation
  covers HELLO/INIT/UPDATE/ACK, K-value and goodbye handling, and hold-time flushing.
- Not run on a Windows or macOS host: raw protocol-88 sockets are Linux only (`SO_BINDTODEVICE`,
  `SIOCGIFADDR`). Unit tests run anywhere.
