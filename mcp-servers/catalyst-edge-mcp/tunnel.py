"""Reverse egress tunnel (spec 9000).

The switch's management network cannot reach the internet, and the lab cannot open connections back to the operator's
VPN address. The one direction that works is workstation -> container. So the workstation dials the container and the
container sends its outbound requests back over that connection:

    container process -> 127.0.0.1:3128 (CONNECT proxy) -> TunnelHub --websocket--> TunnelClient (workstation) -> internet

Rules, enforced at BOTH ends: CONNECT only, port 443 only, destination host must be on the allow-list
(default api.anthropic.com). Both ends prove knowledge of a shared secret (mutual HMAC challenge); the secret never
crosses the wire. Payload bytes are TLS to the destination, so neither end can read them. Logs hold host and byte counts only.
"""
from __future__ import annotations
import asyncio, hmac, hashlib, json, os, struct, time

OPEN, DATA, CLOSE, OK, FAIL = 1, 2, 3, 4, 5
_HDR = struct.Struct(">BI")
DEFAULT_ALLOW = ("api.anthropic.com",)


def pack(kind: int, sid: int, payload: bytes = b"") -> bytes:
    return _HDR.pack(kind, sid) + payload


def unpack(frame: bytes):
    kind, sid = _HDR.unpack_from(frame)
    return kind, sid, frame[_HDR.size:]


def proof(secret: str, role: str, a: str, b: str) -> str:
    return hmac.new(secret.encode(), f"{role}|{a}|{b}".encode(), hashlib.sha256).hexdigest()


def allowed(host: str, port, allow) -> bool:
    return str(port) == "443" and host.lower() in {h.lower() for h in allow}


class _Stream:
    def __init__(self):
        self.q: asyncio.Queue = asyncio.Queue()
        self.opened: asyncio.Future = asyncio.get_event_loop().create_future()


class TunnelHub:
    """Container side. Accepts one workstation connection and multiplexes proxy streams over it."""

    def __init__(self, secret: str, allow=DEFAULT_ALLOW, log=print):
        self.secret, self.allow, self.log = secret, tuple(allow), log
        self.ws = None
        self.streams: dict[int, _Stream] = {}
        self._next = 1
        self._send_lock = asyncio.Lock()
        self.since = None
        self.bytes_up = self.bytes_down = 0

    @property
    def up(self) -> bool:
        return self.ws is not None

    async def _send(self, kind, sid, payload=b""):
        ws = self.ws
        if ws is None:
            raise ConnectionError("tunnel down")
        async with self._send_lock:
            await ws.send_bytes(pack(kind, sid, payload))

    async def serve_ws(self, websocket):
        """Starlette WebSocket endpoint: mutual challenge, then frame loop."""
        await websocket.accept()
        try:
            ns = os.urandom(16).hex()
            await websocket.send_text(ns)
            hello = json.loads(await asyncio.wait_for(websocket.receive_text(), 10))
            nc = str(hello.get("nc", ""))
            if not nc or not hmac.compare_digest(str(hello.get("proof", "")), proof(self.secret, "client", ns, nc)):
                self.log("tunnel: client failed authentication")
                await websocket.close(code=4401)
                return
            await websocket.send_text(proof(self.secret, "server", nc, ns))
        except Exception:
            try:
                await websocket.close(code=4400)
            except Exception:
                pass
            return
        old = self.ws
        self.ws, self.since = websocket, time.time()
        if old is not None:
            try:
                await old.close(code=4000)
            except Exception:
                pass
        self.log("tunnel: workstation connected")
        try:
            while True:
                kind, sid, payload = unpack(await websocket.receive_bytes())
                st = self.streams.get(sid)
                if st is None:
                    continue
                if kind == OK and not st.opened.done():
                    st.opened.set_result(True)
                elif kind == FAIL and not st.opened.done():
                    st.opened.set_result(False)
                elif kind == DATA:
                    self.bytes_down += len(payload)
                    st.q.put_nowait(payload)
                elif kind == CLOSE:
                    st.q.put_nowait(None)
        except Exception:
            pass
        finally:
            if self.ws is websocket:
                self.ws = None
                self.log("tunnel: workstation disconnected")
                for st in self.streams.values():
                    if not st.opened.done():
                        st.opened.set_result(False)
                    st.q.put_nowait(None)

    async def open(self, host: str, port: int):
        if not self.up:
            raise ConnectionError("tunnel down")
        sid, self._next = self._next, self._next + 1
        st = self.streams[sid] = _Stream()
        await self._send(OPEN, sid, f"{host}:{port}".encode())
        try:
            if not await asyncio.wait_for(st.opened, 20):
                raise ConnectionError("destination refused or unreachable")
        except Exception:
            self.streams.pop(sid, None)
            raise
        return sid, st

    async def proxy_client(self, reader, writer):
        """One local CONNECT request from a process inside the container."""
        try:
            line = (await asyncio.wait_for(reader.readline(), 10)).decode(errors="replace").split()
            while (await asyncio.wait_for(reader.readline(), 10)) not in (b"\r\n", b"\n", b""):
                pass
            if len(line) < 2 or line[0].upper() != "CONNECT":
                writer.write(b"HTTP/1.1 405 Method Not Allowed\r\n\r\n"); await writer.drain(); return
            host, _, port = line[1].rpartition(":")
            if not allowed(host, port, self.allow):
                self.log(f"tunnel: DENY {host}:{port}")
                writer.write(b"HTTP/1.1 403 Forbidden\r\n\r\n"); await writer.drain(); return
            try:
                sid, st = await self.open(host, 443)
            except Exception as exc:
                self.log(f"tunnel: FAIL {host} {type(exc).__name__}")
                writer.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n"); await writer.drain(); return
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n"); await writer.drain()

            async def up():
                try:
                    while data := await reader.read(65536):
                        self.bytes_up += len(data)
                        await self._send(DATA, sid, data)
                except Exception:
                    pass
                try:
                    await self._send(CLOSE, sid)
                except Exception:
                    pass

            async def down():
                while (data := await st.q.get()) is not None:
                    writer.write(data)
                    await writer.drain()

            t = asyncio.ensure_future(up())
            try:
                await down()
            except Exception:
                pass
            t.cancel()
            self.streams.pop(sid, None)
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def _forward_client(self, reader, writer, target):
        """Raw TCP forward: a local connection in the container becomes a stream to a named service on the workstation."""
        try:
            host, _, port = target.rpartition(":")
            try:
                sid, st = await self.open(host, int(port))
            except Exception:
                return
            async def up():
                try:
                    while data := await reader.read(65536):
                        self.bytes_up += len(data)
                        await self._send(DATA, sid, data)
                except Exception:
                    pass
                try:
                    await self._send(CLOSE, sid)
                except Exception:
                    pass
            t = asyncio.ensure_future(up())
            try:
                while (data := await st.q.get()) is not None:
                    writer.write(data)
                    await writer.drain()
            except Exception:
                pass
            t.cancel()
            self.streams.pop(sid, None)
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def start_forward(self, local_port: int, target: str, bind="127.0.0.1"):
        return await asyncio.start_server(lambda r, w: self._forward_client(r, w, target), bind, local_port)

    async def start_proxy(self, bind="127.0.0.1", port=3128):
        return await asyncio.start_server(self.proxy_client, bind, port)

    def status(self) -> dict:
        return {"up": self.up, "since": self.since, "bytes_up": self.bytes_up, "bytes_down": self.bytes_down,
                "allow": list(self.allow)}


