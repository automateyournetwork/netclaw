"""Layer-2 transport for IS-IS: AF_PACKET raw sockets (Linux only).

IS-IS is not carried in IP: PDUs ride in IEEE 802.3 frames with LLC
DSAP/SSAP 0xFE and control 0x03 (ISO 10589 §8.4.8), addressed to the
AllL1ISs/AllL2ISs multicast MACs 01:80:C2:00:00:14/15 (and AllISs
09:00:2B:00:00:05 on point-to-point circuits).  Needs root or CAP_NET_RAW.
"""

import fcntl
import socket
import struct
from typing import Optional, Tuple

from .constants import MAC_ALL_IS, MAC_ALL_L1_IS, MAC_ALL_L2_IS
from .pdu import build_frame, parse_frame

ETH_P_ALL = 0x0003
SOL_PACKET = 263
PACKET_ADD_MEMBERSHIP = 1
PACKET_MR_MULTICAST = 0
PACKET_MR_ALLMULTI = 2
PACKET_OUTGOING = 4
SIOCGIFADDR = 0x8915
SIOCGIFNETMASK = 0x891B
SIOCGIFHWADDR = 0x8927


class TransportError(RuntimeError):
    pass


def iface_mac(name: str) -> bytes:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        info = fcntl.ioctl(s.fileno(), SIOCGIFHWADDR, struct.pack("256s", name.encode()[:15]))
    return info[18:24]


def iface_ipv4(name: str) -> Optional[Tuple[str, int]]:
    """Primary IPv4 address and prefix length, or None."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            ifr = struct.pack("256s", name.encode()[:15])
            addr = socket.inet_ntoa(fcntl.ioctl(s.fileno(), SIOCGIFADDR, ifr)[20:24])
            mask = socket.inet_ntoa(fcntl.ioctl(s.fileno(), SIOCGIFNETMASK, ifr)[20:24])
    except OSError:
        return None
    return addr, bin(int.from_bytes(socket.inet_aton(mask), "big")).count("1")


class PacketTransport:
    """Raw L2 send/receive bound to one interface."""

    def __init__(self, ifname: str) -> None:
        if not hasattr(socket, "AF_PACKET"):
            raise TransportError("AF_PACKET is Linux-only; run the IS-IS speaker in a Linux host or container")
        self.ifname = ifname
        try:
            self.sock = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(ETH_P_ALL))
            self.sock.bind((ifname, 0))
        except PermissionError as exc:
            raise TransportError("AF_PACKET needs root or CAP_NET_RAW") from exc
        except OSError as exc:
            raise TransportError(f"cannot open {ifname}: {exc}") from exc
        self.sock.setblocking(False)
        self.mac = iface_mac(ifname)
        self._join()

    def _join(self) -> None:
        idx = socket.if_nametoindex(self.ifname)
        for mac in (MAC_ALL_L1_IS, MAC_ALL_L2_IS, MAC_ALL_IS):
            mreq = struct.pack("iHH8s", idx, PACKET_MR_MULTICAST, 6, mac + b"\x00\x00")
            try:
                self.sock.setsockopt(SOL_PACKET, PACKET_ADD_MEMBERSHIP, mreq)
            except OSError:
                # fall back to all-multicast so the NIC filter cannot hide IS-IS
                self.sock.setsockopt(SOL_PACKET, PACKET_ADD_MEMBERSHIP,
                                     struct.pack("iHH8s", idx, PACKET_MR_ALLMULTI, 0, b"\x00" * 8))
                break

    def fileno(self) -> int:
        return self.sock.fileno()

    def send(self, dst: bytes, pdu: bytes) -> None:
        self.sock.send(build_frame(dst, self.mac, pdu))

    def recv_all(self):
        """Yield (dst, src, pdu) for every pending IS-IS frame."""
        while True:
            try:
                frame, meta = self.sock.recvfrom(2048)
            except BlockingIOError:
                return
            if meta[2] == PACKET_OUTGOING:
                continue
            parsed = parse_frame(frame)
            if parsed is None or parsed[1] == self.mac:
                continue
            yield parsed

    def close(self) -> None:
        self.sock.close()
