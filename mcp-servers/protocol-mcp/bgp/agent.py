"""
BGP Agent - Main Orchestrator

The BGPAgent is the top-level orchestrator that manages:
- Multiple BGP sessions (peers)
- Shared Loc-RIB (routing table)
- Best path selection across all peers
- Route advertisement to peers
- Policy engine integration
- Route reflection (if configured)

The agent runs the BGP decision process and coordinates route exchange
between all peers.
"""

import asyncio
import logging
import struct
from typing import Dict, List, Optional, Set, Tuple
from ipaddress import ip_address

from .constants import *
from .session import BGPSession, BGPSessionConfig
from .rib import LocRIB, BGPRoute
from .path_selection import BestPathSelector
from .policy import PolicyEngine, Policy
from .route_reflection import RouteReflector
from .graceful_restart import GracefulRestartManager
from .rpki import RPKIValidator
from .flowspec import FlowspecManager
from .messages import BGPUpdate, BGPNotification, BGPMessage, BGPOpen
from .attributes import *
from .tunnel import (TunnelManager, TUNNEL_ACK, TUNNEL_NACK, TUNNEL_CHALLENGE,
                     new_tunnel_nonce, tunnel_auth_key, tunnel_auth_proof)
import hmac


def _is_loopback(address: str) -> bool:
    try:
        return ip_address(address).is_loopback
    except ValueError:
        return False


# Feature 100 (US3/FR-017): failures of the pre-handshake preamble read that are
# NEVER operator-actionable — a connect-and-close, a truncated preamble, a probe, or
# an aborted dial. Kept as a module constant so the narrowness of the catch is
# reviewable in one place rather than duplicated at each read site.
#
# Deliberately does NOT include Exception. An unexpected internal fault must keep
# reaching the catch-all in _handle_incoming_connection with exc_info=True (FR-019);
# widening this tuple is precisely the regression FR-019 exists to prevent.
#
# asyncio.TimeoutError is an alias of the builtin TimeoutError on 3.11+; both are
# listed so the intent survives a future de-aliasing.
_BENIGN_PREAMBLE_ERRORS = (
    asyncio.IncompleteReadError,
    ConnectionResetError,
    BrokenPipeError,
    asyncio.TimeoutError,
    TimeoutError,
)

# FR-038: the edge listener is internet-reachable, so probe volume is unbounded and
# continuous. Cap the per-source tracking dict so a log-noise fix cannot become a
# memory leak when a scanner rotates source addresses (data-model.md §5).
_PROBE_TRACK_MAX = 512


