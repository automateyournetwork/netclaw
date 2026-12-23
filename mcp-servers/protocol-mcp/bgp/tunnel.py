"""
NetClaw IP-over-TCP Tunnel Manager

Establishes a data-plane tunnel alongside each BGP session:
- Protocol discrimination via 5-byte magic "NCTUN" + 4-byte AS on port 1179
- Length-prefixed framing: [2-byte big-endian length][raw IP packet]
- Asyncio forwarding: TUN <-> TCP
- Deterministic IPv6 /127 address assignment per peer pair

Lower-AS side initiates the tunnel TCP connection (avoids collision).
"""

import asyncio
import hashlib
import hmac
import logging
import os
import struct
import subprocess
from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple

from .constants import (
    NCTUN_MAGIC, NCTUN_FRAME_HEADER_SIZE, NCTUN_MAX_PACKET_SIZE,
)
from .tun import TUNDevice

logger = logging.getLogger("TunnelManager")

# Global tunnel index counter
_tun_index = 0

# Spec 211 (F-006) authenticated NCTUN handshake ("v2"). Used only when BOTH
# sides advertised CAP_NETCLAW_TUNNEL_AUTH (a fresh 16-byte nonce per OPEN), so
# a legacy peer never sees these bytes. After the 9-byte preamble:
#   acceptor  -> TUNNEL_CHALLENGE + 16-byte random challenge
#   initiator -> HMAC-SHA256(key, TUNNEL_AUTH_LABEL + challenge + !II(init_as, acc_as))
#   acceptor  -> TUNNEL_ACK (tunnel bound) or TUNNEL_NACK (refused), then frames
# key = OPEN nonce of the lower AS || OPEN nonce of the higher AS: material that
# only the two ends of that Established BGP session hold.
TUNNEL_CHALLENGE = b"\x02"
TUNNEL_ACK = b"\x01"
TUNNEL_NACK = b"\x00"
TUNNEL_NONCE_LEN = 16
TUNNEL_AUTH_LABEL = b"NCTUN-AUTH-1"


def new_tunnel_nonce() -> bytes:
    return os.urandom(TUNNEL_NONCE_LEN)


def tunnel_auth_key(local_as: int, peer_as: int, local_nonce: bytes, peer_nonce: bytes) -> bytes:
    """Session-bound key: lower-AS nonce first, so both ends derive the same bytes."""
    return local_nonce + peer_nonce if local_as < peer_as else peer_nonce + local_nonce


def tunnel_auth_proof(key: bytes, challenge: bytes, initiator_as: int, acceptor_as: int) -> bytes:
    return hmac.new(key, TUNNEL_AUTH_LABEL + challenge + struct.pack("!II", initiator_as, acceptor_as),
                    hashlib.sha256).digest()


def compute_tunnel_addresses(local_as: int, peer_as: int) -> Tuple[str, str]:
    """
    Deterministic overlay address assignment for a peer pair.

    Overlay prefix: fd00:cc::/48
    For pair (AS_low, AS_high): subnet fd00:cc:{low_hex}:{high_hex}::/127
    Lower AS gets ::0, higher AS gets ::1

    Args:
        local_as: Our AS number
        peer_as: Peer AS number

    Returns:
        (local_address, remote_address) as full IPv6 address strings
    """
    as_low = min(local_as, peer_as)
    as_high = max(local_as, peer_as)

    subnet = f"fd00:cc:{as_low:x}:{as_high:x}::"

    if local_as <= peer_as:
        return f"{subnet}0", f"{subnet}1"
    else:
        return f"{subnet}1", f"{subnet}0"


