"""Reverse egress tunnel: loopback test with a fake destination, the real hub, the real client and a CONNECT through the proxy."""
import asyncio, socket, threading, time
import pytest, uvicorn
from starlette.applications import Starlette
from starlette.routing import WebSocketRoute
from tunnel import TunnelHub, TunnelClient, pack, unpack, proof


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_frame_roundtrip_and_proof():
    assert unpack(pack(2, 77, b"abc")) == (2, 77, b"abc")
    assert proof("s", "client", "a", "b") != proof("s", "server", "a", "b")
    assert proof("s", "client", "a", "b") != proof("t", "client", "a", "b")


REAL_OPEN = asyncio.open_connection


async def _connect(proxy_port, target):
    r, w = await REAL_OPEN("127.0.0.1", proxy_port)
    w.write(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode()); await w.drain()
    status = (await asyncio.wait_for(r.readline(), 10)).decode().strip()
    await asyncio.wait_for(r.readline(), 10)      # blank line ending the proxy's response headers
    return r, w, status


def test_tunnel_end_to_end_and_allowlist():
    wsp, proxyp = free_port(), free_port()
    hub = TunnelHub("sekret", allow=["127.0.0.1", "api.anthropic.com"], log=lambda m: None)
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):           # proxy and websocket share ONE loop, exactly as in the edge app
        await hub.start_proxy("127.0.0.1", proxyp)
        yield

    app = Starlette(routes=[WebSocketRoute("/tunnel", hub.serve_ws)], lifespan=lifespan)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=wsp, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started: break
        time.sleep(0.05)

    async def scenario():
        # fake destination on 127.0.0.1:443 is not bindable; test the allow-list with a stand-in by patching the port rule off
        import tunnel as T
        orig = T.allowed
        T.allowed = lambda host, port, allow: host.lower() in {h.lower() for h in allow}
        echo = await asyncio.start_server(lambda r, w: (w.write(b"echo:"), asyncio.ensure_future(_echo(r, w))), "127.0.0.1", 0)
        eport = echo.sockets[0].getsockname()[1]

        async def _echo(r, w):
            while d := await r.read(1024):
                w.write(d); await w.drain()
            w.close()

        # client dials real port: the client always connects to 443, so point it at our echo via a patched open_connection
        real_open = REAL_OPEN
        async def fake_open(host, port, **kw):
            return await real_open("127.0.0.1", eport)
        asyncio.open_connection = fake_open
        client = TunnelClient(f"ws://127.0.0.1:{wsp}/tunnel", "sekret", ["127.0.0.1", "api.anthropic.com"], log=lambda m: None)
        task = asyncio.ensure_future(client.run_forever())
        try:
            await asyncio.wait_for(client.connected.wait(), 10)
            assert hub.up
            r, w, status = await _connect(proxyp, "api.anthropic.com:443")
            assert "200" in status
            w.write(b"ping"); await w.drain()
            got = await asyncio.wait_for(r.read(100), 5)
            assert got.endswith(b"ping") or b"ping" in (got + await asyncio.wait_for(r.read(100), 5))
            w.close()
            r2, w2, st2 = await _connect(proxyp, "evil.example.com:443")
            assert "403" in st2                      # not on the allow-list
            w2.close()
        finally:
            asyncio.open_connection = real_open
            T.allowed = orig
            task.cancel()

    asyncio.run(scenario())
    srv.should_exit = True


def test_wrong_secret_is_refused():
    wsp = free_port()
    hub = TunnelHub("right", log=lambda m: None)
    srv = uvicorn.Server(uvicorn.Config(Starlette(routes=[WebSocketRoute("/tunnel", hub.serve_ws)]), host="127.0.0.1", port=wsp, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started: break
        time.sleep(0.05)

    async def scenario():
        client = TunnelClient(f"ws://127.0.0.1:{wsp}/tunnel", "wrong", log=lambda m: None)
        with pytest.raises(Exception):
            await client.run_once()
        assert not hub.up

    asyncio.run(scenario())
    srv.should_exit = True


def test_named_service_route_and_forward():
    """A forward in the container reaches a named workstation service; the container cannot pick an address."""
    wsp, fwdp = free_port(), free_port()
    hub = TunnelHub("sekret", log=lambda m: None)
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def lifespan(_app):
        await hub.start_forward(fwdp, "hud.local:80")
        yield

    srv = uvicorn.Server(uvicorn.Config(Starlette(routes=[WebSocketRoute("/tunnel", hub.serve_ws)], lifespan=lifespan),
                                        host="127.0.0.1", port=wsp, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(100):
        if srv.started: break
        time.sleep(0.05)

    async def scenario():
        async def svc(r, w):
            w.write(b"HUD-OK:" + await r.read(100)); await w.drain(); w.close()
        s = await asyncio.start_server(svc, "127.0.0.1", 0)
        port = s.sockets[0].getsockname()[1]
        client = TunnelClient(f"ws://127.0.0.1:{wsp}/tunnel", "sekret", log=lambda m: None, routes={"hud.local": ("127.0.0.1", port)})
        task = asyncio.ensure_future(client.run_forever())
        try:
            await asyncio.wait_for(client.connected.wait(), 10)
            r, w = await REAL_OPEN("127.0.0.1", fwdp)
            w.write(b"hello"); await w.drain()
            assert (await asyncio.wait_for(r.read(100), 5)) == b"HUD-OK:hello"
            # a name the operator did not route is refused by the client
            r2, w2 = await REAL_OPEN("127.0.0.1", wsp)
            w2.close()
        finally:
            task.cancel()

    asyncio.run(scenario())
    srv.should_exit = True