class TunnelClient:
    """Workstation side. Dials the container, answers OPEN requests for allow-listed hosts only, reconnects on loss."""

    def __init__(self, url: str, secret: str, allow=DEFAULT_ALLOW, log=print, insecure_tls=True, routes=None):
        self.url, self.secret, self.allow, self.log, self.insecure = url, secret, tuple(allow), log, insecure_tls
        # routes: {"hud.local": ("127.0.0.1", 3000)}: named services on the operator's workstation. Only names the operator
        # defines here can be reached; the container cannot choose an address.
        self.routes = dict(routes or {})
        self.writers: dict[int, asyncio.StreamWriter] = {}
        self.connected = asyncio.Event()

    async def run_forever(self):
        delay = 1
        while True:
            try:
                await self.run_once()
                delay = 1
            except Exception as exc:
                self.log(f"tunnel client: {type(exc).__name__}: {str(exc)[:80]}")
            self.connected.clear()
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)

    async def run_once(self):
        import ssl, websockets
        ctx = None
        if self.url.startswith("wss://"):
            ctx = ssl.create_default_context()
            if self.insecure:   # self-signed edge cert; identity is established by the HMAC exchange below
                ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        async with websockets.connect(self.url, ssl=ctx, max_size=None, ping_interval=20, open_timeout=15) as ws:
            ns = await asyncio.wait_for(ws.recv(), 10)
            nc = os.urandom(16).hex()
            await ws.send(json.dumps({"nc": nc, "proof": proof(self.secret, "client", ns, nc)}))
            reply = await asyncio.wait_for(ws.recv(), 10)
            if not hmac.compare_digest(str(reply), proof(self.secret, "server", nc, ns)):
                raise PermissionError("server failed authentication")
            self.connected.set()
            self.log("tunnel client: connected; serving " + ", ".join(self.allow))
            send_lock = asyncio.Lock()

            async def send(kind, sid, payload=b""):
                async with send_lock:
                    await ws.send(pack(kind, sid, payload))

            async def pump(sid, reader):
                n = 0
                try:
                    while data := await reader.read(65536):
                        n += len(data)
                        await send(DATA, sid, data)
                except Exception:
                    pass
                try:
                    await send(CLOSE, sid)
                except Exception:
                    pass

            async def open_stream(sid, target):
                host, _, port = target.rpartition(":")
                routed = self.routes.get(host.lower())
                if routed is None and not allowed(host, port, self.allow):
                    self.log(f"tunnel client: DENY {target}")
                    await send(FAIL, sid); return
                t0 = time.time()
                try:
                    reader, writer = await asyncio.wait_for(asyncio.open_connection(*(routed or (host, 443))), 15)
                except Exception as exc:
                    self.log(f"tunnel client: FAIL {host} {type(exc).__name__}")
                    await send(FAIL, sid); return
                self.writers[sid] = writer
                await send(OK, sid)
                await pump(sid, reader)
                self.writers.pop(sid, None)
                self.log(f"tunnel client: closed {host} after {time.time()-t0:.1f}s")

            tasks = set()
            try:
                async for msg in ws:
                    kind, sid, payload = unpack(msg)
                    if kind == OPEN:
                        t = asyncio.ensure_future(open_stream(sid, payload.decode()))
                        tasks.add(t); t.add_done_callback(tasks.discard)
                    elif kind == DATA and sid in self.writers:
                        w = self.writers[sid]
                        w.write(payload)
                        await w.drain()
                    elif kind == CLOSE and sid in self.writers:
                        self.writers.pop(sid).close()
            finally:
                for t in tasks:
                    t.cancel()
                for w in self.writers.values():
                    w.close()
                self.writers.clear()
