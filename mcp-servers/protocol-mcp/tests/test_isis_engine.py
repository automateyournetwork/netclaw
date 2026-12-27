"""IS-IS state machine tests: adjacency (LAN + RFC 5303 P2P), flooding, LSDB,
SPF and the MCP tools.  Two engines are wired back to back in memory, so no
sockets or privileges are involved."""
import asyncio
import json

import pytest

from isis import tlv as T
from isis.constants import *
from isis.core import (NET_BROADCAST, NET_P2P, CircuitConfig, ConfigError, Instance,
                       three_way_action)
from isis.lsdb import LSDB, NEWER, OLDER, SAME, compare
from isis.pdu import (build_csnp, build_lan_iih, build_lsp, build_p2p_iih, build_psnp, parse_pdu)
from isis.spf import compute_routes

MAC_A = bytes.fromhex("020000000001")
MAC_B = bytes.fromhex("020000000002")
SID_A = bytes.fromhex("000000000001")
SID_B = bytes.fromhex("000000000002")
AREA = bytes.fromhex("490001")


def mk(sid, mac, ip, net, lo, name="eth0", **kw):
    inst = Instance(sid, [AREA], f"r{sid[-1]}", [lo])
    c = inst.add_circuit(CircuitConfig(name=name, mac=mac, ipv4=[ip], network_type=net,
                                       hello_interval=3, hello_multiplier=10, **kw))
    return inst, c


class Pair:
    """Two instances on one segment; frames delivered synchronously."""

    def __init__(self, net, drop=None):
        self.a, self.ca = mk(SID_A, MAC_A, "10.0.0.1", net, "10.255.0.1/32")
        self.b, self.cb = mk(SID_B, MAC_B, "10.0.0.2", net, "10.255.0.2/32")
        self.now = 1000.0
        self.q = []
        self.drop = drop or (lambda pdu: False)
        self.ca.send = lambda dst, pdu: self.q.append((self.cb, dst, MAC_A, pdu))
        self.cb.send = lambda dst, pdu: self.q.append((self.ca, dst, MAC_B, pdu))
        self.a.start(self.now)
        self.b.start(self.now)

    def step(self, dt=0.2):
        self.now += dt
        self.a.tick(self.now)
        self.b.tick(self.now)
        while self.q:
            c, dst, src, pdu = self.q.pop(0)
            if not self.drop(pdu):
                c.receive(dst, src, pdu, self.now)

    def run(self, secs):
        for _ in range(int(secs / 0.2)):
            self.step()


# ---- RFC 5303 table ---------------------------------------------------------------------
@pytest.mark.parametrize("local,rx,exp", [
    (THREEWAY_DOWN, THREEWAY_DOWN, "Initialize"), (THREEWAY_DOWN, THREEWAY_INIT, "Up"),
    (THREEWAY_DOWN, THREEWAY_UP, "Down"),
    (THREEWAY_INIT, THREEWAY_DOWN, "Initialize"), (THREEWAY_INIT, THREEWAY_INIT, "Up"),
    (THREEWAY_INIT, THREEWAY_UP, "Up"),
    (THREEWAY_UP, THREEWAY_DOWN, "Initialize"), (THREEWAY_UP, THREEWAY_INIT, "Accept"),
    (THREEWAY_UP, THREEWAY_UP, "Accept"),
])
def test_three_way_table(local, rx, exp):
    assert three_way_action(local, rx) == exp


# ---- configuration guards ----------------------------------------------------------------
def test_priority_must_be_zero():
    with pytest.raises(ConfigError):
        CircuitConfig("e", MAC_A, [], priority=64)


def test_bad_network_type():
    with pytest.raises(ConfigError):
        CircuitConfig("e", MAC_A, [], network_type="nbma")


# ---- P2P adjacency + LSDB sync ---------------------------------------------------------------
def test_p2p_three_way_and_lsdb_sync():
    p = Pair(NET_P2P)
    p.run(2)
    # both ends converge to Up through Down -> Init -> Up
    for c, peer in ((p.ca, SID_B), (p.cb, SID_A)):
        adj, = c.adjs.values()
        assert adj.state == ADJ_UP and adj.three_way == THREEWAY_UP and adj.system_id == peer
        assert adj.uses_3way
    p.run(8)
    ids = {SID_A + b"\x00\x00", SID_B + b"\x00\x00"}
    assert set(p.a.lsdb.entries) == ids == set(p.b.lsdb.entries)
    # P2P: LSPs are acknowledged by PSNP, so nothing stays pending
    assert not p.ca.srm and not p.cb.srm
    # each LSP advertises the other as IS neighbour (TLV 22) and its loopback (TLV 135)
    e = p.a.lsdb.get(SID_B + b"\x00\x00")
    types = {t for t, _ in e.tlvs}
    assert {TLV_EXT_IS_REACH, TLV_EXT_IP_REACH, TLV_HOSTNAME, TLV_AREA_ADDRESSES} <= types
    assert p.ca.stats["psnp_tx"] > 0 and p.ca.stats["csnp_tx"] > 0


