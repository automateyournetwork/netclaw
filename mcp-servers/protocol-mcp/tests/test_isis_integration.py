"""Live IS-IS integration test: skipped unless NETCLAW_ISIS_INTEGRATION=1.

Needs Linux, root/CAP_NET_RAW and a real IS-IS neighbour on the interface
named by NETCLAW_ISIS_IFACE (e.g. FRR on a Docker bridge, see
docs/isis-speaker.md).  Optional: NETCLAW_ISIS_NETTYPE=broadcast|point-to-point.
"""
import asyncio
import os
import sys

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("NETCLAW_ISIS_INTEGRATION") != "1" or not sys.platform.startswith("linux"),
    reason="set NETCLAW_ISIS_INTEGRATION=1 on Linux with CAP_NET_RAW and a live neighbour")


def test_adjacency_up_and_lsdb_exchange():
    from isis.core import CircuitConfig
    from isis.speaker import IsisSpeaker
    from isis.transport import PacketTransport, iface_ipv4

    iface = os.environ.get("NETCLAW_ISIS_IFACE", "eth0")
    nettype = os.environ.get("NETCLAW_ISIS_NETTYPE", "broadcast")

    async def go():
        tr = PacketTransport(iface)
        ip = iface_ipv4(iface)
        sp = IsisSpeaker("0000.0000.00ee", "49.0001", "netclaw-it", ["10.255.9.9/32"])
        sp.add_interface(CircuitConfig(iface, tr.mac, [ip[0]] if ip else [], nettype,
                                       hello_interval=3, hello_multiplier=10), tr)
        await sp.start()
        try:
            for _ in range(60):
                await asyncio.sleep(1)
                if any(a["state"] == "Up" for a in sp.adjacencies()) and len(sp.lsdb()) >= 2:
                    break
            return sp.adjacencies(), sp.lsdb(), sp.routes()
        finally:
            await sp.stop()

    adjs, lsdb, routes = asyncio.run(go())
    assert any(a["state"] == "Up" for a in adjs), adjs
    assert len(lsdb) >= 2, lsdb
