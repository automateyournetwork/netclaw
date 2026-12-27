"""AF_PACKET transport for LLDP (Linux, root or CAP_NET_RAW)."""
import fcntl
import socket
import struct

from .pdu import ETHERTYPE, LLDP_MAC, build_frame, parse_frame

SOL_PACKET, PACKET_ADD_MEMBERSHIP, PACKET_MR_MULTICAST, PACKET_MR_ALLMULTI, PACKET_OUTGOING = 263, 1, 0, 2, 4
SIOCGIFHWADDR = 0x8927


class TransportError(RuntimeError):
    pass


def iface_mac(name: str) -> bytes:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        return fcntl.ioctl(s.fileno(), SIOCGIFHWADDR, struct.pack("256s", name.encode()[:15]))[18:24]


class PacketTransport:
    def __init__(self, ifname: str) -> None:
        if not hasattr(socket, "AF_PACKET"):
            raise TransportError("AF_PACKET is Linux-only")
        self.ifname = ifname
        try:
            self.sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETHERTYPE))
            self.sock.bind((ifname, 0))
        except PermissionError as exc:
            raise TransportError("AF_PACKET needs root or CAP_NET_RAW") from exc
        except OSError as exc:
            raise TransportError(f"cannot open {ifname}: {exc}") from exc
        self.sock.setblocking(False)
        self.mac = iface_mac(ifname)
        idx = socket.if_nametoindex(ifname)
        try:
            self.sock.setsockopt(SOL_PACKET, PACKET_ADD_MEMBERSHIP, struct.pack("iHH8s", idx, PACKET_MR_MULTICAST, 6, LLDP_MAC + b"\x00\x00"))
        except OSError:
            self.sock.setsockopt(SOL_PACKET, PACKET_ADD_MEMBERSHIP, struct.pack("iHH8s", idx, PACKET_MR_ALLMULTI, 0, b"\x00" * 8))

    def fileno(self) -> int:
        return self.sock.fileno()

    def send(self, pdu: bytes) -> None:
        self.sock.send(build_frame(self.mac, pdu))

    def recv_all(self):
        while True:
            try:
                frame, meta = self.sock.recvfrom(2048)
            except BlockingIOError:
                return
            if meta[2] == PACKET_OUTGOING:
                continue
            parsed = parse_frame(frame)
            if parsed and parsed[0] != self.mac:
                yield parsed

    def close(self) -> None:
        self.sock.close()
