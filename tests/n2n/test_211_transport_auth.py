"""Spec 211 (NCA-2026-11-16) F-003 residual: opt-in BGP transport hardening.

Per-peer import prefix allow-list, max-prefix with NOTIFICATION Cease/1
(RFC 4486), and TCP-MD5 (RFC 2385, Linux only, refused elsewhere). The
cross-host TCP-MD5 proof runs two Linux containers; its transcript is
specs/211-security-audit/evidence/A-transport-auth.txt. Here: the pure logic,
the struct layout, the refusal paths, and a real loopback BGP session that is
torn down for exceeding its prefix limit.
"""
import asyncio
import importlib.util
import socket
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PROTO = REPO / "mcp-servers" / "protocol-mcp"
sys.path.insert(0, str(PROTO))

import bgp.transport_security as ts  # noqa: E402
from bgp.agent import BGPAgent  # noqa: E402
from bgp.session import BGPSessionConfig  # noqa: E402
from bgp.constants import ERR_CEASE, ERR_CEASE_MAX_PREFIX, STATE_IDLE  # noqa: E402


def _load_daemon(name):
    spec = importlib.util.spec_from_file_location(name, PROTO / "bgp-daemon-v2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def daemon():
    return _load_daemon("bgp_daemon_211_transport")


@pytest.fixture(autouse=True)
def clean_md5_registry():
    ts._MD5_PEERS.clear()
    yield
    ts._MD5_PEERS.clear()


# ---- import prefix allow-list -------------------------------------------

def test_211_prefix_rules_parse_and_match():
    rules = ts.parse_import_prefixes(["10.0.0.0/8 le 24", {"prefix": "192.0.2.0/24"},
                                      "2001:db8::/32 ge 48 le 64", "198.51.100.0/24 ge 25"])
    assert ts.prefix_permitted(rules, "10.1.2.0/24")
    assert not ts.prefix_permitted(rules, "10.1.2.0/25")          # longer than le 24
    assert ts.prefix_permitted(rules, "192.0.2.0/24")
    assert not ts.prefix_permitted(rules, "192.0.2.128/25")       # exact rule
    assert ts.prefix_permitted(rules, "2001:db8:1::/48")
    assert not ts.prefix_permitted(rules, "2001:db8::/32")        # shorter than ge 48
    assert ts.prefix_permitted(rules, "198.51.100.128/25")        # ge alone means le max
    assert ts.prefix_permitted(rules, "198.51.100.255/32")
    assert not ts.prefix_permitted(rules, "203.0.113.0/24")


def test_211_prefix_rules_absent_vs_empty():
    assert ts.parse_import_prefixes(None) is None
    assert ts.prefix_permitted(None, "203.0.113.0/24")            # unset = unchanged
    assert not ts.prefix_permitted(ts.parse_import_prefixes([]), "203.0.113.0/24")
    assert ts.parse_import_prefixes("10.0.0.0/8 le 16, 192.0.2.0/24")[1].network.prefixlen == 24


@pytest.mark.parametrize("bad", ["10.0.0.1/8", "10.0.0.0/8 le 4", "10.0.0.0/8 ge 30 le 20",
                                 "10.0.0.0/8 le", "10.0.0.0/8 eq 9", 7, {"ge": 9}])
def test_211_prefix_rules_reject_malformed(bad):
    with pytest.raises(ts.TransportConfigError):
        ts.parse_import_prefixes([bad])


def test_211_max_prefix_notification_data_layout():
    # RFC 4486 section 4: AFI (2) + SAFI (1) + upper bound (4)
    assert ts.max_prefix_notification_data(1, 1, 5) == b"\x00\x01\x01\x00\x00\x00\x05"
    assert ts.parse_max_prefix(None) == 0 and ts.parse_max_prefix("25") == 25
    with pytest.raises(ts.TransportConfigError):
        ts.parse_max_prefix(-1)


# ---- TCP-MD5 struct + refusal -------------------------------------------

def test_211_md5sig_struct_layout_ipv4():
    raw = ts.build_md5sig("192.0.2.9", b"s3cret", socket.AF_INET)
    assert len(raw) == 216                                        # sizeof(struct tcp_md5sig)
    assert struct.unpack("=H", raw[:2])[0] == socket.AF_INET
    assert raw[4:8] == socket.inet_aton("192.0.2.9")
    assert struct.unpack("=BBHi", raw[128:136]) == (0, 0, 6, 0)
    assert raw[136:142] == b"s3cret" and raw[142:] == b"\0" * 74


def test_211_md5sig_ipv4_peer_on_ipv6_socket_is_mapped():
    raw = ts.build_md5sig("192.0.2.9", b"k", socket.AF_INET6)
    assert struct.unpack("=H", raw[:2])[0] == socket.AF_INET6
    assert raw[8:24] == socket.inet_pton(socket.AF_INET6, "::ffff:192.0.2.9")
    with pytest.raises(ts.TransportConfigError):
        ts.build_md5sig("2001:db8::1", b"k", socket.AF_INET)


def test_211_md5_key_bounds():
    with pytest.raises(ts.TransportConfigError):
        ts.validate_md5_key("", "p")
    with pytest.raises(ts.TransportConfigError):
        ts.validate_md5_key("x" * 81, "p")
    assert ts.validate_md5_key("x" * 80, "p") == b"x" * 80


def test_211_md5_refused_off_linux(monkeypatch, daemon):
    monkeypatch.setattr(ts, "md5_supported", lambda: False)
    with pytest.raises(ts.TransportConfigError, match="Refusing to start the peer"):
        daemon.peer_transport_options({"ip": "192.0.2.9", "as": 65010, "md5_password": "k"})
    agent = BGPAgent(65100, "10.100.100.100")
    cfg = BGPSessionConfig(local_as=65100, local_router_id="10.100.100.100", local_ip="10.100.100.100",
                           peer_as=65010, peer_ip="192.0.2.9", md5_password=b"k")
    with pytest.raises(ts.TransportConfigError):
        agent.add_peer(cfg)
    assert "192.0.2.9" not in agent.sessions
    # and an outbound signed dial is refused, not downgraded
    with pytest.raises(ts.TransportConfigError):
        asyncio.run(ts.open_connection("192.0.2.9", 179, md5_key=b"k"))


@pytest.mark.parametrize("peer", [
    {"as": 65010, "accept_any_source": True, "md5_password": "k"},
    {"as": 65010, "ip": "relay.example", "hostname": True, "md5_password": "k"},
])
def test_211_md5_needs_literal_ip(monkeypatch, daemon, peer):
    monkeypatch.setattr(ts, "md5_supported", lambda: True)
    with pytest.raises(ts.TransportConfigError, match="literal peer IP"):
        daemon.peer_transport_options(peer)


def test_211_daemon_options_unset_means_unchanged(daemon):
    opts = daemon.peer_transport_options({"ip": "192.0.2.9", "as": 65010}, environ={})
    assert opts == {"import_prefixes": None, "max_prefix": 0, "max_prefix_restart": 0, "md5_password": None}


def test_211_daemon_md5_key_sources(monkeypatch, daemon):
    monkeypatch.setattr(ts, "md5_supported", lambda: True)
    env = {"PEER_KEY": "from-env", "NETCLAW_BGP_MD5_192_0_2_9": "implicit"}
    by_env = daemon.peer_transport_options({"ip": "192.0.2.9", "as": 1, "md5_password_env": "PEER_KEY"}, env)
    assert by_env["md5_password"] == b"from-env"
    implicit = daemon.peer_transport_options({"ip": "192.0.2.9", "as": 1}, env)
    assert implicit["md5_password"] == b"implicit"
    with pytest.raises(ts.TransportConfigError, match="unset or empty"):
        daemon.peer_transport_options({"ip": "192.0.2.9", "as": 1, "md5_password_env": "MISSING"}, env)


def test_211_md5_password_never_in_repr():
    cfg = BGPSessionConfig(local_as=1, local_router_id="1.1.1.1", local_ip="1.1.1.1",
                           peer_as=2, peer_ip="192.0.2.9", md5_password=b"topsecret")
    assert "topsecret" not in repr(cfg)


def test_211_signed_dial_registry_matches_address_and_port():
    ts.register_md5_peer("192.0.2.9", 1179, b"k")
    assert ts.md5_key_for("192.0.2.9", 1179) == b"k"
    assert ts.md5_key_for("::ffff:192.0.2.9", 1179) == b"k"
    assert ts.md5_key_for("192.0.2.9", 443) is None              # other listener: unsigned
    assert ts.md5_key_for("relay.example", 1179) is None


def test_211_unregistered_dial_is_plain_open_connection():
    async def run():
        server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        reader, writer = await ts.open_connection("127.0.0.1", port)
        writer.close()
        server.close()
        return True
    assert asyncio.run(run())


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="TCP_MD5SIG is Linux only")
def test_211_md5_setsockopt_accepted_by_linux_kernel():
    import errno
    with socket.socket() as sock:
        try:
            ts.set_md5(sock, "192.0.2.9", b"k")
        except OSError as error:
            if error.errno == errno.ENOPROTOOPT:                  # kernel built without TCP_MD5SIG
                pytest.skip("kernel lacks CONFIG_TCP_MD5SIG (the daemon refuses such peers)")
            raise
        ts.set_md5(sock, "192.0.2.9", b"")                        # empty key deletes


