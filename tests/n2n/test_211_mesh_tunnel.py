"""Spec 211 (NCA-2026-11-16) F-003 / F-006 / F-030: BGP mesh and NCTUN fail closed.

Live before/after transcripts: specs/211-security-audit/evidence/A-live-bgp-daemon.txt
and A-nctun-harness.txt. These tests pin the fixed behaviour on a real BGPAgent
listener over loopback TCP; the TUN device is faked (it needs root).
"""
import asyncio
import socket
import struct
import time
from pathlib import Path

import pytest

import bgp.tunnel as tunnel_mod
from bgp.agent import BGPAgent

PROTO = Path(__file__).resolve().parents[2] / "mcp-servers" / "protocol-mcp"


class FakeTUN:
    opened = []

    def __init__(self, name):
        self.name = name
        self.closed = False

    def open(self):
        FakeTUN.opened.append(self.name)
        return self.name

    def bring_up(self): pass
    def set_mtu(self, mtu): pass
    def configure_address(self, addr, plen): pass

    def read_packet(self):
        time.sleep(0.02)
        return None

    def write_packet(self, packet): pass

    def close(self):
        self.closed = True


@pytest.fixture(autouse=True)
def fake_tun(monkeypatch):
    FakeTUN.opened = []
    monkeypatch.setattr(tunnel_mod, "TUNDevice", FakeTUN)
    monkeypatch.setattr(tunnel_mod.TunnelManager, "enable_ip_forwarding", lambda self: None)


class _Writer:
    def __init__(self, source, closing=False):
        self.source, self.closing = source, closing

    def get_extra_info(self, key):
        return (self.source, 40000) if key == "peername" else None

    def is_closing(self):
        return self.closing


class _Session:
    def __init__(self, peer_as, source, epoch=1000.0, established=True,
                 endpoint="peer.example:1179", local_nonce=None, peer_nonce=None):
        self.config = type("Cfg", (), {"peer_as": peer_as, "peer_tunnel_endpoint": endpoint})()
        self.writer = _Writer(source)
        self.stats = {"established_time": epoch}
        self._established = established
        self.tunnel_local_nonce, self.tunnel_peer_nonce = local_nonce, peer_nonce

    def is_established(self):
        return self._established


ACC_NONCE, INI_NONCE = b"A" * 16, b"I" * 16


def _bgp_open(asn, rid="192.0.2.66"):
    caps = bytes([1, 4, 0, 1, 0, 1]) + bytes([65, 4]) + struct.pack("!I", asn)
    opt = bytes([2, len(caps)]) + caps
    body = struct.pack("!BHH", 4, asn, 90) + socket.inet_aton(rid) + bytes([len(opt)]) + opt
    return b"\xff" * 16 + struct.pack("!HB", 19 + len(body), 1) + body


