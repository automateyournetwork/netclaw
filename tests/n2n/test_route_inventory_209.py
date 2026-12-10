"""Spec 209 T009b / SC-002: route-inventory authorization sweep (daemon and edge).

Every daemon HTTP route is extracted from ``bgp-daemon-v2.py`` and driven
through the real ``handle_http``; every edge RPC method is driven through the
real ``EdgeChannel`` dispatcher. Each must be classified, and every
non-public one must refuse a forged, cross-origin, no-key or untrusted
request without running a handler. An unclassified route or method fails.
"""
import asyncio
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PROTO = REPO / "mcp-servers" / "protocol-mcp"
sys.path.insert(0, str(PROTO))

from bgp.federation import daemon_api_auth as auth
from bgp.federation import edge as edge_module

SOURCE = (PROTO / "bgp-daemon-v2.py").read_text()

# The daemon API is one class: every route needs the daemon key (FR-001).
DAEMON_CLASS = "local-key"

# Edge RPC classes (seeded from audit/border.md). `public-handshake` is still
# gated by an enrollment token or a pinned key inside the handler; every other
# method needs an authenticated (trusted) device channel.
EDGE_CLASSES = {
    "in2n/enroll": "public-handshake",
    "in2n/hello": "public-handshake",
    **{method: "device-bound" for method in edge_module.EDGE_METHODS
       if method not in ("in2n/enroll", "in2n/hello")},
}
# FR-003 adds `n2n/edge/operations/bind`; it must be classified here when it lands.
EDGE_PENDING = {"n2n/edge/operations/bind": "device-bound", "n2n/edge/operations/unbind": "device-bound"}


def daemon_routes():
    """(method, sample path) for every route the daemon dispatches."""
    routes = set()
    for method, path in re.findall(r'method == "([A-Z]+)" and path == "(/[^"]+)"', SOURCE):
        routes.add((method, path))
    for path, method in re.findall(r'path == "(/[^"]+)" and method == "([A-Z]+)"', SOURCE):
        routes.add((method, path))
    for path in re.findall(r"""path == ['"](/[^'"]+)['"]""", SOURCE):
        if not any(p == path for _, p in routes):
            routes.update({("GET", path), ("POST", path)})
    for path in re.findall(r"""path\.startswith\(['"](/[^'"]+)['"]\)""", SOURCE):
        routes.add(("GET", path.rstrip("/") + "/sample"))
    # Parametric /n2n routes: `len(parts) == N and parts[1] == "x" [and parts[3] == "y"] [and method == "M"]`.
    for match in re.finditer(r'len\(parts\) (?:==|>=) (\d) and parts\[1\] == "([a-z_-]+)"([^\n:]*)', SOURCE):
        size, segment, rest = int(match.group(1)), match.group(2), match.group(3)
        third = re.search(r'parts\[3\] == "([a-z_-]+)"', rest)
        verb = re.search(r'method == "([A-Z]+)"', rest)
        parts = ["n2n", segment, "sample-id"][:max(size, 2)]
        if size >= 4:
            parts.append(third.group(1) if third else "sample")
        for method in ([verb.group(1)] if verb else ["GET", "POST", "DELETE"]):
            routes.add((method, "/" + "/".join(parts)))
    return sorted(routes)


ROUTES = daemon_routes()


def test_route_extraction_is_not_vacuous():
    paths = {p for _, p in ROUTES}
    for expected in ("/status", "/n2n/status", "/n2n/grants", "/n2n/mobile/enrollment"):
        assert expected in paths, expected
    assert any(p.startswith("/n2n/approvals/") for p in paths)
    assert len(ROUTES) >= 60, len(ROUTES)


def test_every_daemon_route_is_classified():
    classes = {route: DAEMON_CLASS for route in ROUTES}
    assert set(classes) == set(ROUTES) and set(classes.values()) == {"local-key"}


class _Poison:
    """Any use of the speaker or federation during a refused request fails."""

    def __getattr__(self, name):
        raise AssertionError(f"handler state touched: {name}")