# ---- real loopback session: filter + max-prefix teardown ----------------

def _open(asn, rid="192.0.2.66"):
    caps = bytes([1, 4, 0, 1, 0, 1]) + bytes([65, 4]) + struct.pack("!I", asn)
    opt = bytes([2, len(caps)]) + caps
    body = struct.pack("!BHH", 4, asn, 90) + socket.inet_aton(rid) + bytes([len(opt)]) + opt
    return b"\xff" * 16 + struct.pack("!HB", 19 + len(body), 1) + body


KEEPALIVE = b"\xff" * 16 + struct.pack("!HB", 19, 4)


def _update(asn, prefixes, next_hop="127.0.0.1"):
    attrs = bytes([0x40, 1, 1, 0])                                       # ORIGIN IGP
    attrs += bytes([0x40, 2, 6, 2, 1]) + struct.pack("!I", asn)          # AS_PATH (4-octet)
    attrs += bytes([0x40, 3, 4]) + socket.inet_aton(next_hop)            # NEXT_HOP
    nlri = b""
    for prefix in prefixes:
        net, plen = prefix.split("/")
        plen = int(plen)
        nlri += bytes([plen]) + socket.inet_aton(net)[:(plen + 7) // 8]
    body = struct.pack("!H", 0) + struct.pack("!H", len(attrs)) + attrs + nlri
    return b"\xff" * 16 + struct.pack("!HB", 19 + len(body), 2) + body


async def _read_msgs(reader, until_type, timeout=5.0):
    msgs = []
    deadline = asyncio.get_running_loop().time() + timeout
    while True:
        remaining = deadline - asyncio.get_running_loop().time()
        head = await asyncio.wait_for(reader.readexactly(19), remaining)
        length, mtype = struct.unpack("!HB", head[16:19])
        body = await asyncio.wait_for(reader.readexactly(length - 19), remaining) if length > 19 else b""
        msgs.append((mtype, body))
        if mtype == until_type:
            return msgs


async def _peer_session(max_prefix=0, import_prefixes=None, restart=0):
    agent = BGPAgent(65100, "10.100.100.100", listen_ip="127.0.0.1", listen_port=0)
    agent.add_peer(BGPSessionConfig(
        local_as=65100, local_router_id="10.100.100.100", local_ip="10.100.100.100",
        peer_as=65010, peer_ip="127.0.0.1", passive=True, hold_time=90,
        max_prefix=max_prefix, max_prefix_restart=restart,
        import_prefixes=ts.parse_import_prefixes(import_prefixes)))
    await agent.start_peer("127.0.0.1")
    server = await asyncio.start_server(agent._handle_incoming_connection, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(_open(65010))
    await writer.drain()
    await _read_msgs(reader, 4)                                  # their OPEN + KEEPALIVE
    writer.write(KEEPALIVE)
    await writer.drain()
    session = agent.sessions["127.0.0.1"]
    for _ in range(50):
        if session.is_established():
            break
        await asyncio.sleep(0.05)
    assert session.is_established()
    return agent, server, port, session, reader, writer


def test_211_import_filter_drops_unlisted_prefixes():
    async def run():
        agent, server, _, session, reader, writer = await _peer_session(import_prefixes=["10.0.0.0/8 le 24"])
        try:
            writer.write(_update(65010, ["10.1.0.0/16", "203.0.113.0/24", "10.2.3.0/24"]))
            await writer.drain()
            await asyncio.sleep(0.5)
            return sorted(session.adj_rib_in.get_prefixes()), session.stats.get("routes_filtered")
        finally:
            writer.close()
            await session.stop()
            server.close()
    held, filtered = asyncio.run(run())
    assert held == ["10.1.0.0/16", "10.2.3.0/24"] and filtered == 1


def test_211_max_prefix_sends_cease_1_and_tears_down():
    async def run():
        agent, server, port, session, reader, writer = await _peer_session(max_prefix=3, restart=60)
        try:
            writer.write(_update(65010, [f"10.0.{i}.0/24" for i in range(5)]))
            await writer.drain()
            msgs = await _read_msgs(reader, 3)                        # NOTIFICATION
            tail = await asyncio.wait_for(reader.read(100), 3.0)      # then EOF
            state = session.fsm.state
            held = session.adj_rib_in.get_prefixes()
            # hold-down: an immediate reconnect is refused before any OPEN exchange
            r2, w2 = await asyncio.open_connection("127.0.0.1", port)
            w2.write(_open(65010))
            await w2.drain()
            refused = await asyncio.wait_for(r2.read(100), 3.0)
            w2.close()
            return msgs[-1][1], tail, state, held, refused
        finally:
            writer.close()
            await session.stop()
            server.close()
    notif, tail, state, held, refused = asyncio.run(run())
    assert notif[0] == ERR_CEASE and notif[1] == ERR_CEASE_MAX_PREFIX
    assert notif[2:] == b"\x00\x01\x01\x00\x00\x00\x03"            # AFI 1, SAFI 1, limit 3
    assert tail == b"" and state == STATE_IDLE and held == []
    assert refused == b""


def test_211_no_limit_configured_accepts_everything():
    async def run():
        agent, server, _, session, reader, writer = await _peer_session()
        try:
            writer.write(_update(65010, [f"10.0.{i}.0/24" for i in range(50)]))
            await writer.drain()
            await asyncio.sleep(0.5)
            return len(session.adj_rib_in.get_prefixes()), session.is_established()
        finally:
            writer.close()
            await session.stop()
            server.close()
    assert asyncio.run(run()) == (50, True)


def test_211_mesh_session_recreation_keeps_controls():
    agent = BGPAgent(65100, "10.100.100.100")
    rules = ts.parse_import_prefixes(["10.0.0.0/8"])
    tmpl = BGPSessionConfig(local_as=65100, local_router_id="10.100.100.100", local_ip="10.100.100.100",
                            peer_as=65010, peer_ip="mesh-as65010", accept_any_source=True,
                            import_prefixes=rules, max_prefix=7, max_prefix_restart=30)
    session = agent._auto_create_mesh_session(65010, "198.51.100.7", None, template=tmpl)
    assert (session.config.import_prefixes, session.config.max_prefix,
            session.config.max_prefix_restart) == (rules, 7, 30)
    agent.default_max_prefix = 50
    auto = agent._auto_create_mesh_session(65020, "198.51.100.8", None)
    assert auto.config.max_prefix == 50 and auto.config.import_prefixes is None


# ---- wizard ---------------------------------------------------------------

def _wizard_fn(name):
    text = (REPO / "scripts" / "peering-setup.sh").read_text()
    start = text.index(f"{name}() {{")
    return text[start:text.index("\n}\n", start) + 3]


def test_211_wizard_hardening_prompt_builds_peer_json():
    script = ("ask(){ local v=\"$1\" d=\"${3:-}\" i; read -r i; printf -v \"$v\" '%s' \"${i:-$d}\"; }\n"
              "log_warn(){ echo \"WARN $*\" >&2; }\n"
              + _wizard_fn("ask_peer_hardening")
              + "ask_peer_hardening AS65010 100\nprintf '%s' \"$PEER_HARDENING\"\n")
    out = subprocess.run(["bash", "-c", script], input="\n10.0.0.0/8 le 24, bogus;rm, 192.0.2.0/24\n",
                         capture_output=True, text=True, check=True)
    assert out.stdout == (',"max_prefix":100,"max_prefix_restart":60,'
                          '"import_prefixes":["10.0.0.0/8 le 24","192.0.2.0/24"]')
    assert "Skipping import prefix 'bogus;rm'" in out.stderr
    empty = subprocess.run(["bash", "-c", script], input="0\n\n", capture_output=True, text=True, check=True)
    assert empty.stdout == ""


def test_211_wizard_warns_on_accept_any_source_and_offers_md5():
    text = (REPO / "scripts" / "peering-setup.sh").read_text()
    assert "matched by AS number only (accept_any_source)" in text
    assert "has no prefix limit or filter" in text
    assert 'ask_peer_md5 "$PROTO_PEER_IP"' in text
    assert "IFS= read -rs key" in text                           # MD5 key never echoed
    assert "Use it only on an isolated lab segment" in text
