# IS-IS neighbour speaker (protocol-mcp)

A Level-2 IS-IS **neighbour** for NetClaw: it forms adjacencies over Ethernet, synchronises the
LSDB and originates one LSP carrying only its own loopback. It is not a route injector and never
installs routes. Code: `mcp-servers/protocol-mcp/isis/` (Python 3.10+, standard library only).

| Module | Role | Specs |
|---|---|---|
| `pdu.py`, `tlv.py`, `checksum.py` | PDU/TLV build+parse, Fletcher checksum, LLC framing | ISO 10589 §9, §7.3.11; ISO 8473 Annex C; RFC 1195 §5; RFC 5301; RFC 5305 §3-4; RFC 5308 §2-3 |
| `core.py` | sans-IO engine: LAN + P2P adjacency, update process (SRM/SSN, CSNP/PSNP), own LSP | ISO 10589 §7.3, §8.2, §8.4; RFC 5303 §3 |
| `lsdb.py` | LSDB, LSP comparison, ageing/purge | ISO 10589 §7.3.16 |
| `spf.py` | read-only SPF (two-way check, pseudonodes) | ISO 10589 §7.2.7 |
| `transport.py` | AF_PACKET raw socket, multicast join (Linux, root/`CAP_NET_RAW`) | ISO 10589 §8.4.8 |
| `speaker.py`, `tools.py`, `__main__.py` | asyncio runner, MCP tools, CLI | |

## MCP tools (read-only)

`isis_get_adjacencies`, `isis_get_lsdb(lsp_id=None, detail=False)`, `isis_get_routes` (display only).
Registered by `isis.tools.register(mcp, get_speaker, dumps)`; configuration is the `NETCLAW_ISIS`
JSON env var (`isis.tools.start_from_env`):

```json
{"interface":"eth1","system_id":"0000.0000.0002","area":"49.0001",
 "network_type":"point-to-point","loopback":"10.255.0.2/32","hostname":"netclaw"}
```

**Not yet wired into `server.py`.** `server.py` was being edited by another change while this was
written, so it was left alone. To enable, add to `server.py` (after `mcp = FastMCP(...)`):

```python
from isis import tools as _isis_tools
_isis_speaker = None
async def _get_isis():
    global _isis_speaker
    if _isis_speaker is None:
        _isis_speaker = await _isis_tools.start_from_env()
    return _isis_speaker
_isis_tools.register(mcp, _get_isis, _gcf_dumps)
```

Then `python3 scripts/dev/reconcile-mcp.py` (tool counts in docs/server docstring will need updating).
Do not register a Border/Catalyst deployment before reviewing the gaps below.

## Standalone run

```bash
cd mcp-servers/protocol-mcp
sudo python3 -m isis --interface eth1 --system-id 0000.0000.0002 --loopback 10.255.0.2/32 \
     --network-type p2p        # or broadcast; prints the three views as JSON
```

## Design notes

* Level-2 only; wide metrics only (TLV 22/135). IPv4 only (NLPID 0xCC); IPv6 TLVs are decoded
  from neighbours for SPF display but not originated.
* Own LSP (`<sysid>.00-00`): areas, protocols, loopback as TLV 132 + TE router ID (134), hostname,
  extended IS reachability to the adjacent system (P2P) or DIS pseudonode (LAN), loopback /32 as TLV 135.
* P2P uses the RFC 5303 three-way handshake (table implemented and tested cell by cell) and falls back to
  two-way when the neighbour sends no TLV 240.
* Broadcast: priority is fixed at **0** (`CircuitConfig` refuses anything else), so the speaker is
  never DIS and always echoes the neighbour DIS's LAN ID.
* All time and I/O are injected, so state machines are tested without privileges (two engines wired
  back to back in memory).

## Tests

```bash
cd mcp-servers/protocol-mcp
python3 -m pytest tests/test_isis_pdu.py tests/test_isis_engine.py          # unprivileged
NETCLAW_ISIS_INTEGRATION=1 NETCLAW_ISIS_IFACE=eth0 NETCLAW_ISIS_NETTYPE=broadcast \
  python3 -m pytest tests/test_isis_integration.py                           # Linux, CAP_NET_RAW, live neighbour
```

66 pass (+1 skipped integration) with `fastmcp` installed; 64 pass / 3 skipped on Python 3.10 without it.