def test_p2p_survives_lost_lsp_by_retransmission():
    state = {"dropped": 0}

    def drop(pdu):
        if pdu[4] & 0x1F == PDU_L2_LSP and state["dropped"] < 2:
            state["dropped"] += 1
            return True
        return False
    p = Pair(NET_P2P, drop)
    p.run(20)
    assert state["dropped"] == 2
    assert set(p.a.lsdb.entries) == set(p.b.lsdb.entries) and len(p.a.lsdb) == 2


def test_p2p_two_way_fallback_without_tlv240():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_P2P, "10.255.0.1/32")
    inst.start(0)
    iih = build_p2p_iih(CIRCUIT_L2, SID_B, 30, 1, T.enc_areas([AREA]) + T.enc_protocols([NLPID_IPV4])
                        + T.enc_ipv4_addrs(["10.0.0.2"]))
    c.receive(MAC_ALL_IS, MAC_B, iih, 1.0)
    adj, = c.adjs.values()
    assert adj.state == ADJ_UP and not adj.uses_3way


def _iih3(state, nb=None, ext=7, circ=CIRCUIT_L2):
    tw = T.ThreeWay(state, ext, *(nb if nb else (None, None)))
    return build_p2p_iih(circ, SID_B, 30, 1, T.enc_areas([AREA]) + T.enc_protocols([NLPID_IPV4])
                         + T.enc_ipv4_addrs(["10.0.0.2"]) + T.enc_3way(tw))


def test_3way_mismatched_neighbour_fields_discarded():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_P2P, "10.255.0.1/32")
    inst.start(0)
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_INIT, (bytes(6), 1)), 1.0)       # wrong system id
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_INIT, (SID_A, 99)), 1.0)         # wrong ext circuit
    assert not c.adjs


def test_3way_handshake_steps_and_neighbour_restart():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_P2P, "10.255.0.1/32")
    inst.start(0)
    sent = []
    c.send = lambda dst, pdu: sent.append(parse_pdu(pdu))
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_DOWN), 1.0)
    adj, = c.adjs.values()
    assert adj.three_way == THREEWAY_INIT and adj.state == ADJ_INIT
    c.tick(1.1)
    ours = [T.dec_3way(v) for h in sent for t, v in h.tlvs if t == TLV_P2P_3WAY][-1]
    assert (ours.state, ours.neighbor_sysid, ours.neighbor_ext_circuit_id) == (THREEWAY_INIT, SID_B, 7)
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_INIT, (SID_A, 1)), 2.0)
    assert adj.state == ADJ_UP
    # neighbour claims Up while we are Up: Accept (no change)
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_UP, (SID_A, 1)), 3.0)
    assert adj.state == ADJ_UP
    # neighbour restarts (Down): we re-Initialise, adjacency is not Up any more
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_DOWN), 4.0)
    assert adj.three_way == THREEWAY_INIT and adj.state == ADJ_INIT


def test_p2p_hold_timer_expiry_and_l1_only_rejected():
    p = Pair(NET_P2P)
    p.run(3)
    assert p.ca.up_adjacencies()
    p.b.circuits["eth0"].send = lambda dst, pdu: None   # B goes silent
    p.cb.next_hello = 1e12
    p.run(35)
    assert not p.ca.adjs
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_P2P, "10.255.0.1/32")
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_DOWN, circ=CIRCUIT_L1), 1.0)
    assert not c.adjs


def test_no_common_protocol_rejected():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_P2P, "10.255.0.1/32")
    iih = build_p2p_iih(CIRCUIT_L2, SID_B, 30, 1, T.enc_protocols([NLPID_IPV6]) + T.enc_3way(T.ThreeWay(2, 1)))
    c.receive(MAC_ALL_IS, MAC_B, iih, 1.0)
    assert not c.adjs


