"""Raw-socket OSPFv2 integration test.  SKIPPED unless NETCLAW_OSPFV2_INTEGRATION=1.

Needs root or CAP_NET_RAW on Linux and a real OSPFv2 peer on the interface
(e.g. FRR in Docker on a user-defined bridge - see docs/ospf-speaker.md).

  NETCLAW_OSPFV2_INTEGRATION=1        enable
  NETCLAW_OSPFV2_IFACE=eth0           interface to run on
  NETCLAW_OSPFV2_ROUTER_ID=10.0.0.99  our router id
  NETCLAW_OSPFV2_NETWORK=broadcast    or point-to-point
  NETCLAW_OSPFV2_PEER_ID=10.255.255.1 peer router id that must reach Full
"""
import os
import time

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("NETCLAW_OSPFV2_INTEGRATION") != "1",
                                reason="set NETCLAW_OSPFV2_INTEGRATION=1 (needs root/CAP_NET_RAW and an OSPF peer)")


def test_adjacency_reaches_full_and_lsdb_syncs_with_real_peer():
    from ospfv2.speaker import build_speaker_from_config
    peer = os.environ["NETCLAW_OSPFV2_PEER_ID"]
    sp = build_speaker_from_config({
        "router_id": os.environ.get("NETCLAW_OSPFV2_ROUTER_ID", "10.0.0.99"),
        "loopbacks": [os.environ.get("NETCLAW_OSPFV2_ROUTER_ID", "10.0.0.99")],
        "interfaces": [{"name": os.environ.get("NETCLAW_OSPFV2_IFACE", "eth0"),
                        "network_type": os.environ.get("NETCLAW_OSPFV2_NETWORK", "broadcast")}]})
    sp.start()
    try:
        deadline = time.time() + 120
        while time.time() < deadline:
            if any(n["neighbor_id"] == peer and n["state"] == "Full" for n in sp.get_neighbors()):
                break
            time.sleep(1)
        else:
            pytest.fail("never reached Full with %s: %r" % (peer, sp.get_neighbors()))
        time.sleep(3)
        assert any(l["advertising_router"] == peer and l["type"] == 1 for l in sp.get_lsdb())
        assert [l["advertising_router"] for l in sp.get_lsdb() if l["self_originated"]] == [sp.router_id]
    finally:
        sp.stop()
