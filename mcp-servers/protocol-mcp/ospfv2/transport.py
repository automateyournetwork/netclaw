"""
Packet transports.

``RawSocketTransport`` speaks IP protocol 89 (RFC 2328 A.1) through a Linux
raw socket bound to one interface.  It needs root or CAP_NET_RAW.  Packets are
sent with IP TTL 1 and TOS 0xC0 (Internet Control, A.1).

``MemorySegment`` is an in-process Ethernet-like segment used by the unit
tests; it needs no privileges.
"""

import socket
import struct
from collections import deque
from typing import Callable, Deque, Dict, List, Optional, Tuple

from .constants import ALL_D_ROUTERS, ALL_SPF_ROUTERS, OSPF_PROTO


class RawSocketTransport:
    SIOCGIFADDR, SIOCGIFNETMASK, SIOCGIFMTU = 0x8915, 0x891B, 0x8921

    def __init__(self, ifname: str, address: str):
        self.ifname = ifname
        self.address = address
        self.sock: Optional[socket.socket] = None
        self.groups = set()

    def open(self) -> None:
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, OSPF_PROTO)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, self.ifname.encode() + b"\0")
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(self.address))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 0)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, 1)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xC0)
        s.setblocking(False)
        self.sock = s
        self.join(ALL_SPF_ROUTERS)

    def join(self, group: str) -> None:
        if group in self.groups:
            return
        mreq = struct.pack("4s4s", socket.inet_aton(group), socket.inet_aton(self.address))
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, mreq)
        self.groups.add(group)

    def leave(self, group: str) -> None:
        if group not in self.groups:
            return
        mreq = struct.pack("4s4s", socket.inet_aton(group), socket.inet_aton(self.address))
        self.sock.setsockopt(socket.IPPROTO_IP, socket.IP_DROP_MEMBERSHIP, mreq)
        self.groups.discard(group)

    def fileno(self) -> int:
        return self.sock.fileno()

    def send(self, dst: str, data: bytes) -> None:
        self.sock.sendto(data, (dst, 0))

    def recv(self) -> Optional[Tuple[str, str, bytes]]:
        """Returns (src, dst, ospf_payload) or None.  The kernel hands raw
        sockets the full IP datagram."""
        try:
            data, _ = self.sock.recvfrom(65535)
        except BlockingIOError:
            return None
        if len(data) < 20 or data[9] != OSPF_PROTO:
            return None
        ihl = (data[0] & 0x0F) * 4
        total = struct.unpack("!H", data[2:4])[0]
        return socket.inet_ntoa(data[12:16]), socket.inet_ntoa(data[16:20]), data[ihl:total]

    def close(self) -> None:
        if self.sock:
            self.sock.close()
            self.sock = None


def discover_interface(ifname: str):
    """Linux only: (address, prefix_len, mtu) of an interface via ioctl."""
    import fcntl
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        req = struct.pack("256s", ifname.encode()[:15])
        addr = socket.inet_ntoa(fcntl.ioctl(s, RawSocketTransport.SIOCGIFADDR, req)[20:24])
        mask = socket.inet_ntoa(fcntl.ioctl(s, RawSocketTransport.SIOCGIFNETMASK, req)[20:24])
        mtu = struct.unpack("I", fcntl.ioctl(s, RawSocketTransport.SIOCGIFMTU, req)[16:20])[0]
    finally:
        s.close()
    return addr, bin(struct.unpack("!I", socket.inet_aton(mask))[0]).count("1"), mtu


class MemorySegment:
    """A shared L2 segment for tests.  Delivery is queued and drained by
    ``deliver()`` so that engines never re-enter one another."""

    def __init__(self):
        self.ports: List["MemoryPort"] = []
        self.queue: Deque[Tuple["MemoryPort", str, str, bytes]] = deque()
        self.drop: Optional[Callable[[str, str, bytes], bool]] = None
        self.log: List[Tuple[str, str, str, bytes]] = []

    def port(self, address: str) -> "MemoryPort":
        p = MemoryPort(self, address)
        self.ports.append(p)
        return p

    def deliver(self, limit: int = 10000) -> int:
        n = 0
        while self.queue and n < limit:
            sender, dst, src, data = self.queue.popleft()
            self.log.append((src, dst, "", data))
            if self.drop and self.drop(src, dst, data):
                continue
            for p in self.ports:
                if p is sender or p.handler is None:
                    continue
                if dst == p.address or dst in p.groups:
                    p.handler(src, dst, data)
            n += 1
        return n


class MemoryPort:
    def __init__(self, seg: MemorySegment, address: str):
        self.seg, self.address, self.groups = seg, address, {ALL_SPF_ROUTERS}
        self.handler = None

    def send(self, dst: str, data: bytes) -> None:
        self.seg.queue.append((self, dst, self.address, data))

    def join(self, g): self.groups.add(g)
    def leave(self, g): self.groups.discard(g)