# ---- broadcast ---------------------------------------------------------------------------------
def test_lan_adjacency_and_sync():
    p = Pair(NET_BROADCAST)
    p.run(3)
    for c in (p.ca, p.cb):
        adj, = c.adjs.values()
        assert adj.state == ADJ_UP
    p.run(12)
    assert set(p.a.lsdb.entries) == set(p.b.lsdb.entries) and len(p.a.lsdb) == 2
    # both priority 0: nobody is DIS-eligible, so no IS reachability (and no pseudonode) yet
    assert p.ca.dis() is None


def _lan_hello(prio, lan_id, listed, src=SID_B):
    return build_lan_iih(CIRCUIT_L2, src, 30, prio, lan_id, T.enc_areas([AREA])
                         + T.enc_protocols([NLPID_IPV4]) + T.enc_ipv4_addrs(["10.0.0.2"])
                         + T.enc_lan_neighbors(listed))


def test_lan_init_then_up_and_one_way_drop():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_BROADCAST, "10.255.0.1/32")
    inst.start(0)
    c.receive(MAC_ALL_L2_IS, MAC_B, _lan_hello(64, SID_B + b"\x01", []), 1.0)
    adj, = c.adjs.values()
    assert adj.state == ADJ_INIT
    c.receive(MAC_ALL_L2_IS, MAC_B, _lan_hello(64, SID_B + b"\x01", [MAC_A]), 2.0)
    assert adj.state == ADJ_UP and c.dis() is adj
    assert c.lan_id() == SID_B + b"\x01"       # we echo the DIS's LAN ID in our IIH
    inst.tick(3.0)
    own = parse_pdu(inst.lsdb.get(inst.own_id).raw)
    reach = [r for t, v in own.tlvs if t == TLV_EXT_IS_REACH for r in T.dec_ext_is_reach(v)]
    assert [(r.neighbor, r.metric) for r in reach] == [(SID_B + b"\x01", 10)]
    # neighbour stops listing us -> adjacency drops back (ISO 10589 8.4.2 one-way)
    c.receive(MAC_ALL_L2_IS, MAC_B, _lan_hello(64, SID_B + b"\x01", []), 4.0)
    assert [a.state for a in c.adjs.values()] == [ADJ_INIT]
    assert c.dis() is None


def test_lan_l1_hello_ignored_and_own_hello_ignored():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_BROADCAST, "10.255.0.1/32")
    l1 = bytearray(_lan_hello(64, SID_B + b"\x01", [MAC_A]))
    l1[4] = (l1[4] & 0xE0) | PDU_L1_LAN_IIH
    c.receive(MAC_ALL_L1_IS, MAC_B, bytes(l1), 1.0)
    c.receive(MAC_ALL_L2_IS, MAC_B, _lan_hello(64, SID_A + b"\x01", [MAC_A], src=SID_A), 1.0)
    assert not c.adjs


def test_dis_election_highest_priority_then_mac():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_BROADCAST, "10.255.0.1/32")
    inst.start(0)
    for mac, sid, prio in ((bytes.fromhex("0200000000aa"), bytes.fromhex("0000000000aa"), 10),
                           (bytes.fromhex("0200000000bb"), bytes.fromhex("0000000000bb"), 10),
                           (bytes.fromhex("0200000000cc"), bytes.fromhex("0000000000cc"), 5)):
        c.receive(MAC_ALL_L2_IS, mac, _lan_hello(prio, sid + b"\x02", [MAC_A], src=sid), 1.0)
    assert c.dis().mac == bytes.fromhex("0200000000bb")


# ---- update process ------------------------------------------------------------------------------
def test_lsdb_compare_rules():
    assert compare(2, 100, 1, 100) == NEWER and compare(1, 100, 2, 100) == OLDER
    assert compare(5, 0, 5, 100) == NEWER and compare(5, 100, 5, 0) == OLDER
    assert compare(5, 10, 5, 900) == SAME


def test_bad_checksum_lsp_discarded_and_older_lsp_not_installed():
    p = Pair(NET_P2P)
    p.run(4)
    other = bytes.fromhex("000000000009") + b"\x00\x00"
    raw = bytearray(build_lsp(other, 5, 1200, T.enc_hostname("x")))
    raw[-1] ^= 1
    p.ca.receive(MAC_ALL_IS, MAC_B, bytes(raw), p.now)
    assert p.a.lsdb.get(other) is None
    good = build_lsp(other, 5, 1200, T.enc_hostname("x"))
    p.ca.receive(MAC_ALL_IS, MAC_B, good, p.now)
    assert p.a.lsdb.get(other).seq == 5
    p.ca.receive(MAC_ALL_IS, MAC_B, build_lsp(other, 4, 1200, T.enc_hostname("old")), p.now)
    assert p.a.lsdb.get(other).seq == 5 and other in p.ca.srm       # we answer with the newer one
    p.ca.receive(MAC_ALL_IS, MAC_B, build_lsp(other, 6, 0, b""), p.now)  # purge
    assert p.a.lsdb.get(other).remaining(p.now) == 0 and p.a.lsdb.get(other).tlvs == []