class BGPAgent:
    """
    BGP Agent - Main orchestrator for BGP speaker

    Manages multiple BGP sessions, maintains Loc-RIB,
    runs decision process, and coordinates route advertisement.
    """

    def __init__(self, local_as: int, router_id: str, listen_ip: str = "0.0.0.0",
                 listen_port: int = BGP_PORT, kernel_route_manager=None,
                 mesh_open: bool = False, mesh_endpoint: str = "",
                 local_ipv6: Optional[str] = None):
        """
        Initialize BGP agent

        Args:
            local_as: Local AS number
            router_id: Local router ID (IPv4 address format)
            listen_ip: IP address to listen on for passive connections
            listen_port: TCP port to listen on
            kernel_route_manager: Optional kernel route manager for installing routes
            mesh_open: Auto-accept unknown mesh peers (default: False)
            mesh_endpoint: This node's reachable endpoint for mesh discovery
            local_ipv6: Local IPv6 address for MP_REACH_NLRI next hop
        """
        self.local_as = local_as
        self.router_id = router_id
        self.listen_ip = listen_ip
        self.listen_port = listen_port
        self.kernel_route_manager = kernel_route_manager
        self.mesh_open = mesh_open
        self.mesh_endpoint = mesh_endpoint
        self.local_ipv6 = local_ipv6

        self.logger = logging.getLogger(f"BGPAgent[AS{local_as}]")

        # Sessions
        self.sessions: Dict[str, BGPSession] = {}  # Key: peer_ip (or synthetic "mesh-as{N}" for mesh peers)
        self.mesh_sessions: Dict[int, BGPSession] = {}  # Key: peer_as (for accept_any_source peers)

        # Feature 100 (FR-038): per-source-IP benign-probe collapsing, so unbounded
        # internet background scanning against the public listener stays bounded in the
        # log. Key: source IP -> {count, summary_at, reason_sig}. See data-model.md §5.
        self._probe_health: Dict[str, dict] = {}
        self._probe_summary_interval = 300
        self._probe_dampen = True

        # Mesh directory: AS -> {"endpoint": "host:port", "source": "config|direct|exchange"}
        self.mesh_directory: Dict[int, Dict[str, str]] = {}

        # Shared Loc-RIB (best routes)
        self.loc_rib = LocRIB()

        # Best path selector
        self.best_path_selector = BestPathSelector(local_as, router_id)

        # Policy engine
        self.policy_engine = PolicyEngine()

        # Route reflector (optional)
        self.route_reflector: Optional[RouteReflector] = None

        # Graceful restart manager
        self.graceful_restart = GracefulRestartManager(router_id)

        # RPKI validator
        self.rpki_validator = RPKIValidator()

        # FlowSpec manager
        self.flowspec_manager = FlowspecManager()

        # Data-plane tunnel manager
        self.tunnel_manager = TunnelManager(local_as, kernel_route_manager)
        # Spec 211 (F-006): relay opt-in for LEGACY peers only (no tunnel-auth
        # capability): admit an unauthenticated claim whose source is loopback or
        # differs from the session's. Off by default; the daemon sets it from
        # NETCLAW_TUNNEL_ANY_SOURCE. Authenticated (both-sides-upgraded) claims
        # never need it.
        self.tunnel_any_source = False
        self.tunnel_manager.auth_provider = self._tunnel_auth_material
        # Spec 211: max-prefix applied to open-mesh (auto-accepted) sessions, which
        # have no per-peer config. 0 = unlimited (unchanged). Set by the daemon from
        # NETCLAW_BGP_MAX_PREFIX_DEFAULT / NETCLAW_BGP_MAX_PREFIX_RESTART.
        self.default_max_prefix = 0
        self.default_max_prefix_restart = 0

        # N2N federation service (feature 052) — attached by the daemon when
        # N2N_ENABLED; None means federation is off and NCFED channels are refused.
        self.federation_service = None

        # TCP listener
        self.server: Optional[asyncio.Server] = None
        # Spec 291: when set (N2N_MESH_ZITI_SERVICE), the agent also accepts on this OpenZiti service. An accepted
        # connection's peer is 'ziti-identity:<caller identity name>'. The TCP listener opens only when listen_ip is set.
        self.ziti_service: Optional[str] = None
        self.ziti_server: Optional[asyncio.Server] = None

        # Decision process task
        self.decision_process_task: Optional[asyncio.Task] = None
        self.decision_process_interval: float = 5.0  # Run every 5 seconds

        # Running state
        self.running = False

    async def start(self) -> None:
        """Start BGP agent"""
        self.logger.info(f"Starting BGP agent AS{self.local_as} Router-ID {self.router_id}")
        self.running = True

        # Start TCP listener for passive connections
        await self._start_listener()

        # Start decision process
        self.decision_process_task = asyncio.create_task(self._decision_process_loop())

        self.logger.info("BGP agent started")

    async def stop(self) -> None:
        """Stop BGP agent"""
        self.logger.info("Stopping BGP agent")
        self.running = False

        # Tear down all data-plane tunnels
        await self.tunnel_manager.teardown_all()

        # Stop all sessions
        for session in self.sessions.values():
            await session.stop()

        # Stop listener
        for server in (self.server, self.ziti_server):
            if server:
                server.close()
                await server.wait_closed()

        # Stop decision process
        if self.decision_process_task and not self.decision_process_task.done():
            self.decision_process_task.cancel()

        # Flush BGP routes from kernel FIB
        if self.kernel_route_manager:
            self.kernel_route_manager.flush_bgp_routes()

        self.logger.info("BGP agent stopped")

    async def _start_listener(self) -> None:
        """Start TCP listener for incoming BGP connections"""
        if self.ziti_service:
            # Spec 291: no silent active-only fallback: a Border that asked for OpenZiti and cannot bind it refuses
            # to start.
            from .federation import ziti_transport
            self.ziti_server = await ziti_transport.start_server(self._handle_incoming_connection, self.ziti_service)
            self.logger.info(f"Listening for BGP, NCFED and NCTUN on OpenZiti service {self.ziti_service}")
        if self.listen_ip is None:
            if not self.ziti_service:
                # Spec 291: an OpenZiti claw without a mesh service opens no TCP port and only dials out.
                self.logger.info("No TCP listener for BGP, NCFED and NCTUN: this claw only dials out")
            return
        try:
            self.server = await asyncio.start_server(
                self._handle_incoming_connection,
                self.listen_ip,
                self.listen_port
            )

            addr = self.server.sockets[0].getsockname()
            self.logger.info(f"Listening for BGP connections on {addr[0]}:{addr[1]}")

        except Exception as e:
            self.logger.warning(f"Failed to start TCP listener on port {self.listen_port}: {e}")
            self.logger.warning("Continuing in active-only mode (will initiate connections to peers)")
            # Don't raise — allow the speaker to run in active-only mode
            return

        # Spec 211: install TCP-MD5 keys for every MD5 peer already configured.
        # Outside the try above on purpose: a key that cannot be installed is a
        # refusal (TransportConfigError propagates), not "active-only mode".
        try:
            for session in list(self.sessions.values()):
                self._apply_listener_md5(session)
        except Exception:
            self.server.close()
            self.server = None
            raise

    async def _splice_readers(self, source: asyncio.StreamReader,
                              dest: asyncio.StreamReader) -> None:
        """
        Forward all data from source StreamReader into dest StreamReader.

        Used to replay peeked bytes: we feed the first byte into dest,
        then continuously read from source and feed into dest.

        Args:
            source: Original TCP stream reader
            dest: Replay stream reader that already has the peeked byte
        """
        try:
            while True:
                chunk = await source.read(65536)
                if not chunk:
                    dest.feed_eof()
                    break
                dest.feed_data(chunk)
        except (ConnectionError, asyncio.CancelledError):
            dest.feed_eof()
        except Exception:
            dest.feed_eof()

    async def _read_open_message(self, reader: asyncio.StreamReader,
                                timeout: float = 30.0) -> Optional[BGPOpen]:
        """
        Read and parse a BGP OPEN message from a raw TCP stream.

        Used for mesh peer identification: when an inbound connection doesn't
        match any configured peer IP, we read the OPEN to extract the AS number
        and router-ID, then match against mesh_sessions.

        Args:
            reader: Stream reader
            timeout: Read timeout in seconds

        Returns:
            BGPOpen message or None if invalid/timeout
        """
        try:
            # Read 19-byte BGP header
            header = await asyncio.wait_for(reader.readexactly(BGP_HEADER_SIZE), timeout=timeout)
            marker = header[0:16]
            length = struct.unpack('!H', header[16:18])[0]
            msg_type = header[18]

            # Validate: must be OPEN (type 1) with valid marker
            if marker != b'\xff' * 16:
                self.logger.warning("Mesh OPEN read: invalid marker")
                return None
            if msg_type != MSG_OPEN:
                self.logger.warning(f"Mesh OPEN read: expected OPEN (1), got type {msg_type}")
                return None

            # Read body
            body_length = length - BGP_HEADER_SIZE
            if body_length > 0:
                body = await asyncio.wait_for(reader.readexactly(body_length), timeout=timeout)
            else:
                body = b''

            # Decode full message
            full_message = header + body
            open_msg = BGPOpen.decode(full_message)
            if open_msg:
                self.logger.info(f"Mesh OPEN read: AS={open_msg.my_as}, ID={open_msg.bgp_identifier}")
            return open_msg

        except asyncio.TimeoutError:
            self.logger.warning("Mesh OPEN read: timeout waiting for OPEN message")
            return None
        except asyncio.IncompleteReadError:
            self.logger.warning("Mesh OPEN read: connection closed before OPEN received")
            return None
        except Exception as e:
            self.logger.error(f"Mesh OPEN read error: {type(e).__name__}: {e}")
            return None

    async def _note_benign_disconnect(self, peer_ip: str, exc: BaseException,
                                      writer: asyncio.StreamWriter,
                                      consumed: int = 0) -> None:
        """Record a non-actionable pre-handshake disconnect (feature 100, FR-017/038).

        Replaces the ~10-line ERROR traceback the catch-all used to emit for a
        zero-byte connect. Severity follows operator relevance (FR-020): a probe,
        scan, or aborted dial is never actionable, so it is DEBUG.

        The `Invalid N-magic` WARNING elsewhere in this method is deliberately NOT
        routed through here — a complete-but-invalid preamble means something spoke
        far enough to be wrong, which an operator may want to see (FR-018).

        Also collapses repeat probes per source IP (FR-038), because the listener is
        internet-reachable and the volume is otherwise unbounded.
        """
        import time

        reason = type(exc).__name__
        # IncompleteReadError knows how much actually arrived; surface it, since
        # "0 bytes" vs "3 of 4 bytes" is the difference between a port scan and a
        # peer that died mid-handshake.
        partial = getattr(exc, "partial", None)
        got = len(partial) if partial is not None else 0
        detail = f"{reason} ({consumed + got} bytes)"

        if not self._probe_dampen:
            self.logger.debug(f"pre-handshake disconnect from {peer_ip}: {detail}")
        else:
            now = time.time()
            h = self._probe_health.get(peer_ip)
            if h is None:
                # Bound the dict before inserting, evicting the least recently
                # summarized source. A scan is summarized either way; the cap keeps
                # this fix from leaking memory under source-address rotation.
                if len(self._probe_health) >= _PROBE_TRACK_MAX:
                    oldest = min(self._probe_health,
                                 key=lambda k: self._probe_health[k]["summary_at"])
                    del self._probe_health[oldest]
                h = {"count": 0, "summary_at": now, "reason_sig": reason}
                self._probe_health[peer_ip] = h
                # First sighting from this source is always logged, so a single
                # genuine aborted dial is never silently swallowed.
                self.logger.debug(f"pre-handshake disconnect from {peer_ip}: {detail}")
            else:
                h["count"] += 1
                changed = h["reason_sig"] != reason
                h["reason_sig"] = reason
                elapsed = now - h["summary_at"]
                if changed or elapsed >= self._probe_summary_interval:
                    span = int(elapsed)
                    self.logger.info(
                        f"probe traffic: {h['count']} non-protocol connections "
                        f"in {span // 60}m{span % 60}s from {peer_ip} ({reason})")
                    h["count"] = 0
                    h["summary_at"] = now

        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            # The peer is already gone by definition; a failure to close politely is
            # not worth a line of its own.
            pass

    async def _handle_incoming_connection(self, reader: asyncio.StreamReader,
                                         writer: asyncio.StreamWriter) -> None:
        """
        Handle incoming TCP connection

        Per RFC 4271 Section 6.8, when a BGP speaker receives an incoming connection
        for a peer it's actively connecting to, it should handle the collision.
        The connection with the higher BGP Identifier (router ID) wins.

        Args:
            reader: Stream reader
            writer: Stream writer
        """
        try:
            self.logger.debug("_handle_incoming_connection called")

            peer_addr = writer.get_extra_info('peername')
            self.logger.debug(f"Peer address: {peer_addr}")

            peer_ip = peer_addr[0]
            self.logger.info(f"Incoming connection from {peer_ip}")

            # --- Protocol discrimination ---
            # Peek first byte: 0xFF = BGP marker, 'N' (0x4E) = NCTUN tunnel or
            # NCFED federation channel (disambiguated by the next 4 magic bytes).
            #
            # Feature 100 (US3/FR-017): these two reads are the pre-handshake preamble.
            # A peer that connects and sends nothing, or dies mid-preamble, used to fall
            # through to the catch-all at the bottom of this method and emit a ~10-line
            # ERROR traceback for what is only ever a probe, scan, or aborted dial.
            # The catches below are narrow and sit BEFORE that catch-all — see
            # _BENIGN_PREAMBLE_ERRORS on why widening them would break FR-019.
            try:
                first_byte = await asyncio.wait_for(reader.readexactly(1), timeout=30.0)
            except _BENIGN_PREAMBLE_ERRORS as e:
                await self._note_benign_disconnect(peer_ip, e, writer, consumed=0)
                return

            if first_byte == b'N':
                # Read remaining 4 bytes of magic: "CTUN" (tunnel) or "CFED" (federation)
                try:
                    rest_magic = await asyncio.wait_for(reader.readexactly(4), timeout=10.0)
                except _BENIGN_PREAMBLE_ERRORS as e:
                    await self._note_benign_disconnect(peer_ip, e, writer, consumed=1)
                    return
                magic = first_byte + rest_magic

                if magic == NCFED_MAGIC:
                    # N2N federation channel (feature 052). Handshake: 4-byte AS
                    # + 4-byte router-id. Handed to the federation service if one
                    # is attached; otherwise the peer is pre-federation-aware and
                    # we simply close (BGP paths unaffected — FR-027).
                    if self.federation_service is None:
                        self.logger.debug(f"NCFED from {peer_ip} but federation disabled — closing")
                        writer.close()
                        await writer.wait_closed()
                        return
                    from .federation.channel import read_handshake
                    hs = await read_handshake(reader)
                    if not hs:
                        writer.close()
                        await writer.wait_closed()
                        return
                    fed_as, fed_rid = hs
                    self.logger.info(f"NCFED handshake from AS{fed_as} ({fed_rid}) at {peer_ip}")
                    await self.federation_service.accept_channel(fed_as, fed_rid, reader, writer)
                    return  # Federation channels don't continue as BGP

                if magic != NCTUN_MAGIC:
                    self.logger.warning(f"Invalid N-magic from {peer_ip}: {magic!r}")
                    writer.close()
                    await writer.wait_closed()
                    return
                # Read 4-byte AS number
                as_bytes = await asyncio.wait_for(reader.readexactly(4), timeout=10.0)
                tunnel_peer_as = struct.unpack("!I", as_bytes)[0]
                self.logger.info(f"Tunnel handshake from AS{tunnel_peer_as} at {peer_ip}")
                # Spec 211 (F-006/F-030): see _authorize_tunnel_claim. Anything
                # refused there never allocates a TUN or touches a live tunnel.
                claim = await self._authorize_tunnel_claim(tunnel_peer_as, peer_ip, reader, writer)
                if claim is None:
                    writer.close()
                    await writer.wait_closed()
                    return
                claim_session, authenticated, may_replace = claim
                ok = await self.tunnel_manager.accept_tunnel(
                    tunnel_peer_as, reader, writer,
                    session_epoch=claim_session.stats.get('established_time'),
                    may_replace=may_replace, ack=TUNNEL_ACK if authenticated else b"")
                if ok:
                    self.logger.info(f"Tunnel from AS{tunnel_peer_as} accepted")
                else:
                    self.logger.warning(f"Tunnel from AS{tunnel_peer_as} failed")
                    if authenticated:
                        writer.write(TUNNEL_NACK)
                    writer.close()
                    await writer.wait_closed()
                return  # Done — tunnel connections don't continue as BGP

            # BGP connection: put the peeked byte back
            if first_byte != b'\xff':
                self.logger.warning(f"Unknown protocol byte from {peer_ip}: {first_byte!r}")
                writer.close()
                await writer.wait_closed()
                return

            # Find session for this peer — first try exact IP match (local FRR peers)
            self.logger.debug(f"Looking for session for {peer_ip} in {list(self.sessions.keys())}")
            session = self.sessions.get(peer_ip)

            if session:
                # Known peer by IP — but we consumed 1 byte. Replay it for the session.
                replay_reader = asyncio.StreamReader()
                replay_reader.feed_data(first_byte)
                asyncio.ensure_future(self._splice_readers(reader, replay_reader))
                reader = replay_reader

            mesh_identified = False

            if not session and (self.mesh_sessions or self.mesh_open):
                # No IP match — try OPEN-based identification for mesh peers
                # We already consumed the first 0xFF byte; prepend it before reading the OPEN
                self.logger.info(f"No IP match for {peer_ip}, attempting mesh OPEN-based identification "
                                f"({len(self.mesh_sessions)} mesh peer(s) configured, mesh_open={self.mesh_open})")

                # Build a replay reader with the peeked byte + rest of stream for OPEN parsing
                open_reader = asyncio.StreamReader()
                open_reader.feed_data(first_byte)
                # Read the rest of the OPEN from the original reader and feed it
                try:
                    # OPEN header is 19 bytes, we have 1, need 18 more + body
                    remaining_header = await asyncio.wait_for(reader.readexactly(18), timeout=30.0)
                    open_reader.feed_data(remaining_header)
                    # Parse length from header to get body size
                    length = struct.unpack('!H', (first_byte + remaining_header)[16:18])[0]
                    body_length = length - 19  # BGP_HEADER_SIZE = 19
                    if body_length > 0:
                        body = await asyncio.wait_for(reader.readexactly(body_length), timeout=30.0)
                        open_reader.feed_data(body)
                    open_reader.feed_eof()
                except Exception as e:
                    self.logger.warning(f"Failed to read OPEN for mesh ID from {peer_ip}: {e}")
                    writer.close()
                    await writer.wait_closed()
                    return

                open_msg = await self._read_open_message(open_reader)

                if not open_msg:
                    self.logger.warning(f"Failed to read OPEN from {peer_ip} for mesh identification, rejecting")
                    writer.close()
                    await writer.wait_closed()
                    return

                # Match by AS number against mesh_sessions
                peer_as = open_msg.my_as
                session = self.mesh_sessions.get(peer_as)

                if not session:
                    if self.mesh_open and peer_as != self.local_as:
                        # Auto-create mesh session for unknown AS
                        self.logger.info(f"MESH OPEN: Auto-accepting AS{peer_as} from {peer_ip}")
                        session = self._auto_create_mesh_session(peer_as, peer_ip, open_msg)
                    else:
                        self.logger.warning(f"No mesh peer configured for AS{peer_as} from {peer_ip}, rejecting")
                        writer.close()
                        await writer.wait_closed()
                        return
                else:
                    # Store the pre-read OPEN so the session can process it after accept
                    session._pending_open = open_msg

                self.logger.info(f"Mesh peer matched: AS{peer_as} router-id {open_msg.bgp_identifier} from {peer_ip}")
                mesh_identified = True

            if not session:
                self.logger.warning(f"No configured session for {peer_ip}, rejecting")
                writer.close()
                await writer.wait_closed()
                return

            # RFC 4271 Section 6.8: Connection Collision Detection
            # If we're in passive mode (or mesh-identified), always accept
            # If we're in active mode BUT:
            #   - Session is in Idle/Connect/Active state: Accept (we haven't established yet)
            #   - Session is in OpenSent/OpenConfirm: Handle collision based on router ID
            #   - Session is Established: Reject (we already have a working connection)
            self.logger.debug(f"Session passive mode: {session.config.passive}, FSM state: {session.fsm.get_state_name()}")

            if not session.config.passive and not mesh_identified:
                # Active mode - check current state for collision handling
                current_state = session.fsm.state

                if current_state == STATE_ESTABLISHED:
                    # Already established, reject new connection
                    self.logger.warning(f"Session {peer_ip} already established, rejecting new connection")
                    writer.close()
                    await writer.wait_closed()
                    return

                elif current_state in (STATE_OPENSENT, STATE_OPENCONFIRM):
                    # Connection collision - per RFC 4271, compare BGP identifiers (router IDs)
                    # The connection initiated by the higher router ID is kept
                    import socket
                    our_id = struct.unpack("!I", socket.inet_aton(self.router_id))[0]
                    peer_id = struct.unpack("!I", socket.inet_aton(session.config.peer_router_id or peer_ip))[0]

                    if our_id > peer_id:
                        # We have higher ID - keep our outgoing connection, reject incoming
                        self.logger.info(f"Connection collision with {peer_ip}: our ID higher, rejecting incoming")
                        writer.close()
                        await writer.wait_closed()
                        return
                    else:
                        # Peer has higher ID - accept incoming, close our outgoing attempt
                        self.logger.info(f"Connection collision with {peer_ip}: peer ID higher, accepting incoming, dropping outgoing")
                        # CRITICAL: Cancel message reader task FIRST to prevent race condition
                        if session.message_reader_task and not session.message_reader_task.done():
                            self.logger.debug("Canceling existing message reader task before collision resolution")
                            session.message_reader_task.cancel()
                            try:
                                await session.message_reader_task
                            except asyncio.CancelledError:
                                pass
                        # Close existing connection attempt
                        if session.writer:
                            try:
                                session.writer.close()
                                await session.writer.wait_closed()
                            except (ConnectionError, OSError, asyncio.CancelledError) as e:
                                self.logger.debug(f"Error closing writer during collision: {e}")
                        session.reader = None
                        session.writer = None

                else:
                    # In Idle/Connect/Active state - accept the incoming connection
                    # This handles the case where both sides are trying to connect
                    self.logger.info(f"Accepting incoming connection from {peer_ip} (collision resolution)")
            elif mesh_identified:
                # Mesh peer: check if already established with a live connection
                if session.fsm.state == STATE_ESTABLISHED:
                    # Check if old connection is actually alive
                    old_writer = getattr(session, 'writer', None)
                    old_alive = old_writer and not old_writer.is_closing() if old_writer else False
                    if old_alive:
                        self.logger.warning(f"Mesh session AS{session.config.peer_as} already established with live connection, rejecting")
                        session._pending_open = None
                        writer.close()
                        await writer.wait_closed()
                        return
                    else:
                        self.logger.info(f"Mesh session AS{session.config.peer_as} stale (connection dead), replacing")
                        # Tear down old tunnel and remove stale session
                        await self.tunnel_manager.teardown_tunnel(session.config.peer_as)
                        session_key = None
                        for k, v in self.sessions.items():
                            if v is session:
                                session_key = k
                                break
                        if session_key:
                            del self.sessions[session_key]
                        # Re-create session (spec 211: keeping the configured
                        # import filter / max-prefix / hold-down of the old one)
                        session = self._auto_create_mesh_session(
                            open_msg.my_as, peer_ip, open_msg, template=session.config
                        )

            # Spec 211: a peer torn down for exceeding max_prefix is refused until
            # its hold-down (max_prefix_restart) expires.
            if session.in_max_prefix_holddown():
                self.logger.warning(f"Refusing AS{session.config.peer_as} from {peer_ip}: "
                                    f"max-prefix hold-down active")
                session._pending_open = None
                writer.close()
                await writer.wait_closed()
                return

            # Accept connection - pass is_collision=True if we're not in passive mode
            # and this is not a mesh-identified connection
            is_collision = not session.config.passive and not mesh_identified
            self.logger.debug(f"Calling session.accept_connection for {peer_ip} (collision={is_collision}, mesh={mesh_identified})")
            await session.accept_connection(reader, writer, is_collision=is_collision)
            self.logger.debug(f"session.accept_connection completed for {peer_ip}")

        except Exception as e:
            self.logger.error(f"Error in _handle_incoming_connection: {type(e).__name__}: {e}", exc_info=True)
            try:
                writer.close()
                await writer.wait_closed()
            except (ConnectionError, OSError, asyncio.CancelledError) as close_err:
                self.logger.debug(f"Error closing writer after connection error: {close_err}")

    def _apply_listener_md5(self, session: 'BGPSession') -> None:
        """Spec 211: TCP-MD5 for this peer's address on the shared listening socket.

        The key binds the whole shared port for that source address: the peer's
        BGP, NCTUN and NCFED connections to this port must all be signed. Raises
        TransportConfigError (never silently skips) when the key cannot be set."""
        key = session.config.md5_password
        if not key:
            return
        from .transport_security import (apply_listener_md5, register_md5_peer,
                                          require_md5_support, TransportConfigError)
        require_md5_support(f"AS{session.config.peer_as} {session.config.peer_ip}")
        register_md5_peer(session.config.peer_ip, session.config.peer_port, key)
        if not self.server:
            return  # listener not started yet (or active-only); _start_listener applies it
        try:
            count = apply_listener_md5(self.server.sockets, session.config.peer_ip, key)
        except OSError as error:
            raise TransportConfigError(
                f"AS{session.config.peer_as} {session.config.peer_ip}: TCP_MD5SIG on the listener "
                f"failed: {error}") from None
        if not count:
            raise TransportConfigError(
                f"AS{session.config.peer_as} {session.config.peer_ip}: no listening socket of a "
                f"compatible address family for the MD5 key")
        self.logger.info(f"TCP-MD5 enabled for {session.config.peer_ip} on {count} listening socket(s)")

    def add_peer(self, config: BGPSessionConfig) -> BGPSession:
        """
        Add BGP peer

        Args:
            config: Session configuration

        Returns:
            BGPSession object
        """
        peer_ip = config.peer_ip

        if peer_ip in self.sessions:
            self.logger.warning(f"Peer {peer_ip} already exists")
            return self.sessions[peer_ip]

        if config.md5_password:
            # Spec 211: refuse (raise) rather than run an MD5-configured peer unsigned.
            from .transport_security import require_md5_support, literal_ip, TransportConfigError
            if peer_ip.startswith(('ziti://', 'ziti-identity:')):
                raise TransportConfigError(f"AS{config.peer_as} {peer_ip}: TCP-MD5 cannot be used on an OpenZiti "
                                           "peer; OpenZiti Dial policies decide who can reach it")
            require_md5_support(f"AS{config.peer_as} {peer_ip}")
            if config.accept_any_source or config.hostname or literal_ip(peer_ip) is None:
                raise TransportConfigError(
                    f"AS{config.peer_as} {peer_ip}: TCP-MD5 needs a literal peer IP address; it cannot "
                    "be used with accept_any_source or hostname (relay) peers")

        # Create session
        session = BGPSession(config)
        session.loc_rib = self.loc_rib  # Share Loc-RIB
        session.graceful_restart_manager = self.graceful_restart  # Share graceful restart manager
        session.rpki_validator = self.rpki_validator  # Share RPKI validator
        session.flowspec_manager = self.flowspec_manager  # Share FlowSpec manager

        # Mesh peers (accept_any_source): index by AS number for OPEN-based matching
        if config.accept_any_source:
            self.mesh_sessions[config.peer_as] = session
            self.logger.info(f"Added mesh peer AS{config.peer_as} (accept_any_source, passive)")

        self.sessions[peer_ip] = session
        if config.md5_password:
            try:
                self._apply_listener_md5(session)
            except Exception:
                del self.sessions[peer_ip]
                raise

        # Register callback for when session becomes established
        session.on_established = lambda: asyncio.create_task(self._on_session_established(peer_ip))

        # Register callback for when session goes down (tunnel teardown)
        peer_as = config.peer_as
        session.on_session_down = lambda: asyncio.create_task(self.tunnel_manager.teardown_tunnel(peer_as))

        # Register mesh directory callback
        session._on_mesh_directory_received = lambda peers: asyncio.create_task(
            self._process_mesh_directory(peer_ip, peers)
        )

        # Configure route reflection if enabled
        if self.route_reflector and config.route_reflector_client:
            self.route_reflector.add_client(peer_ip)
            self.logger.info(f"Added {peer_ip} as route reflector client")

        self.logger.info(f"Added peer {peer_ip} (AS{config.peer_as})")

        return session

    def remove_peer(self, peer_ip: str) -> None:
        """
        Remove BGP peer

        Args:
            peer_ip: Peer IP address (or synthetic key like "mesh-as65002")
        """
        if peer_ip not in self.sessions:
            self.logger.warning(f"Peer {peer_ip} not found")
            return

        session = self.sessions[peer_ip]

        # Stop session (if event loop is running)
        try:
            asyncio.create_task(session.stop())
        except RuntimeError:
            # No event loop running (e.g., in unit tests)
            pass

        # Remove from route reflector
        if self.route_reflector:
            self.route_reflector.remove_peer(peer_ip)

        # Remove from mesh_sessions if present
        for as_num, mesh_session in list(self.mesh_sessions.items()):
            if mesh_session is session:
                del self.mesh_sessions[as_num]
                self.logger.debug(f"Removed mesh session for AS{as_num}")

        # Remove from sessions
        del self.sessions[peer_ip]

        if session.config.md5_password:
            # Spec 211: drop the peer's TCP-MD5 key (an empty key deletes it).
            from .transport_security import unregister_md5_peer, apply_listener_md5
            unregister_md5_peer(session.config.peer_ip, session.config.peer_port)
            if self.server:
                try:
                    apply_listener_md5(self.server.sockets, session.config.peer_ip, b"")
                except OSError as error:
                    self.logger.warning(f"Could not remove TCP-MD5 key for {peer_ip}: {error}")

        self.logger.info(f"Removed peer {peer_ip}")

    def _tunnel_auth_material(self, peer_as: int):
        """Initiator side: (local_nonce, peer_nonce) of the Established session, or None (legacy)."""
        for session in self._tunnel_claim_sessions(peer_as):
            if session.tunnel_local_nonce and session.tunnel_peer_nonce:
                return session.tunnel_local_nonce, session.tunnel_peer_nonce
        return None

    @staticmethod
    def _open_exchanged(session) -> bool:
        """OPENs exchanged on a live session (OpenConfirm or Established).

        OpenConfirm counts: the passive mesh side can sit in OpenConfirm while the
        initiator is already Established and dialling its tunnel (observed live,
        pre-existing FSM timing). Both nonces and the tunnel capability are known
        from the OPENs by then."""
        if session.is_established():
            return True
        return getattr(getattr(session, 'fsm', None), 'state', None) == STATE_OPENCONFIRM

    def _tunnel_claim_sessions(self, peer_as: int) -> List[BGPSession]:
        """Tunnel-capable sessions with peer_as whose OPENs were exchanged (claim candidates)."""
        out = []
        for session in list(self.sessions.values()):
            writer = getattr(session, 'writer', None)
            if (session.config.peer_as == peer_as and self._open_exchanged(session)
                    and session.config.peer_tunnel_endpoint
                    and writer is not None and not writer.is_closing()):
                out.append(session)
        return out

    @staticmethod
    def _session_source(session) -> Optional[str]:
        peername = session.writer.get_extra_info('peername')
        return peername[0] if peername else None

    async def _authorize_tunnel_claim(self, peer_as: int, source_ip: str, reader, writer):
        """Decide an NCTUN claim. Returns (session, authenticated, may_replace) or None.

        Spec 211 (F-006/F-030). The 9-byte preamble carries only an AS number, so
        a claim is bound to an Established BGP session with that AS which
        advertised the tunnel capability, and only the lower AS may initiate.

        * Both ends advertised CAP_NETCLAW_TUNNEL_AUTH: challenge/HMAC keyed by
          the two OPEN nonces of that session; explicit ACK/NACK. Authenticated
          claims may replace a live tunnel (the session peer reconnecting).
        * Legacy peer (no nonce): only a direct claim whose source equals the
          session's source and is not loopback (behind a loopback relay every
          source is 127.0.0.1, so the address proves nothing). Such a claim may
          replace a live tunnel. ``tunnel_any_source`` (NETCLAW_TUNNEL_ANY_SOURCE,
          relay opt-in) also admits other/loopback sources for legacy peers, but
          those never displace a healthy tunnel.
        """
        if peer_as >= self.local_as:
            self.logger.warning(f"Tunnel claim from AS{peer_as} at {source_ip} refused: "
                                f"only a lower-AS peer may initiate to AS{self.local_as}")
            return None
        sessions = self._tunnel_claim_sessions(peer_as)
        if not sessions:
            self.logger.warning(f"Tunnel claim for AS{peer_as} from {source_ip} refused: "
                                f"no tunnel-capable BGP session (OpenConfirm/Established) with AS{peer_as}")
            return None
        keyed = [s for s in sessions if s.tunnel_local_nonce and s.tunnel_peer_nonce]
        if keyed:
            challenge = new_tunnel_nonce()
            writer.write(TUNNEL_CHALLENGE + challenge)
            await writer.drain()
            try:
                proof = await asyncio.wait_for(reader.readexactly(32), timeout=10.0)
            except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError):
                self.logger.warning(f"Tunnel claim for AS{peer_as} from {source_ip} refused: no proof")
                return None
            for session in keyed:
                key = tunnel_auth_key(self.local_as, peer_as,
                                      session.tunnel_local_nonce, session.tunnel_peer_nonce)
                if hmac.compare_digest(proof, tunnel_auth_proof(key, challenge, peer_as, self.local_as)):
                    return session, True, True
            self.logger.warning(f"Tunnel claim for AS{peer_as} from {source_ip} refused: bad proof")
            writer.write(TUNNEL_NACK)
            return None
        loopback = _is_loopback(source_ip)
        for session in sessions:
            if self._session_source(session) == source_ip and not loopback:
                return session, False, True
        if self.tunnel_any_source:
            return sessions[0], False, False
        self.logger.warning(
            f"Tunnel claim for AS{peer_as} from {source_ip} refused: legacy (unauthenticated) peer, "
            + ("loopback source (set NETCLAW_TUNNEL_ANY_SOURCE=true only behind a trusted relay)"
               if loopback else f"session source is {', '.join(str(self._session_source(x)) for x in sessions)}"))
        return None

    def _auto_create_mesh_session(self, peer_as: int, peer_ip: str,
                                   open_msg: 'BGPOpen',
                                   template: Optional[BGPSessionConfig] = None) -> 'BGPSession':
        """
        Auto-create a mesh session for an unknown AS (open mesh mode).

        Called when mesh_open is True and an inbound connection arrives
        from an AS that has no pre-configured session.

        Args:
            peer_as: Peer AS number from OPEN
            peer_ip: Peer's source IP (TCP connection)
            open_msg: The OPEN message already read from the wire

        Returns:
            Newly created BGPSession
        """
        synthetic_key = f"mesh-as{peer_as}"

        config = BGPSessionConfig(
            local_as=self.local_as,
            local_router_id=self.router_id,
            local_ip=self.router_id,
            peer_as=peer_as,
            peer_ip=synthetic_key,
            passive=True,
            accept_any_source=True,
            mesh_endpoint=self.mesh_endpoint,
            tunnel_endpoint=self.mesh_endpoint,  # tunnel shares same endpoint
            # Spec 211: a configured mesh peer keeps its controls across re-creation;
            # an open-mesh (auto-accepted) peer gets the daemon-wide default limit.
            import_prefixes=template.import_prefixes if template else None,
            max_prefix=template.max_prefix if template else self.default_max_prefix,
            max_prefix_restart=(template.max_prefix_restart if template
                                else self.default_max_prefix_restart),
        )

        session = self.add_peer(config)

        # Configure capabilities and start in passive mode
        session._configure_capabilities()
        session.running = True

        # Store the pre-read OPEN for replay after accept
        session._pending_open = open_msg

        self.logger.info(f"MESH OPEN: Auto-created session for AS{peer_as} ({synthetic_key})")
        return session

    async def _send_mesh_directory(self, peer_ip: str) -> None:
        """
        Send mesh directory to a specific peer via a special BGP UPDATE.

        Uses the reserved prefix MESH_DIRECTORY_PREFIX with a custom
        MeshPeersAttribute containing all known mesh peers.

        Args:
            peer_ip: Peer to send directory to
        """
        session = self.sessions.get(peer_ip)
        if not session or not session.is_established():
            return

        # Build peer list (exclude the target peer's own AS)
        peer_list = []
        target_as = session.config.peer_as

        # Include ourselves
        if self.mesh_endpoint:
            peer_list.append({
                "as": self.local_as,
                "endpoint": self.mesh_endpoint,
            })

        # Include all known mesh peers except the target
        for as_num, info in self.mesh_directory.items():
            if as_num != target_as and as_num != self.local_as:
                peer_list.append({
                    "as": as_num,
                    "endpoint": info["endpoint"],
                })

        if not peer_list:
            self.logger.debug(f"No mesh peers to share with {peer_ip}")
            return

        self.logger.info(f"Sending mesh directory ({len(peer_list)} peers) to {peer_ip}")

        path_attrs = {
            ATTR_ORIGIN: OriginAttribute(ORIGIN_IGP),
            ATTR_AS_PATH: ASPathAttribute([(AS_SEQUENCE, [self.local_as])]),
            ATTR_NEXT_HOP: NextHopAttribute(self.router_id),
            ATTR_NETCLAW_MESH_PEERS: MeshPeersAttribute(peer_list),
        }

        update = BGPUpdate(
            withdrawn_routes=[],
            path_attributes=path_attrs,
            nlri=[MESH_DIRECTORY_PREFIX],
        )

        try:
            await session._send_message(update)
        except Exception as e:
            self.logger.error(f"Failed to send mesh directory to {peer_ip}: {e}")

    async def _process_mesh_directory(self, source_peer_ip: str, peers: list) -> None:
        """
        Process a received mesh directory from a peer.

        For each discovered peer that we don't already have a session with,
        auto-create an outbound mesh session and connect.

        Args:
            source_peer_ip: The peer that sent this directory
            peers: List of {"as": int, "endpoint": str} entries
        """
        if not self.mesh_open:
            self.logger.debug("Mesh directory received but mesh_open is False, ignoring")
            return

        for peer_info in peers:
            peer_as = peer_info.get("as")
            endpoint = peer_info.get("endpoint", "")

            if not peer_as or not endpoint:
                continue

            # Skip ourselves
            if peer_as == self.local_as:
                continue

            # Skip if we already have a session for this AS
            already_known = False
            for existing_session in self.sessions.values():
                if existing_session.config.peer_as == peer_as:
                    already_known = True
                    break

            if already_known:
                self.logger.debug(f"Mesh directory: AS{peer_as} already known, skipping")
                self.mesh_directory[peer_as] = {
                    "endpoint": endpoint,
                    "source": "exchange",
                }
                continue

            # Parse endpoint
            if ':' not in endpoint:
                self.logger.warning(f"Invalid mesh endpoint for AS{peer_as}: {endpoint}")
                continue

            host, port_str = endpoint.rsplit(':', 1)
            try:
                port = int(port_str)
            except ValueError:
                self.logger.warning(f"Invalid port in mesh endpoint for AS{peer_as}: {endpoint}")
                continue

            # Auto-add this peer
            self.logger.info(f"MESH DISCOVERY: Auto-adding AS{peer_as} at {endpoint}")

            # Update directory
            self.mesh_directory[peer_as] = {
                "endpoint": endpoint,
                "source": "exchange",
            }

            # Create outbound session
            config = BGPSessionConfig(
                local_as=self.local_as,
                local_router_id=self.router_id,
                local_ip=self.router_id,
                peer_as=peer_as,
                peer_ip=host,
                peer_port=port,
                hostname=True,
                mesh_endpoint=self.mesh_endpoint,
                tunnel_endpoint=self.mesh_endpoint,  # tunnel shares same endpoint
            )

            session = self.add_peer(config)
            await session.start()

            # Also create an inbound acceptor for this AS
            inbound_key = f"mesh-as{peer_as}"
            if inbound_key not in self.sessions:
                inbound_config = BGPSessionConfig(
                    local_as=self.local_as,
                    local_router_id=self.router_id,
                    local_ip=self.router_id,
                    peer_as=peer_as,
                    peer_ip=inbound_key,
                    passive=True,
                    accept_any_source=True,
                    mesh_endpoint=self.mesh_endpoint,
                    tunnel_endpoint=self.mesh_endpoint,  # tunnel shares same endpoint
                )
                self.add_peer(inbound_config)

    async def start_peer(self, peer_ip: str) -> bool:
        """
        Start BGP peer session

        Args:
            peer_ip: Peer IP address

        Returns:
            True if started successfully
        """
        if peer_ip not in self.sessions:
            self.logger.error(f"Peer {peer_ip} not found")
            return False

        session = self.sessions[peer_ip]

        try:
            await session.start()
            # Note: FSM handles TCP connection initiation via on_tcp_connect callback
            # No need to call session.connect() explicitly - it's already triggered
            # by the ManualStart event processing in the FSM

            return True

        except Exception as e:
            self.logger.error(f"Failed to start peer {peer_ip}: {e}")
            return False

    async def stop_peer(self, peer_ip: str) -> None:
        """
        Stop BGP peer session

        Args:
            peer_ip: Peer IP address
        """
        if peer_ip not in self.sessions:
            self.logger.warning(f"Peer {peer_ip} not found")
            return

        session = self.sessions[peer_ip]
        await session.stop()

    async def _on_session_established(self, peer_ip: str) -> None:
        """
        Callback when a session becomes established

        Advertises all existing Loc-RIB routes to the newly established peer,
        updates the mesh directory, and exchanges mesh peer info.

        Args:
            peer_ip: Peer IP address
        """
        self.logger.info(f"Session with {peer_ip} established - advertising existing routes")

        session = self.sessions.get(peer_ip)

        # Update mesh directory with peer's endpoint (learned from OPEN capability)
        if session and session.config.peer_mesh_endpoint:
            peer_as = session.config.peer_as
            self.mesh_directory[peer_as] = {
                "endpoint": session.config.peer_mesh_endpoint,
                "source": "direct",
            }
            self.logger.info(f"Mesh directory updated: AS{peer_as} -> {session.config.peer_mesh_endpoint}")

        # Get all prefixes from Loc-RIB
        all_routes = self.loc_rib.get_all_routes()
        all_prefixes = [route.prefix for route in all_routes]

        if all_prefixes:
            self.logger.debug(f"Advertising {len(all_prefixes)} existing routes to {peer_ip}")
            await self._advertise_routes(all_prefixes)
        else:
            self.logger.debug(f"No existing routes to advertise to {peer_ip}")

        # Send mesh directory to newly established peer
        if self.mesh_open and self.mesh_directory:
            await self._send_mesh_directory(peer_ip)

        # Notify all OTHER established peers about the new member
        if self.mesh_open and session and session.config.peer_mesh_endpoint:
            for other_ip, other_session in self.sessions.items():
                if other_ip != peer_ip and other_session.is_established():
                    await self._send_mesh_directory(other_ip)

        # --- Data-plane tunnel initiation ---
        # If peer advertised tunnel capability and we're the lower-AS side, initiate
        if session and session.config.peer_tunnel_endpoint:
            peer_as = session.config.peer_as
            tunnel_endpoint = session.config.peer_tunnel_endpoint
            if self.local_as < peer_as:
                self.logger.info(
                    f"Lower AS — initiating tunnel to AS{peer_as} at {tunnel_endpoint}"
                )
                asyncio.create_task(self.tunnel_manager.initiate_tunnel(peer_as, tunnel_endpoint))
            else:
                self.logger.info(
                    f"Higher AS — waiting for tunnel initiation from AS{peer_as}"
                )

    def enable_route_reflection(self, cluster_id: Optional[str] = None) -> None:
        """
        Enable route reflection

        Args:
            cluster_id: Cluster ID (defaults to router ID)
        """
        if not cluster_id:
            cluster_id = self.router_id

        self.route_reflector = RouteReflector(cluster_id, self.router_id)
        self.logger.info(f"Route reflection enabled with cluster ID {cluster_id}")

    def originate_route(self, prefix: str, next_hop: Optional[str] = None,
                       local_pref: int = 100, origin: int = ORIGIN_IGP) -> bool:
        """
        Originate a local route (network statement equivalent)

        Args:
            prefix: Prefix to originate (e.g., "10.2.2.2/32")
            next_hop: Next hop IP (defaults to router_id)
            local_pref: Local preference value
            origin: Origin type (IGP, EGP, INCOMPLETE)

        Returns:
            True if route was originated successfully
        """
        from .attributes import OriginAttribute, ASPathAttribute, NextHopAttribute, LocalPrefAttribute

        try:
            # Parse prefix
            if '/' in prefix:
                prefix_ip, prefix_len_str = prefix.split('/')
                prefix_len = int(prefix_len_str)
            else:
                prefix_ip = prefix
                prefix_len = 32

            # Use router_id as next_hop if not specified
            if not next_hop:
                next_hop = self.router_id

            # Build path attributes for local route
            path_attributes = {
                ATTR_ORIGIN: OriginAttribute(origin),
                ATTR_AS_PATH: ASPathAttribute([]),  # Empty AS_PATH for local routes
                ATTR_NEXT_HOP: NextHopAttribute(next_hop),
                ATTR_LOCAL_PREF: LocalPrefAttribute(local_pref)
            }

            # Create BGP route
            route = BGPRoute(
                prefix=prefix,
                prefix_len=prefix_len,
                path_attributes=path_attributes,
                peer_id=self.router_id,  # Local router is the "peer"
                peer_ip=self.router_id,
                source="local",  # Mark as locally originated
                afi=AFI_IPV4,
                safi=SAFI_UNICAST
            )

            # Install in Loc-RIB
            self.loc_rib.install_route(route)

            self.logger.info(f"Originated local route: {prefix} via {next_hop}")

            # Trigger advertisement to all peers
            asyncio.create_task(self._advertise_routes([prefix]))

            return True

        except Exception as e:
            self.logger.error(f"Failed to originate route {prefix}: {e}")
            return False

    async def _decision_process_loop(self) -> None:
        """Run BGP decision process periodically"""
        self.logger.info("Decision process loop started")

        while self.running:
            try:
                await asyncio.sleep(self.decision_process_interval)
                await self._run_decision_process()
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in decision process: {e}")

        self.logger.info("Decision process loop stopped")

    async def _run_decision_process(self) -> None:
        """
        Run BGP decision process

        This runs the best path selection algorithm across all received routes
        and updates Loc-RIB with best paths.
        """
        # Collect all prefixes from all Adj-RIB-In
        all_prefixes: Set[str] = set()

        for session in self.sessions.values():
            if session.is_established():
                prefixes = session.adj_rib_in.get_prefixes()
                all_prefixes.update(prefixes)

        if not all_prefixes:
            return

        # Run decision process for each prefix
        changed_prefixes = []

        for prefix in all_prefixes:
            # Collect all candidate routes for this prefix
            candidates: List[BGPRoute] = []

            for session in self.sessions.values():
                if not session.is_established():
                    continue

                routes = session.adj_rib_in.get_routes(prefix)

                # Apply import policy
                for route in routes:
                    filtered_route = self.policy_engine.apply_import_policy(
                        route, session.peer_id
                    )
                    if filtered_route:
                        candidates.append(filtered_route)

            if not candidates:
                # No routes for this prefix, remove from Loc-RIB if present
                if self.loc_rib.lookup(prefix):
                    self.loc_rib.remove_route(prefix)
                    changed_prefixes.append(prefix)
                    # Remove from kernel FIB
                    if self.kernel_route_manager:
                        self.kernel_route_manager.remove_route(prefix)
                continue

            # Select best path
            best_route = self.best_path_selector.select_best(candidates)

            if not best_route:
                continue

            # Check if best path changed
            current_best = self.loc_rib.lookup(prefix)

            if current_best is None:
                # New best path
                self.loc_rib.install_route(best_route)
                changed_prefixes.append(prefix)
                self.logger.debug(f"Installed new best path for {prefix} via {best_route.peer_id}")

                # Install route into kernel
                if self.kernel_route_manager and best_route.next_hop:
                    self.kernel_route_manager.install_route(
                        prefix, best_route.next_hop, protocol="bgp"
                    )

            elif current_best.peer_id != best_route.peer_id:
                # Best path changed
                self.loc_rib.install_route(best_route)
                changed_prefixes.append(prefix)
                self.logger.info(f"Best path changed for {prefix}: {current_best.peer_id} → {best_route.peer_id}")

                # Install route into kernel
                if self.kernel_route_manager and best_route.next_hop:
                    self.kernel_route_manager.install_route(
                        prefix, best_route.next_hop, protocol="bgp"
                    )

        # If best paths changed, trigger route advertisement
        if changed_prefixes:
            self.logger.debug(f"Decision process: {len(changed_prefixes)} prefixes changed")
            await self._advertise_routes(changed_prefixes)

    async def _advertise_routes(self, changed_prefixes: List[str]) -> None:
        """
        Advertise routes to peers (IPv4 via standard NLRI, IPv6 via MP_REACH_NLRI)

        Args:
            changed_prefixes: List of prefixes that changed
        """
        for session in self.sessions.values():
            if not session.is_established():
                continue

            # Split prefixes into IPv4 and IPv6 buckets
            ipv4_nlri = []
            ipv4_withdrawn = []
            ipv6_nlri = []
            ipv6_withdrawn = []

            for prefix in changed_prefixes:
                best_route = self.loc_rib.lookup(prefix)

                if best_route:
                    if self._should_advertise_to_peer(best_route, session):
                        exported_route = self.policy_engine.apply_export_policy(
                            best_route, session.peer_id
                        )
                        if exported_route:
                            if ':' in prefix:
                                ipv6_nlri.append(prefix)
                            else:
                                ipv4_nlri.append(prefix)
                else:
                    # Route withdrawn
                    if ':' in prefix:
                        ipv6_withdrawn.append(prefix)
                    else:
                        ipv4_withdrawn.append(prefix)

            # --- IPv4 UPDATE (standard NLRI field) ---
            if ipv4_nlri or ipv4_withdrawn:
                path_attrs_dict = {}
                if ipv4_nlri:
                    best_route = self.loc_rib.lookup(ipv4_nlri[0])
                    if best_route:
                        path_attrs_list = list(best_route.path_attributes.values())
                        path_attrs_list = self._prepare_attributes_for_advertisement(
                            path_attrs_list, session
                        )
                        path_attrs_dict = {attr.type_code: attr for attr in path_attrs_list
                                           if hasattr(attr, 'type_code')}

                update = BGPUpdate(
                    withdrawn_routes=ipv4_withdrawn,
                    path_attributes=path_attrs_dict,
                    nlri=ipv4_nlri
                )
                await session._send_message(update)
                session.stats['routes_advertised'] += len(ipv4_nlri)
                self.logger.info(f"IPv4: advertised {len(ipv4_nlri)} routes to {session.peer_id} (nlri={ipv4_nlri})")

            # --- IPv6 UPDATE (MP_REACH_NLRI in path attributes) ---
            if ipv6_nlri:
                best_route = self.loc_rib.lookup(ipv6_nlri[0])
                if best_route:
                    path_attrs_list = list(best_route.path_attributes.values())
                    path_attrs_list = self._prepare_attributes_for_advertisement(
                        path_attrs_list, session
                    )

                    # Build attribute dict, excluding IPv4-specific and stale MP attrs
                    path_attrs_dict = {}
                    for attr in path_attrs_list:
                        if not hasattr(attr, 'type_code'):
                            continue  # Skip pseudo-attributes like _ipv6_next_hop
                        if attr.type_code == ATTR_NEXT_HOP:
                            continue  # IPv6 next hop goes in MP_REACH_NLRI
                        if attr.type_code in (ATTR_MP_REACH_NLRI, ATTR_MP_UNREACH_NLRI):
                            continue  # Build fresh MP_REACH_NLRI below
                        path_attrs_dict[attr.type_code] = attr

                    # Determine local IPv6 next hop — prefer tunnel overlay address
                    tunnel_addr = self.tunnel_manager.get_tunnel_address(session.config.peer_as)
                    if tunnel_addr:
                        local_ipv6 = tunnel_addr  # Route through TUN device
                    else:
                        local_ipv6 = (session.config.local_ipv6
                                      or self.local_ipv6
                                      or self.router_id)

                    # Build MP_REACH_NLRI with local IPv6 as next hop
                    mp_reach = MPReachNLRIAttribute(
                        afi=AFI_IPV6,
                        safi=SAFI_UNICAST,
                        next_hop=local_ipv6,
                        nlri=ipv6_nlri
                    )
                    path_attrs_dict[ATTR_MP_REACH_NLRI] = mp_reach

                    update = BGPUpdate(
                        withdrawn_routes=[],
                        path_attributes=path_attrs_dict,
                        nlri=[]  # IPv6 prefixes go in MP_REACH_NLRI, NOT here
                    )
                    await session._send_message(update)
                    session.stats['routes_advertised'] += len(ipv6_nlri)
                    self.logger.info(f"IPv6: advertised {len(ipv6_nlri)} routes to {session.peer_id} via MP_REACH_NLRI (NH={local_ipv6})")

            # --- IPv6 Withdrawal (MP_UNREACH_NLRI) ---
            if ipv6_withdrawn:
                mp_unreach = MPUnreachNLRIAttribute(
                    afi=AFI_IPV6,
                    safi=SAFI_UNICAST,
                    withdrawn_routes=ipv6_withdrawn
                )
                update = BGPUpdate(
                    withdrawn_routes=[],
                    path_attributes={ATTR_MP_UNREACH_NLRI: mp_unreach},
                    nlri=[]
                )
                await session._send_message(update)
                self.logger.info(f"IPv6: withdrew {len(ipv6_withdrawn)} routes from {session.peer_id}")

    def _should_advertise_to_peer(self, route: BGPRoute, session: BGPSession) -> bool:
        """
        Determine if route should be advertised to peer

        Args:
            route: BGP route
            session: BGP session

        Returns:
            True if route should be advertised
        """
        # Always advertise local routes (originated by this router)
        if route.source == "local":
            return True

        # Don't advertise back to source
        if route.peer_id == session.peer_id:
            return False

        # Check route reflection rules
        if self.route_reflector:
            # Determine if route is from eBGP
            is_ebgp_source = route.peer_ip != self.router_id  # Simplified check

            return self.route_reflector.should_reflect(
                route, route.peer_id, session.peer_id, is_ebgp_source
            )

        # Standard BGP rules (no route reflection)
        # iBGP: Don't advertise iBGP routes to other iBGP peers
        # eBGP: Advertise all routes

        route_peer_as = self._get_route_peer_as(route)
        is_route_ibgp = route_peer_as == self.local_as

        session_peer_as = session.config.peer_as
        is_session_ibgp = session_peer_as == self.local_as

        if is_route_ibgp and is_session_ibgp:
            # iBGP to iBGP - don't advertise (requires full mesh or RR)
            return False

        return True

    def _get_route_peer_as(self, route: BGPRoute) -> Optional[int]:
        """
        Get peer AS from route

        Args:
            route: BGP route

        Returns:
            Peer AS number or None
        """
        if not route.has_attribute(ATTR_AS_PATH):
            return None

        as_path_attr = route.get_attribute(ATTR_AS_PATH)

        # Get first AS from AS_PATH (neighbor AS)
        if as_path_attr.segments:
            seg_type, as_list = as_path_attr.segments[0]
            if as_list:
                return as_list[0]

        return None

    def _prepare_attributes_for_advertisement(self, attributes: List[PathAttribute],
                                              session: BGPSession) -> List[PathAttribute]:
        """
        Prepare path attributes for advertisement to peer

        Modifies attributes as needed:
        - Ensure ORIGIN, AS_PATH, NEXT_HOP are present (required)
        - Update NEXT_HOP to self
        - Prepend AS_PATH with local AS (for eBGP)
        - Set LOCAL_PREF (for iBGP)

        Args:
            attributes: Original attributes
            session: Target session

        Returns:
            Modified attributes
        """
        # Track which required attributes we've seen
        has_origin = False
        has_as_path = False
        has_next_hop = False

        # Create copies to avoid modifying originals
        modified = []

        for attr in attributes:
            # Skip pseudo-attributes (e.g., _ipv6_next_hop stored as plain string)
            if not isinstance(attr, PathAttribute):
                continue

            if attr.type_code == ATTR_ORIGIN:
                # Keep ORIGIN as-is
                modified.append(attr)
                has_origin = True

            elif attr.type_code == ATTR_NEXT_HOP:
                # Update NEXT_HOP to self
                modified.append(NextHopAttribute(session.config.local_ip))
                has_next_hop = True

            elif attr.type_code == ATTR_AS_PATH:
                # Create a copy of AS_PATH attribute
                import copy
                segments_copy = copy.deepcopy(attr.segments)
                as_path_copy = ASPathAttribute(segments_copy)

                # Prepend local AS for eBGP
                if session.config.peer_as != self.local_as:  # eBGP
                    as_path_copy.prepend(self.local_as)
                modified.append(as_path_copy)
                has_as_path = True

            elif attr.type_code == ATTR_LOCAL_PREF:
                # LOCAL_PREF: Only include for iBGP, strip for eBGP
                if session.config.peer_as == self.local_as:  # iBGP
                    modified.append(attr)
                # else: skip for eBGP

            else:
                # Keep other attributes as-is
                modified.append(attr)

        # Ensure all required well-known mandatory attributes are present
        # Add them at the beginning of the list in order: ORIGIN, AS_PATH, NEXT_HOP
        if not has_origin:
            modified.insert(0, OriginAttribute(ORIGIN_IGP))

        if not has_as_path:
            as_path = ASPathAttribute([])
            if session.config.peer_as != self.local_as:  # eBGP
                as_path.prepend(self.local_as)
            # Insert after ORIGIN if present
            insert_pos = 1 if has_origin else 0
            modified.insert(insert_pos, as_path)

        if not has_next_hop:
            # Insert after ORIGIN and AS_PATH if present
            insert_pos = 0
            if has_origin:
                insert_pos += 1
            if has_as_path:
                insert_pos += 1
            modified.insert(insert_pos, NextHopAttribute(session.config.local_ip))

        # Add LOCAL_PREF for iBGP if not present
        if session.config.peer_as == self.local_as:  # iBGP
            has_local_pref = any(attr.type_code == ATTR_LOCAL_PREF for attr in modified)
            if not has_local_pref:
                modified.append(LocalPrefAttribute(100))  # Default LOCAL_PREF

        return modified

    def set_import_policy(self, peer_ip: str, policy: Policy) -> None:
        """
        Set import policy for peer

        Args:
            peer_ip: Peer IP address
            policy: Import policy
        """
        self.policy_engine.set_import_policy(peer_ip, policy)

    def set_export_policy(self, peer_ip: str, policy: Policy) -> None:
        """
        Set export policy for peer

        Args:
            peer_ip: Peer IP address
            policy: Export policy
        """
        self.policy_engine.set_export_policy(peer_ip, policy)

    def get_statistics(self) -> Dict:
        """
        Get BGP agent statistics

        Returns:
            Dictionary with statistics
        """
        stats = {
            'local_as': self.local_as,
            'router_id': self.router_id,
            'total_peers': len(self.sessions),
            'established_peers': sum(1 for s in self.sessions.values() if s.is_established()),
            'loc_rib_routes': self.loc_rib.size(),
            'peers': {}
        }

        # Per-peer statistics
        for peer_ip, session in self.sessions.items():
            stats['peers'][peer_ip] = session.get_statistics()

        # Route reflector statistics
        if self.route_reflector:
            stats['route_reflector'] = self.route_reflector.get_statistics()

        return stats

    @property
    def stats(self) -> Dict:
        """
        Get aggregated message statistics from all BGP sessions.
        Used by Prometheus metrics collector.

        Returns:
            Dictionary with aggregated message counters
        """
        aggregated = {
            'open_sent': 0,
            'open_recv': 0,
            'update_sent': 0,
            'update_recv': 0,
            'keepalive_sent': 0,
            'keepalive_recv': 0,
            'notification_sent': 0,
            'notification_recv': 0,
            'messages_sent': 0,
            'messages_received': 0
        }

        for session in self.sessions.values():
            session_stats = session.stats
            aggregated['open_sent'] += session_stats.get('open_sent', 0)
            aggregated['open_recv'] += session_stats.get('open_recv', 0)
            aggregated['update_sent'] += session_stats.get('update_sent', 0)
            aggregated['update_recv'] += session_stats.get('update_recv', 0)
            aggregated['keepalive_sent'] += session_stats.get('keepalive_sent', 0)
            aggregated['keepalive_recv'] += session_stats.get('keepalive_recv', 0)
            aggregated['notification_sent'] += session_stats.get('notification_sent', 0)
            aggregated['notification_recv'] += session_stats.get('notification_recv', 0)
            aggregated['messages_sent'] += session_stats.get('messages_sent', 0)
            aggregated['messages_received'] += session_stats.get('messages_received', 0)

        return aggregated

    def get_peer_status(self, peer_ip: str) -> Optional[Dict]:
        """
        Get status of specific peer

        Args:
            peer_ip: Peer IP address

        Returns:
            Peer status dictionary or None
        """
        session = self.sessions.get(peer_ip)
        if not session:
            return None

        return session.get_statistics()

    def get_routes(self, prefix: Optional[str] = None) -> List[BGPRoute]:
        """
        Get routes from Loc-RIB

        Args:
            prefix: Optional prefix filter

        Returns:
            List of BGP routes
        """
        if prefix:
            route = self.loc_rib.lookup(prefix)
            return [route] if route else []
        else:
            return self.loc_rib.get_all_routes()
