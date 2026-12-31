"""NCFED channel: framing, handshake, and JSON-RPC 2.0 dispatch.

Framing (contracts/n2n-wire-protocol.md):
    [4-byte big-endian length][1-byte flags][UTF-8 JSON-RPC 2.0 payload]
    flags bit0 = continuation (chunk of a larger message)

The channel is a single TCP connection multiplexed on the mesh port via the
NCFED discrimination magic. It carries JSON-RPC 2.0 requests/responses and
notifications. Methods are registered by the manager/inventory/invocation/chat
modules; everything except n2n/hello is rejected until the peer is federated.
"""

import asyncio
import json
import logging
import os
import struct
import time
from typing import Awaitable, Callable, Optional

from ..constants import (
    NCFED_MAGIC, NCFED_MAX_PAYLOAD, NCFED_FLAG_CONTINUATION,
    NCFED_HEARTBEAT_INTERVAL, NCFED_HEARTBEAT_MISS_LIMIT,
    NCFED_MAX_MESSAGE, NCFED_REASSEMBLY_TIMEOUT,
)

logger = logging.getLogger("n2n.channel")

def heartbeat_policy(env):
    """Optionally send more frequent eN2N heartbeats without shortening a peer's receive window."""
    raw = env.get("N2N_CHANNEL_HEARTBEAT_S")
    if raw is None:
        return NCFED_HEARTBEAT_INTERVAL, NCFED_HEARTBEAT_MISS_LIMIT
    if raw not in ("10", "15", "30"):
        raise ValueError("N2N_CHANNEL_HEARTBEAT_S must be 10, 15 or 30")
    interval = int(raw)
    window = NCFED_HEARTBEAT_INTERVAL * NCFED_HEARTBEAT_MISS_LIMIT
    return interval, (window + interval - 1) // interval


# Shared across channels: reconnecting must not create a fresh dispatch budget.
_MAX_DISPATCH_TASKS = 64
_MAX_DISPATCH_BYTES = 32 * 1024 * 1024
_DISPATCH_RESERVATIONS: dict = {}


# Feature 100 (FR-033): the inbound-call ARRIVAL event.
#
# Emitted on the `n2n.invocation` logger even though it originates here, because this
# is the operator-facing channel for inbound calls and the documented watch set is
# `n2n\.(audit|invocation)` (quickstart.md §2). The 2026-08-06 incident happened partly
# because the observer's filter matched n2n.invocation but the only existing line came
# from n2n.audit — so arrival and decision now both land in that watch.
#
# `_handle_request` is the single dispatch point for every inbound method, which is why
# arrival is logged here rather than in each of Invoker's 8+ handlers: per-handler
# logging would inevitably drift as handlers are added.
arrival_logger = logging.getLogger("n2n.invocation")

# Routine presence/housekeeping traffic, excluded from arrival logging. A DENYLIST, not
# an allowlist, deliberately: any newly added capability method gets arrival visibility
# automatically, which is the FR's intent. n2n/heartbeat in particular fires on a timer
# and would swamp the very signal this feature exists to surface.
_ARRIVAL_QUIET_METHODS = frozenset({
    "n2n/hello",
    "n2n/heartbeat",
    "n2n/consent_state",
    "n2n/endpoint_update",
    "n2n/inventory",
    "n2n/inventory_get",
})

# JSON-RPC reserved error codes (contracts/n2n-wire-protocol.md)
ERR_NOT_ALLOWLISTED = -32001
ERR_APPROVAL_PENDING = -32002
ERR_APPROVAL_EXPIRED = -32003
ERR_BUDGET_EXHAUSTED = -32004
ERR_RATE_LIMITED = -32005
ERR_EXECUTION_TIMEOUT = -32006
ERR_SEVERED = -32007
ERR_GUARDRAIL_BLOCKED = -32008
ERR_NOT_FEDERATED = -32010
ERR_METHOD_NOT_FOUND = -32601

Handler = Callable[["FederationChannel", dict], Awaitable[Optional[dict]]]