def test_own_lsp_with_higher_seq_is_leapfrogged():
    p = Pair(NET_P2P)
    p.run(4)
    seq = p.a.own_seq
    stale = build_lsp(SID_A + b"\x00\x00", seq + 50, 1200, T.enc_hostname("old-me"))
    p.ca.receive(MAC_ALL_IS, MAC_B, stale, p.now)
    assert p.a.own_seq == seq + 51
    p.run(6)
    assert p.b.lsdb.get(SID_A + b"\x00\x00").seq == seq + 51


def test_foreign_fragment_of_our_system_id_is_purged():
    p = Pair(NET_P2P)
    p.run(4)
    frag = SID_A + b"\x00\x03"
    p.ca.receive(MAC_ALL_IS, MAC_B, build_lsp(frag, 2, 1200, T.enc_hostname("ghost")), p.now)
    assert p.a.lsdb.get(frag).remaining(p.now) == 0
    p.run(6)
    # B never held it, so the purge is acknowledged but not stored (ISO 10589 7.3.15.1 b)
    assert p.b.lsdb.get(frag) is None and frag not in p.ca.srm


def test_csnp_psnp_drive_request_and_resend():
    inst, c = mk(SID_A, MAC_A, "10.0.0.1", NET_P2P, "10.255.0.1/32")
    inst.start(0)
    c.receive(MAC_ALL_IS, MAC_B, _iih3(THREEWAY_INIT, (SID_A, 1)), 1.0)
    # drain the initial SRM, then let a CSNP announce an LSP we lack
    c.srm.clear()
    missing = SID_B + b"\x00\x00"
    c.receive(MAC_ALL_IS, MAC_B, build_csnp(SID_B + b"\x00", b"\x00" * 8, b"\xff" * 8,
                                            [T.LspEntry(900, missing, 3, 0x1111)]), 1.5)
    assert c.ssn[missing].seq == 0             # request = seq 0 entry
    # CSNP that omits our own LSP implies the neighbour lacks it
    assert inst.own_id in c.srm
    c.srm.clear()
    # PSNP with an older seq asks us to resend
    c.receive(MAC_ALL_IS, MAC_B, build_psnp(SID_B + b"\x00", [T.LspEntry(900, inst.own_id, 0, 0)]), 2.0)
    assert inst.own_id in c.srm


def test_lsp_aging_and_purge_flood():
    db = LSDB()
    raw = build_lsp(SID_B + b"\x00\x00", 1, 100, b"")
    db.install(parse_pdu(raw), 0.0)
    assert db.age(50) == []
    assert db.age(101) == [SID_B + b"\x00\x00"]
    assert db.get(SID_B + b"\x00\x00").remaining(101) == 0
    db.age(101 + ZERO_AGE_LIFETIME + 1)
    assert len(db) == 0


def test_lsp_wire_carries_current_lifetime():
    db = LSDB()
    e = db.install(parse_pdu(build_lsp(SID_B + b"\x00\x00", 1, 1200, b"")), 0.0)
    w = parse_pdu(e.wire(300.0))
    assert w.remaining_lifetime == 900 and w.checksum_ok


def test_own_lsp_refresh_bumps_sequence():
    p = Pair(NET_P2P)
    p.run(4)
    seq = p.a.own_seq
    p.now += LSP_REFRESH_INTERVAL
    p.a.tick(p.now)
    assert p.a.own_seq == seq + 1


def test_adjacency_down_removes_is_reach_from_lsp():
    p = Pair(NET_P2P)
    p.run(6)
    own = lambda: [r.neighbor for _t, v in p.a.lsdb.get(p.a.own_id).tlvs if _t == TLV_EXT_IS_REACH
                   for r in T.dec_ext_is_reach(v)]
    assert own() == [SID_B + b"\x00"]
    p.cb.next_hello = 1e12
    p.cb.send = lambda d, x: None
    p.run(35)
    assert own() == []