async def _listen(agent):
    server = await asyncio.start_server(agent._handle_incoming_connection, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def _send(port, payload, wait=1.0):
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(payload)
    await writer.drain()
    try:
        data = await asyncio.wait_for(reader.read(4096), wait)
        state = "closed" if data == b"" else "data"
    except asyncio.TimeoutError:
        state = "open"
    writer.close()
    return state


# ---- F-003 ---------------------------------------------------------------

def test_daemon_mesh_open_defaults_false():
    source = (PROTO / "bgp-daemon-v2.py").read_text()
    assert 'os.environ.get("NETCLAW_MESH_OPEN", "false")' in source
    assert 'NETCLAW_MESH_OPEN", "true"' not in source


def test_peering_wizard_defaults_to_closed_mesh():
    text = (PROTO.parents[1] / "scripts" / "peering-setup.sh").read_text()
    line = next(l for l in text.splitlines() if "ask_yn ACCEPT_INBOUND" in l)
    assert line.rstrip().endswith('"n"')


@pytest.mark.parametrize("mesh_open,expect_session", [(False, False), (True, True)])
def test_unconfigured_as_open_refused_unless_opted_in(mesh_open, expect_session):
    async def run():
        agent = BGPAgent(65100, "10.100.100.100", listen_ip="127.0.0.1", listen_port=0,
                         mesh_open=mesh_open)
        server, port = await _listen(agent)
        try:
            state = await _send(port, _bgp_open(65200), wait=1.5)
            await asyncio.sleep(0.2)
            created = "mesh-as65200" in agent.sessions
            for session in list(agent.sessions.values()):
                await session.stop()
            return state, created
        finally:
            server.close()
    state, created = asyncio.run(run())
    assert created is expect_session
    if not mesh_open:
        assert state == "closed"


# ---- F-006 / F-030 -------------------------------------------------------

def test_nctun_without_session_allocates_nothing():
    async def run():
        agent = BGPAgent(65100, "10.100.100.100", listen_ip="127.0.0.1", listen_port=0)
        server, port = await _listen(agent)
        try:
            states = [await _send(port, b"NCTUN" + struct.pack("!I", asn)) for asn in range(64600, 64620)]
            return states, agent.tunnel_manager.tunnels
        finally:
            server.close()
    states, tunnels = asyncio.run(run())
    assert set(states) == {"closed"}
    assert FakeTUN.opened == [] and tunnels == {}


class _NullReader:
    pass


def _authorize(agent, peer_as, source):
    return asyncio.run(agent._authorize_tunnel_claim(peer_as, source, _NullReader(), _Writer(source)))


def test_legacy_claim_binding_rules():
    agent = BGPAgent(65100, "10.100.100.100")
    agent.sessions["a"] = _Session(65050, "198.51.100.7")
    # direct, same source, not loopback -> authorised and may replace a live tunnel
    session, authenticated, may_replace = _authorize(agent, 65050, "198.51.100.7")
    assert session is agent.sessions["a"] and not authenticated and may_replace
    # different source -> refused unless relay opt-in, which may never replace
    assert _authorize(agent, 65050, "203.0.113.9") is None
    agent.tunnel_any_source = True
    assert _authorize(agent, 65050, "203.0.113.9")[2] is False
    agent.tunnel_any_source = False
    # higher AS never initiates; no session; not established; no tunnel capability
    agent.sessions["x"] = _Session(65150, "198.51.100.7")
    assert _authorize(agent, 65150, "198.51.100.7") is None
    assert _authorize(agent, 65000, "198.51.100.7") is None
    agent.sessions["y"] = _Session(65010, "198.51.100.8", established=False)
    assert _authorize(agent, 65010, "198.51.100.8") is None
    agent.sessions["z"] = _Session(65020, "198.51.100.9", endpoint="")
    assert _authorize(agent, 65020, "198.51.100.9") is None
    # OpenConfirm (OPENs exchanged; passive mesh side lags the initiator) authorises
    from bgp.constants import STATE_OPENCONFIRM, STATE_OPENSENT
    oc = _Session(65030, "198.51.100.10", established=False)
    oc.fsm = type("F", (), {"state": STATE_OPENCONFIRM})()
    agent.sessions["oc"] = oc
    assert _authorize(agent, 65030, "198.51.100.10")[0] is oc
    oc.fsm.state = STATE_OPENSENT
    assert _authorize(agent, 65030, "198.51.100.10") is None


def test_legacy_loopback_claim_needs_relay_opt_in():
    """Behind a loopback relay the session and the claim both come from 127.0.0.1;
    for a legacy peer that proves nothing, so it needs the explicit opt-in."""
    agent = BGPAgent(65100, "10.100.100.100")
    agent.sessions["a"] = _Session(65050, "127.0.0.1")
    assert _authorize(agent, 65050, "127.0.0.1") is None
    agent.tunnel_any_source = True
    session, authenticated, may_replace = _authorize(agent, 65050, "127.0.0.1")
    assert session is agent.sessions["a"] and not authenticated and not may_replace


async def _acceptor(sessions):
    agent = BGPAgent(65100, "10.100.100.100", listen_ip="127.0.0.1", listen_port=0)
    agent.sessions.update(sessions)
    server, port = await _listen(agent)
    return agent, server, port


def _initiator(local_nonce, peer_nonce):
    mgr = tunnel_mod.TunnelManager(65050)
    mgr.auth_provider = lambda peer_as: (local_nonce, peer_nonce)
    return mgr


def test_authenticated_handshake_over_loopback_relay():
    """Upgraded peers behind a loopback relay: the HMAC over the session's OPEN
    nonces authorises the claim, the acceptor ACKs, and both ends bind."""
    async def run():
        agent, server, port = await _acceptor({"mesh-as65050": _Session(
            65050, "127.0.0.1", local_nonce=ACC_NONCE, peer_nonce=INI_NONCE)})
        ini = _initiator(INI_NONCE, ACC_NONCE)
        try:
            ok = await ini.initiate_tunnel(65100, f"127.0.0.1:{port}", retries=1, retry_delay=0)
            await asyncio.sleep(0.1)
            bound = 65050 in agent.tunnel_manager.tunnels and 65100 in ini.tunnels
            return ok, bound
        finally:
            await ini.teardown_all(); await agent.tunnel_manager.teardown_all(); server.close()
    assert asyncio.run(run()) == (True, True)


def test_wrong_key_gets_nack_and_initiator_fails():
    async def run():
        agent, server, port = await _acceptor({"mesh-as65050": _Session(
            65050, "127.0.0.1", local_nonce=ACC_NONCE, peer_nonce=INI_NONCE)})
        ini = _initiator(b"x" * 16, b"y" * 16)
        try:
            ok = await ini.initiate_tunnel(65100, f"127.0.0.1:{port}", retries=1, retry_delay=0)
            return ok, agent.tunnel_manager.tunnels, ini.tunnels
        finally:
            server.close()
    ok, acc, ini = asyncio.run(run())
    assert ok is False and acc == {} and ini == {} and FakeTUN.opened == []


def test_unauthenticated_relay_claim_against_upgraded_session_refused():
    """The 9-byte preamble alone (attacker via the relay) cannot answer the challenge."""
    async def run():
        agent, server, port = await _acceptor({"mesh-as65050": _Session(
            65050, "127.0.0.1", local_nonce=ACC_NONCE, peer_nonce=INI_NONCE)})
        try:
            reader, writer = await asyncio.open_connection("127.0.0.1", port)
            writer.write(b"NCTUN" + struct.pack("!I", 65050) + b"\0" * 32)
            await writer.drain()
            challenge = await reader.readexactly(17)
            verdict = await asyncio.wait_for(reader.read(1), 2)
            writer.close()
            return challenge[:1], verdict, agent.tunnel_manager.tunnels
        finally:
            server.close()
    first, verdict, tunnels = asyncio.run(run())
    assert first == tunnel_mod.TUNNEL_CHALLENGE and verdict == tunnel_mod.TUNNEL_NACK
    assert tunnels == {} and FakeTUN.opened == []


def test_legacy_initiator_detects_refusal_and_is_not_marked_running():
    """Remote FIN during a legacy handshake is a failure, and a later attempt is not
    short-circuited by a dead tunnel entry."""
    async def run():
        agent, server, port = await _acceptor({})  # no session: acceptor closes
        ini = tunnel_mod.TunnelManager(65050)
        try:
            ok = await ini.initiate_tunnel(65100, f"127.0.0.1:{port}", retries=1, retry_delay=0)
            return ok, ini.tunnels
        finally:
            server.close()
    ok, tunnels = asyncio.run(run())
    assert ok is False and tunnels == {}


def _dummy_writer():
    w = _Writer("127.0.0.1")
    w.close = lambda: None
    w.write = lambda data: None
    async def _wc(): return None
    w.wait_closed = _wc
    return w


def test_dead_tunnel_does_not_short_circuit_initiate():
    async def run():
        mgr = tunnel_mod.TunnelManager(65050)
        await mgr._setup_tunnel(65100, asyncio.StreamReader(), _dummy_writer())
        mgr.tunnels[65100].writer = _Writer("127.0.0.1", closing=True)
        called = []
        async def fake_open(host, port):
            called.append(port)
            raise ConnectionRefusedError()
        orig = asyncio.open_connection
        asyncio.open_connection = fake_open
        try:
            ok = await mgr.initiate_tunnel(65100, "127.0.0.1:1", retries=1, retry_delay=0)
        finally:
            asyncio.open_connection = orig
        await mgr.teardown_all()
        return ok, called
    ok, called = asyncio.run(run())
    assert ok is False and called == [1]  # it really retried instead of returning True


def test_claim_rules_for_healthy_tunnel():
    async def run():
        mgr = tunnel_mod.TunnelManager(65100)
        w = _dummy_writer()
        legit = await mgr._setup_tunnel(65050, asyncio.StreamReader(), w, session_epoch=1000.0)
        # unauthenticated (relay opt-in) claim, same epoch -> refused while healthy
        assert await mgr.accept_tunnel(65050, asyncio.StreamReader(), w, session_epoch=1000.0) is False
        assert mgr.tunnels[65050] is legit
        # session re-established later -> replaces
        assert await mgr.accept_tunnel(65050, asyncio.StreamReader(), w, session_epoch=2000.0) is True
        second = mgr.tunnels[65050]
        assert second is not legit and legit.tun_device.closed
        # authenticated / direct same-source claim may replace a live tunnel
        assert await mgr.accept_tunnel(65050, asyncio.StreamReader(), w, session_epoch=2000.0,
                                       may_replace=True) is True
        third = mgr.tunnels[65050]
        assert third is not second
        # dead socket -> replaced even unauthenticated at the same epoch
        third.writer = _Writer("127.0.0.1", closing=True)
        assert await mgr.accept_tunnel(65050, asyncio.StreamReader(), w, session_epoch=2000.0) is True
        await mgr.teardown_all()
    asyncio.run(run())


def test_claim_never_displaces_healthy_tunnel_over_tcp():
    """Relay opt-in legacy claim over TCP against a live tunnel: refused, legit kept."""
    async def run():
        agent, server, port = await _acceptor({"mesh-as65050": _Session(65050, "127.0.0.1", epoch=1000.0)})
        agent.tunnel_any_source = True
        try:
            lr, lw = await asyncio.open_connection("127.0.0.1", port)
            legit = await agent.tunnel_manager._setup_tunnel(65050, lr, lw, session_epoch=1000.0)
            state = await _send(port, b"NCTUN" + struct.pack("!I", 65050))
            await asyncio.sleep(0.1)
            result = (state, agent.tunnel_manager.tunnels.get(65050) is legit, legit.tun_device.closed)
            lw.close()
            await agent.tunnel_manager.teardown_all()
            return result
        finally:
            server.close()
    state, still_legit, legit_closed = asyncio.run(run())
    assert state == "closed" and still_legit and not legit_closed
    assert len(FakeTUN.opened) == 1


def test_tunnel_count_capped_and_reserved():
    async def run():
        mgr = tunnel_mod.TunnelManager(65100, max_tunnels=3)
        w = _dummy_writer()
        results = [await mgr.accept_tunnel(64600 + i, asyncio.StreamReader(), w, session_epoch=1.0)
                   for i in range(6)]
        count = len(mgr.tunnels)
        # initiate_tunnel is capped too (no connection attempted)
        attempted = []
        orig = asyncio.open_connection
        async def fake_open(host, port):
            attempted.append(port)
            raise ConnectionRefusedError()
        asyncio.open_connection = fake_open
        try:
            init_ok = await mgr.initiate_tunnel(64999, "127.0.0.1:2", retries=1, retry_delay=0)
        finally:
            asyncio.open_connection = orig
        await mgr.teardown_all()
        # reservation is check-and-add: a reserved slot counts against the cap
        mgr2 = tunnel_mod.TunnelManager(65100, max_tunnels=1)
        assert mgr2._reserve(1) and not mgr2._reserve(2) and not mgr2._reserve(1)
        return results, count, init_ok, attempted
    results, count, init_ok, attempted = asyncio.run(run())
    assert results == [True, True, True, False, False, False] and count == 3
    assert init_ok is False and attempted == []


def test_concurrent_claims_respect_cap(monkeypatch):
    """Setup awaits (teardown of a stale tunnel); the slot is reserved before that await."""
    async def run():
        mgr = tunnel_mod.TunnelManager(65100, max_tunnels=2)
        w = _dummy_writer()
        orig = mgr.teardown_tunnel
        async def slow_teardown(peer_as):
            await asyncio.sleep(0.05)
            await orig(peer_as)
        monkeypatch.setattr(mgr, "teardown_tunnel", slow_teardown)
        orig_setup = mgr._setup_tunnel
        async def slow_setup(*a, **k):
            await asyncio.sleep(0.05)
            return await orig_setup(*a, **k)
        monkeypatch.setattr(mgr, "_setup_tunnel", slow_setup)
        results = await asyncio.gather(*[mgr.accept_tunnel(64700 + i, asyncio.StreamReader(), w,
                                                           session_epoch=1.0) for i in range(5)])
        count = len(mgr.tunnels)
        await mgr.teardown_all()
        return results, count
    results, count = asyncio.run(run())
    assert sum(results) == 2 and count == 2


def test_session_advertises_fresh_tunnel_nonce_per_open():
    from bgp.session import BGPSession, BGPSessionConfig
    from bgp.constants import CAP_NETCLAW_TUNNEL_AUTH
    cfg = BGPSessionConfig(local_as=65050, local_router_id="1.1.1.1", local_ip="1.1.1.1",
                           peer_as=65100, peer_ip="127.0.0.1", tunnel_endpoint="me:1179")
    session = BGPSession(cfg)
    sent = []
    async def capture(msg):
        sent.append(msg)
    session._send_message = capture
    asyncio.run(session._send_open())
    first = session.tunnel_local_nonce
    asyncio.run(session._send_open())
    assert first and len(first) == 16 and session.tunnel_local_nonce != first
    caps = {c.code: c.value for c in sent[-1].capabilities}
    assert caps[CAP_NETCLAW_TUNNEL_AUTH] == session.tunnel_local_nonce