class RpcError(Exception):
    def __init__(self, code: int, message: str, data=None):
        super().__init__(message)
        self.code = code
        self.message = message
        # JSON-RPC 2.0 `error.data` (optional). H16: -32002 carries the
        # approval_id/expires_at/request_id the caller needs to retry.
        self.data = data


def encode_frames(message: dict) -> list:
    """Encode a JSON-RPC message into one or more wire frames (chunked >64 KB)."""
    payload = json.dumps(message, separators=(",", ":")).encode("utf-8")
    frames = []
    if not payload:
        return [struct.pack("!IB", 0, 0)]
    offset = 0
    while offset < len(payload):
        chunk = payload[offset:offset + NCFED_MAX_PAYLOAD]
        offset += len(chunk)
        more = offset < len(payload)
        flags = NCFED_FLAG_CONTINUATION if more else 0
        frames.append(struct.pack("!IB", len(chunk), flags) + chunk)
    return frames


class FederationChannel:
    """One NCFED connection to one peer. Registered method handlers dispatch
    inbound requests; outbound requests await correlated responses."""

    def __init__(self, reader, writer, *, local_identity: str, peer_as: int,
                 peer_router_id: str, manager, is_initiator: bool, handlers: dict = None):
        self.heartbeat_interval, self.heartbeat_misses = heartbeat_policy(os.environ)
        self.reader = reader
        self.writer = writer
        self.local_identity = local_identity
        self.peer_as = peer_as
        self.peer_router_id = peer_router_id
        self.peer_identity = f"as{peer_as}-{peer_router_id}"
        self.manager = manager
        self.is_initiator = is_initiator
        self.logger = logging.getLogger(f"n2n.channel[{self.peer_identity}]")
        self._next_id = 0
        self._pending: dict = {}       # request_id -> Future
        self._recv_buf = b""           # reassembly across continuation frames
        self._reasm_active = False     # a fragmented message is mid-reassembly
        self._reasm_started = 0.0      # monotonic time the reassembly began
        self._closed = False
        self.last_frame_monotonic = None
        self._read_task: Optional[asyncio.Task] = None
        self._hb_task: Optional[asyncio.Task] = None
        self.display_name: Optional[str] = None
        # feature 060 (FR-024): when set by the service, the heartbeat carries this
        # claw's credential health so the peer always knows our fingerprint /
        # days-to-expiry between reconnects. None → legacy empty-frame heartbeat.
        self.cred_status: Optional[dict] = None
        # eN2N possession auth (baseline, reconciled from Josh/TunnelMind's report):
        # the acceptor issues `nonce` and refuses every method except n2n/hello
        # until the dialer's signature over it verifies. `attestation` is
        # "possession" once a cert is proven+pinned, else "self-asserted" (tier-0).
        self.nonce = b""
        self.authenticated = False
        self.attestation = "self-asserted"
        # Per-channel handler map (owned by the FederationService that created
        # this channel) — NOT class-level, so multiple services in one process
        # (e.g. tests) don't clobber each other's handlers.
        self.handlers: dict = dict(handlers or {})
        # spec 121 research.md R10: strong refs for tasks spawned by _dispatch_task,
        # so a long-running dispatch (e.g. a multi-minute n2n/tools/call) isn't
        # garbage-collected mid-flight once _read_loop moves on to the next frame.
        self._dispatch_tasks: set = set()

    def register(self, method: str, handler: Handler):
        self.handlers[method] = handler

    # ---- lifecycle ----------------------------------------------------

    async def start(self):
        self._misses = 0
        self._read_task = asyncio.create_task(self._read_loop())
        self._hb_task = asyncio.create_task(self._heartbeat_loop())

    async def close(self):
        if self._closed:
            return
        self._closed = True
        expiry = getattr(self, '_read_task_expiry', None)
        if expiry and expiry is not asyncio.current_task():
            expiry.cancel()
        for t in (self._read_task, self._hb_task):
            if t and t is not asyncio.current_task():
                t.cancel()
        for fut in tuple(self._pending.values()):
            if not fut.done():
                fut.set_exception(ConnectionError("Channel closed; operation outcome may be unknown"))
        self._pending.clear()
        try:
            self.writer.close()
        except Exception:
            pass
        # Notify the owner (service) so a dead channel is deregistered and the
        # reconnect supervisor can re-dial (US2). Never let a hook error mask close.
        cb = getattr(self, "on_close", None)
        if cb:
            try:
                cb(self)
            except Exception:
                pass

    # ---- framing I/O --------------------------------------------------

    async def _send_frames(self, message: dict):
        for frame in encode_frames(message):
            self.writer.write(frame)
        await self.writer.drain()

    async def _read_exactly(self, n: int) -> bytes:
        """Read exactly n octets. While a message is mid-reassembly, bound the
        wait by the remaining reassembly budget so a peer cannot hold a partial
        message open indefinitely by going silent or dribbling fragments -- the
        deadline is enforced independently of whether another frame arrives
        (NCFED -00 §7/§14.7). Raises asyncio.TimeoutError when the budget runs
        out; the read loop treats that as a reassembly-timeout close."""
        if not self._reasm_active:
            return await self.reader.readexactly(n)
        remaining = NCFED_REASSEMBLY_TIMEOUT - (time.monotonic() - self._reasm_started)
        if remaining <= 0:
            raise asyncio.TimeoutError
        return await asyncio.wait_for(self.reader.readexactly(n), timeout=remaining)

    def _received_empty_heartbeat(self):
        """Optional local measurement hook for a complete empty heartbeat."""

    async def _read_loop(self):
        try:
            while not self._closed:
                try:
                    header = await self._read_exactly(5)
                    self._misses = 0  # any inbound frame (incl. heartbeat) proves liveness
                    length, flags = struct.unpack("!IB", header)
                    if length > NCFED_MAX_PAYLOAD:
                        self.logger.warning("Oversized frame %d — closing", length)
                        break
                    chunk = await self._read_exactly(length) if length else b""
                    self.last_frame_monotonic = time.monotonic()
                except asyncio.TimeoutError:
                    self.logger.warning(
                        "Reassembly exceeded %.0fs budget — closing",
                        NCFED_REASSEMBLY_TIMEOUT)
                    break
                if flags & NCFED_FLAG_CONTINUATION:
                    # NCFED -00 §7/§14.7: bound both the aggregate reassembled
                    # size and how long a partial reassembly may stay open.
                    # Reassembly state is tracked by an explicit flag, NOT by
                    # buffer emptiness: a drip of legal zero-length fragments
                    # must not reset the deadline (each also resets heartbeat
                    # liveness), so the timer starts on the first fragment and
                    # runs until the message completes.
                    if not self._reasm_active:
                        self._reasm_active = True
                        self._reasm_started = time.monotonic()
                    self._recv_buf += chunk
                    if len(self._recv_buf) > NCFED_MAX_MESSAGE:
                        self.logger.warning(
                            "Reassembly exceeds %d-octet aggregate bound — closing",
                            NCFED_MAX_MESSAGE)
                        break
                    continue
                if not length and self._reasm_active:
                    # §7: a Length-0, CONTINUATION-clear frame is a heartbeat and
                    # is legal only between messages, never mid-reassembly.
                    self.logger.warning("Heartbeat inside reassembly — closing")
                    break
                full = self._recv_buf + chunk
                self._recv_buf = b""
                self._reasm_active = False
                if not full:
                    self._received_empty_heartbeat()
                    continue  # heartbeat
                if len(full) > NCFED_MAX_MESSAGE:
                    self.logger.warning(
                        "Reassembled message exceeds %d-octet bound — closing",
                        NCFED_MAX_MESSAGE)
                    break
                # spec 121 research.md R10 (heartbeat-vs-long-call finding): dispatching
                # inline (awaiting it here) blocks this SAME loop from reading the NEXT
                # frame until the current one finishes — for a long n2n/tools/call
                # (Stage B image generation genuinely runs minutes), any heartbeat frame
                # the peer sends in the meantime just sits unread in the socket buffer.
                # _misses only resets when a frame is actually READ (line ~188 above),
                # so the peer's own _heartbeat_loop (a separate task, still ticking
                # normally) sees no reset and tears the channel down as "unresponsive"
                # — even though it is correctly, busily doing exactly what was asked.
                # Live-verified: a real Stage B call died this way with "3 missed
                # heartbeats — closing" ~66s in. Running dispatch as its own task lets
                # the read loop immediately go back to consuming frames (heartbeats,
                # or another concurrent request/response) while a slow one finishes in
                # the background — the same non-blocking-dispatch pattern any protocol
                # multiplexing concurrent in-flight requests over one connection needs.
                if not self._dispatch_task(full):
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            self.logger.info("Channel closed by peer")
        except asyncio.CancelledError:
            pass
        except Exception as e:
            self.logger.error("Channel read error: %s", e)
        finally:
            await self.close()

    async def _heartbeat_loop(self):
        # Send a heartbeat each interval AND track liveness: a failed send or
        # the receive window expiring with no inbound frame closes the
        # channel (which fires on_close → deregister → reconnect). (US2, FR-006)
        try:
            while not self._closed:
                await asyncio.sleep(self.heartbeat_interval)
                self._misses += 1
                if self._misses >= self.heartbeat_misses:
                    self.logger.warning("Channel to %s: %d missed heartbeats — closing",
                                        self.peer_identity, self._misses)
                    break
                try:
                    if self.cred_status is not None:
                        # Carry credential health (FR-024). Still counts as a frame
                        # for liveness; the handler updates the peer's cred columns.
                        await self._send_frames({"jsonrpc": "2.0", "method": "n2n/heartbeat",
                                                 "params": {"cred": self.cred_status}})
                    else:
                        self.writer.write(struct.pack("!IB", 0, 0))
                        await self.writer.drain()
                except (ConnectionError, OSError) as e:
                    self.logger.warning("Channel to %s: heartbeat send failed (%s) — closing",
                                        self.peer_identity, e)
                    break
        except asyncio.CancelledError:
            return
        except Exception:
            pass
        await self.close()

    # ---- dispatch -----------------------------------------------------

    def _dispatch_task(self, raw: bytes) -> bool:
        """Fire-and-track: runs _dispatch as its own task instead of blocking the read
        loop on it (see the call site's comment — spec 121 research.md R10). Keeps a
        strong reference in self._dispatch_tasks so the task isn't garbage-collected
        mid-flight, and logs (rather than silently drops) an exception that escapes
        _dispatch's own internal handling."""
        if self._closed:
            return False
        if (len(_DISPATCH_RESERVATIONS) >= _MAX_DISPATCH_TASKS or
                sum(_DISPATCH_RESERVATIONS.values()) + len(raw) > _MAX_DISPATCH_BYTES):
            self.logger.warning("Federation dispatch capacity exceeded; closing overloaded transport")
            return False
        task = asyncio.create_task(self._dispatch(raw))
        _DISPATCH_RESERVATIONS[task] = len(raw)
        self._dispatch_tasks.add(task)

        def _done(t: asyncio.Task) -> None:
            self._dispatch_tasks.discard(t)
            _DISPATCH_RESERVATIONS.pop(t, None)
            if not t.cancelled() and t.exception() is not None:
                self.logger.error("Unhandled exception in dispatched task: %s", t.exception())

        task.add_done_callback(_done)
        return True

    async def _dispatch(self, raw: bytes):
        try:
            msg = json.loads(raw.decode("utf-8"))
        except Exception as e:
            self.logger.warning("Bad JSON on channel: %s", e)
            return

        if "method" in msg:                      # request or notification
            await self._handle_request(msg)
        elif "id" in msg:                        # response to our request
            fut = self._pending.pop(msg["id"], None)
            if fut and not fut.done():
                fut.set_result(msg)

    async def _handle_request(self, msg: dict):
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        # eN2N possession gate (mirrors iN2N pre-trust): the acceptor challenged
        # the dialer with a nonce; only n2n/hello (which carries the proof) is
        # dispatched until possession verifies. Initiator side is not challenged.
        if not self.is_initiator and not self.authenticated and method != "n2n/hello":
            if req_id is not None:
                await self._send_frames(self._err(req_id, ERR_NOT_FEDERATED, "peer not authenticated"))
            return

        # Only n2n/hello is allowed before federation is established.
        if method != "n2n/hello" and not self.manager.is_federated(self.peer_identity):
            if req_id is not None:
                await self._send_frames(self._err(req_id, ERR_NOT_FEDERATED, "peer not federated"))
            return

        handler = self.handlers.get(method)
        if not handler:
            if req_id is not None:
                await self._send_frames(self._err(req_id, ERR_METHOD_NOT_FOUND, f"unknown method {method}"))
            return

        # FR-033: record arrival BEFORE dispatch, so a call that hangs or is abandoned
        # inside the handler is still visible. The audit line is written at decision
        # time, so without this a never-decided call leaves no trace at all — which is
        # the gap that made an inbound call undetectable from the log on 2026-08-06.
        if method not in _ARRIVAL_QUIET_METHODS:
            # Prefer the application-level request_id (what the audit row is keyed by,
            # so the two lines join) and fall back to the JSON-RPC id.
            corr = params.get("request_id") or req_id
            arrival_logger.info("inbound %s from %s%s", method, self.peer_identity,
                                f" req={str(corr)[:10]}" if corr else "")
        try:
            result = await handler(self, params)
            if req_id is not None:
                await self._send_frames({"jsonrpc": "2.0", "id": req_id, "result": result or {}})
        except RpcError as e:
            if req_id is not None:
                await self._send_frames(self._err(req_id, e.code, e.message, e.data))
            # A failed possession proof closes the channel after the reply so the
            # forger cannot retry methods on the same unauthenticated channel.
            if getattr(self, "_auth_failed", False):
                await self.close()
        except Exception as e:
            self.logger.error("Handler %s failed: %s", method, e)
            if req_id is not None:
                await self._send_frames(self._err(req_id, -32000, str(e)))

    def _err(self, req_id, code, message, data=None):
        error = {"code": code, "message": message}
        if data is not None:
            error["data"] = data
        return {"jsonrpc": "2.0", "id": req_id, "error": error}

    # ---- outbound requests --------------------------------------------

    async def call(self, method: str, params: dict, timeout: float = 30.0) -> dict:
        if self._closed:
            raise ConnectionError("Channel is closed")
        self._next_id += 1
        req_id = f"{self.local_identity}:{self._next_id}"
        fut = asyncio.get_running_loop().create_future()
        self._pending[req_id] = fut

        async def exchange():
            await self._send_frames({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
            return await fut

        try:
            resp = await asyncio.wait_for(exchange(), timeout=timeout)
            if "error" in resp:
                raise RpcError(resp["error"]["code"], resp["error"]["message"],
                               resp["error"].get("data"))
            return resp.get("result", {})
        except asyncio.TimeoutError:
            raise RpcError(ERR_EXECUTION_TIMEOUT, f"{method} timed out; operation outcome may be unknown")
        finally:
            self._pending.pop(req_id, None)
            if not fut.done():
                fut.cancel()
            elif not fut.cancelled():
                fut.exception()  # consume a close error if send failed concurrently

    async def notify(self, method: str, params: dict):
        await self._send_frames({"jsonrpc": "2.0", "method": method, "params": params})


async def read_handshake(reader) -> Optional[tuple]:
    """Read the 8 bytes following the already-consumed 'NCFED' magic:
    4-byte AS + 4-byte IPv4-encoded router-id. Returns (peer_as, router_id)."""
    import ipaddress
    try:
        rest = await asyncio.wait_for(reader.readexactly(8), timeout=10.0)
    except Exception:
        return None
    peer_as = struct.unpack("!I", rest[:4])[0]
    router_id = str(ipaddress.IPv4Address(rest[4:8]))
    return peer_as, router_id


def build_handshake(local_as: int, router_id: str) -> bytes:
    """NCFED magic + AS + router-id, mirroring the NCTUN handshake."""
    import ipaddress
    return NCFED_MAGIC + struct.pack("!I", local_as) + ipaddress.IPv4Address(router_id).packed