# ---- SPF / routes ----------------------------------------------------------------------------------
def test_routes_from_converged_pair():
    p = Pair(NET_P2P)
    p.run(10)
    nh = {SID_B: ("10.0.0.2", "eth0")}
    routes = {r["prefix"]: r for r in compute_routes(p.a.lsdb, SID_A, p.now, nh)}
    assert routes["10.255.0.1/32"]["local"] and routes["10.255.0.1/32"]["metric"] == 0
    r = routes["10.255.0.2/32"]
    assert (r["metric"], r["next_hop"], r["origin_hostname"]) == (10, "10.0.0.2", "r2")


def test_spf_requires_two_way_and_follows_pseudonode():
    db = LSDB()
    now = 0.0
    me, dis, far = SID_A, bytes.fromhex("0000000000d1"), bytes.fromhex("0000000000f1")
    pn = dis + b"\x01"

    def inst(sid, body):
        db.install(parse_pdu(build_lsp(sid + b"\x00\x00", 1, 1200, body)), now)
    inst(me, T.enc_ext_is_reach([T.IsReach(pn, 10)]) + T.enc_ext_ip_reach([T.IpReach("1.1.1.1/32", 0)]))
    inst(dis, T.enc_ext_is_reach([T.IsReach(pn, 10), T.IsReach(far + b"\x00", 5)]) + T.enc_ext_ip_reach([T.IpReach("2.2.2.2/32", 0)]))
    inst(far, T.enc_ext_is_reach([T.IsReach(dis + b"\x00", 5)]) + T.enc_ext_ip_reach([T.IpReach("3.3.3.3/32", 0)]))
    db.install(parse_pdu(build_lsp(pn[:6] + b"\x01\x00", 1, 1200,
                                   T.enc_ext_is_reach([T.IsReach(me + b"\x00", 0), T.IsReach(dis + b"\x00", 0)]))), now)
    routes = {r["prefix"]: r for r in compute_routes(db, me, now, {dis: ("10.0.0.9", "eth0")})}
    assert routes["2.2.2.2/32"]["metric"] == 10 and routes["2.2.2.2/32"]["next_hop"] == "10.0.0.9"
    assert routes["3.3.3.3/32"]["metric"] == 15 and routes["3.3.3.3/32"]["next_hop"] == "10.0.0.9"
    # one-way link: far stops advertising dis -> unreachable
    db.install(parse_pdu(build_lsp(far + b"\x00\x00", 2, 1200, T.enc_ext_ip_reach([T.IpReach("3.3.3.3/32", 0)]))), now)
    assert "3.3.3.3/32" not in {r["prefix"] for r in compute_routes(db, me, now, {})}


# ---- MCP tools -----------------------------------------------------------------------------------------
class _SpeakerStub:
    """Speaker facade over a converged Pair (no sockets)."""

    def __init__(self, pair):
        from isis.speaker import IsisSpeaker
        self.pair = pair
        sp = IsisSpeaker.__new__(IsisSpeaker)
        sp.clock, sp.inst, sp.running, sp.transports = (lambda: pair.now), pair.a, True, {}
        self.sp = sp


def test_tools_registered_and_report():
    fastmcp = pytest.importorskip("fastmcp")
    from isis import tools
    p = Pair(NET_P2P)
    p.run(10)
    sp = _SpeakerStub(p).sp
    mcp = fastmcp.FastMCP("t")

    async def get():
        return sp
    fa, fl, fr = tools.register(mcp, get, lambda d, **k: json.dumps(d))
    call = lambda f, *a, **k: json.loads(asyncio.run(getattr(f, "fn", f)(*a, **k)))
    adj = call(fa)
    assert adj["count"] == 1 and adj["adjacencies"][0]["state"] == "Up"
    assert adj["adjacencies"][0]["system_id"] == "0000.0000.0002" and adj["adjacencies"][0]["hostname"] == "r2"
    lsdb = call(fl, detail=True)
    assert lsdb["count"] == 2
    one = call(fl, lsp_id="0000.0000.0002.00-00")
    assert one["count"] == 1 and one["lsdb"][0]["hostname"] == "r2"
    assert {r["prefix"] for r in call(fr)["routes"]} == {"10.255.0.1/32", "10.255.0.2/32"}
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"isis_get_adjacencies", "isis_get_lsdb", "isis_get_routes"} <= names


def test_tools_not_configured():
    fastmcp = pytest.importorskip("fastmcp")
    from isis import tools
    mcp = fastmcp.FastMCP("t")

    async def get():
        return None
    fa, _fl, _fr = tools.register(mcp, get)
    assert "not configured" in json.loads(asyncio.run(getattr(fa, "fn", fa)()))["error"]
    assert asyncio.run(tools.start_from_env({})) is None
