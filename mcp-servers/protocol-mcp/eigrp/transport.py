"""Raw-socket transport and asyncio runner (Linux; needs CAP_NET_RAW).

RFC 7868 Section 6.1: EIGRP is IP protocol 88; HELLOs go to 224.0.0.10.
"""

from __future__ import annotations

import asyncio
import fcntl
import logging
import socket
import struct

from .constants import EIGRP_MCAST_V4, IP_PROTO_EIGRP
from .packets import PacketError, strip_ip_header
from .speaker import EIGRPSpeaker

log = logging.getLogger("eigrp.transport")

SO_BINDTODEVICE = getattr(socket, "SO_BINDTODEVICE", 25)
SIOCGIFADDR = 0x8915


def interface_address(ifname: str) -> str:
    """IPv4 address of ``ifname`` (Linux SIOCGIFADDR)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        packed = fcntl.ioctl(s.fileno(), SIOCGIFADDR, struct.pack("256s", ifname[:15].encode()))
        return socket.inet_ntoa(packed[20:24])
    finally:
        s.close()


class RawSocketTransport:
    def __init__(self, ifname: str, address: str):
        self.address = address
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_RAW, IP_PROTO_EIGRP)
        self.sock.setsockopt(socket.SOL_SOCKET, SO_BINDTODEVICE, ifname.encode() + b"\0")
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 0)
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, 2)
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xC0)  # CS6, as routing protocols
        mreq = socket.inet_aton(EIGRP_MCAST_V4) + socket.inet_aton(address)
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        self.sock.setblocking(False)

    def send(self, dst: str, data: bytes) -> None:
        try:
            self.sock.sendto(data, (dst, 0))
        except OSError as exc:
            log.warning("send to %s failed: %s", dst, exc)

    def recv(self):
        data, _ = self.sock.recvfrom(65535)
        return strip_ip_header(data)

    def close(self) -> None:
        self.sock.close()


async def run(speaker: EIGRPSpeaker, transport: RawSocketTransport,
              stop: asyncio.Event, tick_interval: float = 0.1) -> None:
    """Drive ``speaker`` from ``transport`` until ``stop`` is set."""
    loop = asyncio.get_running_loop()

    def readable() -> None:
        while True:
            try:
                src, _dst, payload = transport.recv()
            except BlockingIOError:
                return
            except PacketError:
                continue
            speaker.handle_datagram(src, payload)

    loop.add_reader(transport.sock.fileno(), readable)
    try:
        while not stop.is_set():
            speaker.tick()
            try:
                await asyncio.wait_for(stop.wait(), timeout=tick_interval)
            except asyncio.TimeoutError:
                pass
    finally:
        loop.remove_reader(transport.sock.fileno())
        speaker.send_goodbye()
