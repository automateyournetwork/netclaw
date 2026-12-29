"""Sockets for the FHRP speakers. HSRP is plain UDP/1985; VRRP is raw IP protocol 112 (needs root or CAP_NET_RAW)."""
import socket
import struct
from typing import Iterator, Tuple

from .hsrp import PORT, V1_GROUP, V2_GROUP
from .vrrp import GROUP as VRRP_GROUP, PROTO


def _join(sock: socket.socket, group: str, address: str) -> None:
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack("4s4s", socket.inet_aton(group), socket.inet_aton(address)))


class HsrpTransport:
    def __init__(self, ifname: str, address: str) -> None:
        self.ifname, self.address = ifname, address
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_BINDTODEVICE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, ifname.encode() + b"\0")
        s.bind(("", PORT))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 0)
        for g in (V1_GROUP, V2_GROUP):
            _join(s, g, address)
        s.setblocking(False)
        self.sock = s

    def fileno(self) -> int:
        return self.sock.fileno()

    def send(self, dst: str, data: bytes) -> None:
        self.sock.sendto(data, (dst, PORT))

    def recv_all(self) -> Iterator[Tuple[str, bytes]]:
        while True:
            try:
                data, (src, _p) = self.sock.recvfrom(1500)
            except BlockingIOError:
                return
            if src != self.address:
                yield src, data

    def close(self) -> None:
        self.sock.close()


class VrrpTransport:
    def __init__(self, ifname: str, address: str) -> None:
        self.ifname, self.address = ifname, address
        s = socket.socket(socket.AF_INET, socket.SOCK_RAW, PROTO)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, ifname.encode() + b"\0")
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(address))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)      # RFC 5798: TTL must be 255
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_LOOP, 0)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_TTL, 255)
        s.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0xC0)
        _join(s, VRRP_GROUP, address)
        s.setblocking(False)
        self.sock = s

    def fileno(self) -> int:
        return self.sock.fileno()

    def send(self, dst: str, data: bytes) -> None:
        self.sock.sendto(data, (dst, 0))

    def recv_all(self) -> Iterator[Tuple[str, int, bytes]]:
        while True:
            try:
                data, _ = self.sock.recvfrom(1500)
            except BlockingIOError:
                return
            if len(data) < 20 or data[9] != PROTO:
                continue
            ihl = (data[0] & 0x0F) * 4
            src = socket.inet_ntoa(data[12:16])
            if src != self.address:
                yield src, data[8], data[ihl:struct.unpack("!H", data[2:4])[0]]

    def close(self) -> None:
        self.sock.close()