@dataclass
class PeerTunnel:
    """State for a single peer's data-plane tunnel."""
    peer_as: int
    local_as: int
    tun_device: Optional[TUNDevice] = None
    reader: Optional[asyncio.StreamReader] = None
    writer: Optional[asyncio.StreamWriter] = None
    local_address: str = ""
    remote_address: str = ""
    tun_to_tcp_task: Optional[asyncio.Task] = None
    tcp_to_tun_task: Optional[asyncio.Task] = None
    running: bool = False
    session_epoch: Optional[float] = None  # established_time of the authorising BGP session
    stats: Dict = field(default_factory=lambda: {
        "packets_tx": 0, "packets_rx": 0,
        "bytes_tx": 0, "bytes_rx": 0,
        "errors": 0,
    })


class TunnelManager:
    """
    Manages data-plane tunnels for all BGP peers.

    Lifecycle:
    1. BGP session established, both peers advertise CAP_NETCLAW_TUNNEL=201
    2. Lower-AS side initiates TCP connection with NCTUN magic + 4-byte AS
    3. Higher-AS side accepts via protocol discrimination in agent._handle_incoming_connection
    4. Both sides create TUN device, assign overlay addresses, start forwarding
    """

    def __init__(self, local_as: int, kernel_route_manager=None, max_tunnels: int = 64):
        self.local_as = local_as
        self.kernel_route_manager = kernel_route_manager
        self.tunnels: Dict[int, PeerTunnel] = {}  # peer_as -> PeerTunnel
        # Spec 211 (F-030): upper bound on concurrently held tunnels (TUN fds).
        self.max_tunnels = max_tunnels
        # Spec 211 (F-030): ASes holding a reserved slot while a setup is in flight,
        # so the cap is check-and-reserve, not check-then-await.
        self._reserved: set = set()
        # Spec 211 (F-006): callable peer_as -> (local_nonce, peer_nonce) or None,
        # set by BGPAgent from the Established session (authenticated handshake).
        self.auth_provider = None
        self.logger = logging.getLogger(f"TunnelManager[AS{local_as}]")
        self._forwarding_enabled = False

    def enable_ip_forwarding(self) -> None:
        """Enable kernel IP forwarding (requires sudo)."""
        if self._forwarding_enabled:
            return
        for cmd in [
            ["sysctl", "-w", "net.ipv4.ip_forward=1"],
            ["sysctl", "-w", "net.ipv6.conf.all.forwarding=1"],
        ]:
            try:
                subprocess.run(cmd, capture_output=True, timeout=5)
            except Exception as e:
                self.logger.warning("Could not run %s: %s", " ".join(cmd), e)
        self._forwarding_enabled = True
        self.logger.info("IP forwarding enabled (v4+v6)")

    def _reserve(self, peer_as: int) -> bool:
        """Atomically reserve a tunnel slot for peer_as (no await between check and add)."""
        if peer_as in self._reserved:
            return False
        if peer_as not in self.tunnels and len(self.tunnels) + len(self._reserved) >= self.max_tunnels:
            self.logger.warning("Tunnel for AS%d refused: %d tunnel limit reached", peer_as, self.max_tunnels)
            return False
        self._reserved.add(peer_as)
        return True

    async def initiate_tunnel(self, peer_as: int, endpoint: str,
                              retries: int = 3, retry_delay: float = 10.0) -> bool:
        """
        Initiate outbound tunnel connection (called by lower-AS side).

        Args:
            peer_as: Peer AS number
            endpoint: Peer's tunnel endpoint "host:port"
            retries: Number of retry attempts
            retry_delay: Seconds between retries

        Returns:
            True if tunnel established successfully
        """
        existing = self.tunnels.get(peer_as)
        if existing is not None and self._healthy(existing):
            self.logger.debug("Tunnel to AS%d already active", peer_as)
            return True

        if endpoint.startswith("ziti://"):  # spec 291: an OpenZiti service has no port
            host, port = endpoint, 0
        else:
            # Parse host:port (handle hostname:port format)
            host, _, port_str = endpoint.rpartition(":")
            port = int(port_str)

        if not self._reserve(peer_as):
            return False
        try:
            for attempt in range(1, retries + 1):
                existing = self.tunnels.get(peer_as)
                if existing is not None and self._healthy(existing):
                    return True

                self.logger.info("Initiating tunnel to AS%d at %s:%d (attempt %d/%d)",
                                 peer_as, host, port, attempt, retries)

                writer = None
                try:
                    # Spec 211: signed with TCP-MD5 when (host, port) is an MD5 peer's
                    # shared port; otherwise exactly asyncio.open_connection.
                    from .transport_security import open_connection as _ts_open_connection
                    reader, writer = await asyncio.wait_for(
                        _ts_open_connection(host, port),
                        timeout=30.0,
                    )
                    # Send magic + our AS number for identification
                    writer.write(NCTUN_MAGIC + struct.pack("!I", self.local_as))
                    await writer.drain()

                    auth = self.auth_provider(peer_as) if self.auth_provider else None
                    if auth:
                        ok = await self._initiator_auth(peer_as, reader, writer, auth)
                    else:
                        # Legacy peer (no tunnel-auth capability): no ACK on the wire.
                        # Brief pause, then treat a remote FIN/close as refusal.
                        await asyncio.sleep(0.5)
                        ok = not writer.is_closing() and not reader.at_eof()
                    if not ok:
                        self.logger.warning("Tunnel to AS%d refused by remote during handshake (attempt %d)",
                                            peer_as, attempt)
                        writer.close()
                    else:
                        tunnel = await self._setup_tunnel(peer_as, reader, writer)
                        if tunnel:
                            self.logger.info("Tunnel to AS%d established (initiator)", peer_as)
                            return True
                        self.logger.warning("Tunnel setup failed for AS%d (attempt %d)", peer_as, attempt)
                        writer.close()

                except Exception as e:
                    self.logger.error("Failed to initiate tunnel to AS%d (attempt %d): %s",
                                      peer_as, attempt, e)
                    if writer is not None:
                        writer.close()

                if attempt < retries:
                    self.logger.info("Retrying tunnel to AS%d in %.0fs...", peer_as, retry_delay)
                    await asyncio.sleep(retry_delay)

            self.logger.error("All %d tunnel attempts to AS%d failed", retries, peer_as)
            return False
        finally:
            self._reserved.discard(peer_as)

    async def _initiator_auth(self, peer_as, reader, writer, auth) -> bool:
        """Answer the acceptor's challenge; True only on an explicit ACK."""
        local_nonce, peer_nonce = auth
        head = await asyncio.wait_for(reader.readexactly(1 + TUNNEL_NONCE_LEN), timeout=10.0)
        if head[:1] != TUNNEL_CHALLENGE:
            return False
        key = tunnel_auth_key(self.local_as, peer_as, local_nonce, peer_nonce)
        writer.write(tunnel_auth_proof(key, head[1:], self.local_as, peer_as))
        await writer.drain()
        verdict = await asyncio.wait_for(reader.readexactly(1), timeout=10.0)
        return verdict == TUNNEL_ACK

    async def accept_tunnel(self, peer_as: int,
                            reader: asyncio.StreamReader,
                            writer: asyncio.StreamWriter,
                            session_epoch: Optional[float] = None,
                            may_replace: bool = False,
                            ack: bytes = b"") -> bool:
        """
        Accept inbound tunnel connection (called by higher-AS side).

        The NCTUN magic + 4-byte AS have already been consumed by the agent's
        protocol discrimination logic, which has also bound the claim to an
        Established BGP session (spec 211, F-006).

        Args:
            peer_as: Peer AS number (read from tunnel handshake)
            reader: TCP stream reader
            writer: TCP stream writer
            session_epoch: Establishment time of the authorising BGP session
            may_replace: the claim is authenticated (handshake HMAC, or a direct
                same-source claim), so it may replace a live tunnel
            ack: byte written to the initiator once the tunnel is bound (v2 only)

        Returns:
            True if tunnel set up successfully
        """
        existing = self.tunnels.get(peer_as)
        if existing is not None and self._healthy(existing) and not may_replace and not (
                session_epoch is not None and existing.session_epoch is not None
                and session_epoch > existing.session_epoch):
            # Spec 211 (F-006): an unauthenticated (relay opt-in) claim never displaces
            # a healthy tunnel unless the authorising session was re-established.
            self.logger.warning("Tunnel claim for AS%d refused: healthy tunnel already bound", peer_as)
            return False
        # Spec 211 (F-030): reserve before any await; bounds TUN devices / fds.
        if not self._reserve(peer_as):
            return False
        try:
            self.logger.info("Accepting tunnel from AS%d", peer_as)
            tunnel = await self._setup_tunnel(peer_as, reader, writer,
                                              session_epoch=session_epoch, ack=ack)
        finally:
            self._reserved.discard(peer_as)
        if tunnel:
            self.logger.info("Tunnel from AS%d established (acceptor)", peer_as)
            return True
        return False

    @staticmethod
    def _healthy(tunnel: PeerTunnel) -> bool:
        """A tunnel is healthy while both forwarders run on an open socket."""
        tasks = [tunnel.tun_to_tcp_task, tunnel.tcp_to_tun_task]
        return bool(tunnel.running and tunnel.writer is not None and not tunnel.writer.is_closing()
                    and all(task is not None and not task.done() for task in tasks))

    async def _setup_tunnel(self, peer_as: int,
                            reader: asyncio.StreamReader,
                            writer: asyncio.StreamWriter,
                            session_epoch: Optional[float] = None,
                            ack: bytes = b"") -> Optional[PeerTunnel]:
        """Common tunnel setup: create TUN, assign addresses, start forwarding."""
        global _tun_index

        # Tear down existing tunnel for this peer if any
        if peer_as in self.tunnels:
            await self.teardown_tunnel(peer_as)

        # Compute overlay addresses
        local_addr, remote_addr = compute_tunnel_addresses(self.local_as, peer_as)

        # Create TUN device
        tun_name = f"nclaw{_tun_index}"
        _tun_index += 1

        tun = TUNDevice(tun_name)
        try:
            actual_name = tun.open()
        except OSError as e:
            self.logger.error("Cannot create TUN %s: %s (need sudo?)", tun_name, e)
            return None

        # Bring up and configure
        tun.bring_up()
        tun.set_mtu(NCTUN_MAX_PACKET_SIZE)
        tun.configure_address(local_addr, 127)

        # Enable IP forwarding
        self.enable_ip_forwarding()

        # Create tunnel state
        tunnel = PeerTunnel(
            peer_as=peer_as,
            local_as=self.local_as,
            tun_device=tun,
            reader=reader,
            writer=writer,
            local_address=local_addr,
            remote_address=remote_addr,
            running=True,
            session_epoch=session_epoch,
        )
        self.tunnels[peer_as] = tunnel

        # v2 handshake: the ACK precedes any frame (no await before the tasks start).
        if ack:
            writer.write(ack)

        # Start forwarding tasks
        tunnel.tun_to_tcp_task = asyncio.create_task(
            self._forward_tun_to_tcp(tunnel)
        )
        tunnel.tcp_to_tun_task = asyncio.create_task(
            self._forward_tcp_to_tun(tunnel)
        )

        self.logger.info(
            "Tunnel AS%d ready: %s <-> %s on %s",
            peer_as, local_addr, remote_addr, actual_name
        )

        # Store endpoint for reconnection
        tunnel._endpoint = endpoint if hasattr(tunnel, '_endpoint') else None

        return tunnel

    async def _forward_tun_to_tcp(self, tunnel: PeerTunnel) -> None:
        """Read IP packets from TUN, length-frame them, send over TCP."""
        loop = asyncio.get_event_loop()
        tun = tunnel.tun_device

        while tunnel.running and tunnel.writer and not tunnel.writer.is_closing():
            try:
                # Read from TUN fd in executor (blocking read)
                packet = await loop.run_in_executor(None, tun.read_packet)
                if not packet:
                    await asyncio.sleep(0.01)
                    continue

                if len(packet) > NCTUN_MAX_PACKET_SIZE:
                    tunnel.stats["errors"] += 1
                    continue

                # Frame: [2-byte big-endian length][raw IP packet]
                frame = struct.pack("!H", len(packet)) + packet
                tunnel.writer.write(frame)
                await tunnel.writer.drain()

                tunnel.stats["packets_tx"] += 1
                tunnel.stats["bytes_tx"] += len(packet)

            except asyncio.CancelledError:
                break
            except (ConnectionError, BrokenPipeError):
                self.logger.warning("Tunnel TCP lost (tun->tcp) AS%d", tunnel.peer_as)
                break
            except Exception as e:
                self.logger.error("tun->tcp error AS%d: %s", tunnel.peer_as, e)
                tunnel.stats["errors"] += 1
                await asyncio.sleep(0.1)

    async def _forward_tcp_to_tun(self, tunnel: PeerTunnel) -> None:
        """Read length-framed IP packets from TCP, write to TUN."""
        tun = tunnel.tun_device
        loop = asyncio.get_event_loop()

        while tunnel.running and tunnel.reader:
            try:
                # Read 2-byte length header
                len_bytes = await tunnel.reader.readexactly(NCTUN_FRAME_HEADER_SIZE)
                pkt_len = struct.unpack("!H", len_bytes)[0]

                if pkt_len == 0 or pkt_len > NCTUN_MAX_PACKET_SIZE:
                    tunnel.stats["errors"] += 1
                    continue

                # Read packet payload
                packet = await tunnel.reader.readexactly(pkt_len)

                # Write to TUN in executor (blocking write)
                await loop.run_in_executor(None, tun.write_packet, packet)

                tunnel.stats["packets_rx"] += 1
                tunnel.stats["bytes_rx"] += pkt_len

            except asyncio.IncompleteReadError:
                self.logger.warning("Tunnel TCP closed (tcp->tun) AS%d", tunnel.peer_as)
                break
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error("tcp->tun error AS%d: %s", tunnel.peer_as, e)
                tunnel.stats["errors"] += 1
                await asyncio.sleep(0.1)

    async def teardown_tunnel(self, peer_as: int) -> None:
        """Tear down tunnel for a specific peer."""
        tunnel = self.tunnels.pop(peer_as, None)
        if not tunnel:
            return

        tunnel.running = False

        # Cancel forwarding tasks
        for task in [tunnel.tun_to_tcp_task, tunnel.tcp_to_tun_task]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

        # Close TCP
        if tunnel.writer:
            try:
                tunnel.writer.close()
                await tunnel.writer.wait_closed()
            except Exception:
                pass

        # Close TUN device
        if tunnel.tun_device:
            tunnel.tun_device.close()

        self.logger.info("Tunnel to AS%d torn down", peer_as)

    async def teardown_all(self) -> None:
        """Tear down all tunnels (called on shutdown)."""
        for peer_as in list(self.tunnels.keys()):
            await self.teardown_tunnel(peer_as)

    def get_tunnel_address(self, peer_as: int) -> Optional[str]:
        """Get our local overlay address for a specific peer tunnel."""
        tunnel = self.tunnels.get(peer_as)
        if tunnel and tunnel.running:
            return tunnel.local_address
        return None

    def get_tunnel_stats(self) -> Dict:
        """Get statistics for all tunnels."""
        return {
            f"AS{peer_as}": {
                "local_address": t.local_address,
                "remote_address": t.remote_address,
                "tun_device": t.tun_device.name if t.tun_device else None,
                "running": t.running,
                **t.stats,
            }
            for peer_as, t in self.tunnels.items()
        }