## Lab validation (2026-12-23): FRR 10.2.1 on a Docker bridge

OrbStack Docker 29.8; user-defined bridge `172.30.77.0/24`; FRR container
`quay.io/frrouting/frr:10.2.1` (`isisd=yes`, `is-type level-2-only`, `metric-style wide`, 3 s hellos),
speaker in `python:3.12-slim` with `--cap-add NET_RAW --cap-add NET_ADMIN`. **The bridge carries the
IS-IS frames fine** (01:80:C2:00:00:14/15 are outside the bridge's reserved 01:80:C2:00:00:00-0F
link-local range, so they are forwarded). Containers and network were removed afterwards.

Point-to-point (`isis network point-to-point` on FRR):

```
frr# show isis neighbor
 System Id           Interface   L  State         Holdtime SNPA
 netclaw             eth0        2  Up            28       2020.2020.2020
frr# show isis database detail      (excerpt)
netclaw.00-00      81   0x00000003  0xf8c7  1169
  Hostname: netclaw   TE Router ID: 10.255.0.2
  Extended Reachability: 0000.0000.0001.00 (Metric: 10)
  Extended IP Reachability: 10.255.0.2/32 (Metric: 0)
frr# show ip route isis
I>* 10.255.0.2/32 [115/10] via 172.30.77.3, eth0
```

Speaker side (`isis_get_adjacencies` / `isis_get_lsdb` / `isis_get_routes`, same run):
adjacency `0000.0000.0001` state `Up`, `three_way_handshake: true`, IPv4 `172.30.77.2`;
LSDB `0000.0000.0001.00-00` seq 0x2 (FRR) and `0000.0000.0002.00-00` seq 0x3 (own); routes
`10.255.0.1/32 metric 20 via 172.30.77.2`, `172.30.77.0/24`, and the local `10.255.0.2/32`.
(Own seq jumped 1 to 3 because FRR still held an older copy of the same system ID from a previous run:
this exercised the own-LSP leapfrog against a real peer.)

Broadcast (FRR default LAN circuit, FRR elected DIS):

```
frr# show isis neighbor           netclaw  eth0  2  Up  30  9abb.fb6b.b9d5
frr# show isis interface eth0     Type: lan ... LAN Priority: 64, is DIS
frr# show isis database detail
cbb29c4cc05c.02-00    51  0x00000001  0x8a3f     (pseudonode)
  Extended Reachability: 0000.0000.0001.00 (Metric: 0)
  Extended Reachability: 0000.0000.0002.00 (Metric: 0)
netclaw.00-00         81  0x00000002  0x4b74
  Extended Reachability: 0000.0000.0001.02 (Metric: 10)
```

Speaker side: adjacency `Up`, `is_dis: true` for the FRR neighbour, 3 LSPs incl. the pseudonode LSP,
routes `10.255.0.1/32` metric 20 via 172.30.77.2.

Live updates: with the P2P adjacency Up, adding `10.255.1.1/32` on FRR `lo` and `set-overload-bit`
raised FRR's LSP to seq 0x4; the speaker's LSDB followed (OL flag set) and `isis_get_routes` gained
`10.255.1.1/32`. `tests/test_isis_integration.py` passed in both modes inside the container.

## Known gaps

* Never DIS (priority fixed 0); no pseudonode LSP origination, no CSNP origination on LANs.
  If the only other router also has priority 0 there is no DIS and no IS reachability is advertised.
* No authentication (TLV 10 ignored, never sent); no IIH padding (FRR pads, we do not, so MTU mismatch
  detection is one-sided); no Level-1, no L1/L2 circuit types, no ATT/overload originate.
* Single LSP fragment (own LSP must fit in 1492 octets; larger raises `ConfigError`); no sequence
  wrap handling; own LSP lifetime/refresh 1200/900 s fixed.
* PSNP entries for LSPs we do not hold are ignored (ISO 10589 §7.3.15.2 would create a placeholder).
* IPv6 originate, SRLG/TE sub-TLVs, multi-topology and graceful restart are not implemented.
* Linux only for the transport (AF_PACKET); the engine and unit tests run anywhere.
* Validated against FRR only (two nodes, one segment); no other vendor, no multi-hop topology, no
  fault injection on the wire beyond the in-memory lost-LSP test. Not run against any physical device.