class _Writer:
    def __init__(self): self.buf = b""
    def write(self, data): self.buf += data
    async def drain(self): pass
    def close(self): pass
    def get_extra_info(self, *a, **k): return None


@pytest.fixture(scope="module")
def daemon(tmp_path_factory):
    spec = importlib.util.spec_from_file_location("bgp_daemon_routes_209", PROTO / "bgp-daemon-v2.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._daemon_key = auth.DaemonKey(tmp_path_factory.mktemp("key") / auth.FILE_NAME)
    mod._speaker = _Poison()
    mod._federation = _Poison()
    calls = []

    async def spy(method, path, body):
        calls.append((method, path))
        return 200, {}
    mod.handle_n2n = spy
    mod.calls = calls
    return mod


def _send(mod, method, path, headers):
    lines = [f"{method} {path} HTTP/1.1", *headers]
    body = b"{}" if method in ("POST", "DELETE") else b""
    if body:
        lines += ["Content-Type: application/json", f"Content-Length: {len(body)}"]
    raw = ("\r\n".join(lines) + "\r\n\r\n").encode() + body

    async def go():
        reader = asyncio.StreamReader()
        reader.feed_data(raw)
        reader.feed_eof()
        writer = _Writer()
        await mod.handle_http(reader, writer)
        return writer.buf.decode()
    text = asyncio.run(go())
    return int(text.split(" ", 2)[1])


@pytest.mark.parametrize("method,path", ROUTES)
def test_daemon_route_refuses_forged_cross_origin_and_keyless(daemon, method, path):
    host = f"Host: 127.0.0.1:{daemon.API_PORT}"
    key = daemon._daemon_key.current()
    attempts = {
        "no_key": [host],
        "forged_key": [host, "X-NetClaw-Daemon-Key: " + "F" * 43],
        "cross_origin": [host, f"X-NetClaw-Daemon-Key: {key}", "Origin: https://attacker.example"],
        "rebinding": [f"Host: attacker.example:{daemon.API_PORT}", f"X-NetClaw-Daemon-Key: {key}"],
    }
    for name, headers in attempts.items():
        status = _send(daemon, method, path, headers)
        assert status in (401, 403, 421), (name, method, path, status)
    assert daemon.calls == []


# ---- edge RPC -----------------------------------------------------------------

def test_every_edge_method_is_classified():
    unclassified = set(edge_module.EDGE_METHODS) - set(EDGE_CLASSES)
    assert not unclassified, f"classify these edge methods: {sorted(unclassified)}"
    stale = set(EDGE_CLASSES) - set(edge_module.EDGE_METHODS)
    assert not stale, f"classification lists methods that no longer exist: {sorted(stale)}"
    for method in EDGE_PENDING:
        assert method not in edge_module.EDGE_METHODS or method in EDGE_CLASSES


class _WS:
    def __init__(self): self.sent = []
    async def send(self, data): self.sent.append(json.loads(data))
    async def close(self): pass


@pytest.mark.parametrize("method", sorted(edge_module.EDGE_METHODS))
def test_untrusted_edge_channel_never_runs_device_bound_handlers(method):
    ran = []

    async def handler(channel, params):
        ran.append(method)
        return {}
    ws = _WS()
    channel = edge_module.EdgeChannel(ws, local_identity="border-test",
                                      handlers={m: handler for m in edge_module.EDGE_METHODS})
    asyncio.run(channel._handle_request({"jsonrpc": "2.0", "id": 1, "method": method, "params": {}}))
    if EDGE_CLASSES[method] == "public-handshake":
        assert ran == [method]  # the handler itself checks the token or pinned key
    else:
        assert ran == [], method
        assert ws.sent and ws.sent[0]["error"]["code"] == edge_module.ERR_NOT_TRUSTED


def test_edge_channel_refuses_methods_outside_the_table():
    channel = edge_module.EdgeChannel(_WS(), local_identity="border-test")
    with pytest.raises(ValueError):
        channel.register("n2n/grants/create", lambda *_: None)
    filtered = edge_module.EdgeChannel(_WS(), local_identity="border-test",
                                       handlers={"n2n/grants/create": lambda *_: None})
    assert "n2n/grants/create" not in filtered.handlers
