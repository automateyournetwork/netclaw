"""Spec 211 F-021: n2n-mcp identifiers cannot steer the daemon API path.

Drives the real n2n-mcp tool functions against the real daemon ``handle_http``
gate on an ephemeral loopback port, with ``handle_n2n`` replaced by a spy that
records the routed path.
"""
import asyncio
import importlib.util
import socket
import sys
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PROTO = REPO / "mcp-servers" / "protocol-mcp"
sys.path.insert(0, str(PROTO))

from bgp.federation import daemon_api_auth as auth  # noqa: E402


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def daemon(tmp_path, monkeypatch):
    key = tmp_path / "home" / "netclaw-federation" / auth.FILE_NAME
    auth.ensure(key)
    monkeypatch.setenv(auth.FILE_ENV, str(key))
    monkeypatch.delenv("NETCLAW_FEDERATION_SCOPED", raising=False)
    mod = _load("bgp_daemon_211_segments", PROTO / "bgp-daemon-v2.py")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    mod.API_PORT = port
    mod._daemon_key = auth.DaemonKey(key)
    mod._speaker = None
    seen = []

    async def spy(method, path, body):
        seen.append((method, path))
        return 200, {"ok": True}
    mod.handle_n2n = spy
    loop = asyncio.new_event_loop()
    server = loop.run_until_complete(asyncio.start_server(mod.handle_http, "127.0.0.1", port))
    thread = threading.Thread(target=loop.run_forever, daemon=True)
    thread.start()
    n2n = _load("n2n_mcp_211_segments", REPO / "mcp-servers" / "n2n-mcp" / "server.py")
    n2n.BGP_DAEMON_API = f"http://127.0.0.1:{port}"
    yield n2n, seen
    loop.call_soon_threadsafe(loop.stop)
    thread.join(5)
    server.close()
    loop.run_until_complete(server.wait_closed())
    loop.close()


def _fn(tool):
    return getattr(tool, "fn", tool)


def test_valid_identifiers_reach_their_routes(daemon):
    n2n, seen = daemon
    asyncio.run(_fn(n2n.n2n_peer_capabilities)("as65001-4.4.4.4"))
    asyncio.run(_fn(n2n.n2n_task_status)("6f1c2b8e-1d2a-4b4e-9c55-0a1b2c3d4e5f"))
    asyncio.run(_fn(n2n.n2n_replicate_delete)("as65001-4.4.4.4", "knowledge:documents"))
    assert [p for _, p in seen] == [
        "/n2n/peers/as65001-4.4.4.4/inventory",
        "/n2n/tasks/6f1c2b8e-1d2a-4b4e-9c55-0a1b2c3d4e5f",
        "/n2n/replicate/as65001-4.4.4.4/knowledge:documents",
    ]


@pytest.mark.parametrize("peer", [
    "../../status", "as65001-../admin", "as1/x", "as1%2F..%2Fstatus", "as1?x=1",
    "as1#frag", " as1", "", "..",
])
def test_traversal_and_delimiters_never_reach_the_daemon(daemon, peer):
    n2n, seen = daemon
    with pytest.raises(ValueError, match="invalid peer"):
        asyncio.run(_fn(n2n.n2n_peer_capabilities)(peer))
    with pytest.raises(ValueError, match="invalid peer"):
        asyncio.run(_fn(n2n.n2n_replicate_delete)(peer, "knowledge:documents"))
    with pytest.raises(ValueError, match="invalid approval_id"):
        asyncio.run(_fn(n2n.n2n_approve)(peer or "/"))
    assert seen == []


def test_task_wait_reports_invalid_id_without_a_request(daemon):
    n2n, seen = daemon
    out = asyncio.run(_fn(n2n.n2n_task_wait)("../../members", timeout_seconds=10))
    assert "invalid task_id" in out and seen == []
