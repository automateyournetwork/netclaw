"""EIGRP packet and TLV codec — RFC 7868 Section 6.

Pure functions / dataclasses, no I/O.  Malformed TLVs cause the containing packet
to be discarded (Section 6.6): every decode problem raises :class:`PacketError`.
"""

from __future__ import annotations

import ipaddress
import socket
import struct
from dataclasses import dataclass, field
from typing import List, Optional, Union

from .constants import *  # noqa: F401,F403
from .metric import METRIC_LEN, VectorMetric


class PacketError(ValueError):
    """Packet is malformed and must be silently discarded."""


# --------------------------------------------------------------------------- checksum

def checksum(data: bytes) -> int:
    """Ones' complement of the ones' complement sum (RFC 7868 Section 6.5).

    ``data`` must have the checksum field zeroed.
    """
    if len(data) % 2:
        data += b"\x00"
    total = 0
    for (word,) in struct.iter_unpack("!H", data):
        total += word
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


# --------------------------------------------------------------------------- TLVs

@dataclass
class ParameterTlv:
    """RFC 7868 Section 6.7.1."""
    k: tuple = DEFAULT_K
    hold_time: int = DEFAULT_HOLD_TIME

    @property
    def goodbye(self) -> bool:
        """Section 6.7.7 note: legacy goodbye = all K-values 255 (K6 excepted)."""
        return all(v == 255 for v in self.k[:5])


@dataclass
class SequenceTlv:
    """RFC 7868 Section 6.7.3: IPv4 neighbours that must NOT enter CR mode."""
    addresses: List[str] = field(default_factory=list)


@dataclass
class SoftwareVersionTlv:
    """RFC 7868 Section 6.7.4."""
    vendor_major: int = 1
    vendor_minor: int = 0
    eigrp_major: int = 2
    eigrp_minor: int = 0


@dataclass
class MulticastSequenceTlv:
    """RFC 7868 Section 6.7.5."""
    sequence: int = 0


@dataclass
class PeerTerminationTlv:
    """RFC 7868 Section 6.7.7 (address list kept raw, contents not interpreted)."""
    raw: bytes = b""


@dataclass
class AuthenticationTlv:
    """RFC 7868 Section 6.7.2 — parsed only so it can be refused/ignored."""
    raw: bytes = b""


@dataclass
class UnknownTlv:
    type: int = 0
    value: bytes = b""


@dataclass
class Ipv4RouteTlv:
    """RFC 7868 Section 6.8.5.1 IPv4 INTERNAL_TYPE (0x0102)."""
    prefix: str = "0.0.0.0"
    prefix_len: int = 0
    metric: VectorMetric = None  # type: ignore[assignment]
    next_hop: str = "0.0.0.0"

    @property
    def network(self) -> ipaddress.IPv4Network:
        return ipaddress.ip_network(f"{self.prefix}/{self.prefix_len}", strict=False)


@dataclass
class Ipv4ExternalTlv:
    """RFC 7868 Section 6.8.5.2 — decoded just far enough to be skipped safely."""
    raw: bytes = b""


Tlv = Union[ParameterTlv, SequenceTlv, SoftwareVersionTlv, MulticastSequenceTlv,
            PeerTerminationTlv, AuthenticationTlv, UnknownTlv, Ipv4RouteTlv, Ipv4ExternalTlv]


def _tlv(t: int, value: bytes) -> bytes:
    return struct.pack("!HH", t, 4 + len(value)) + value


def dest_len_bytes(prefix_len: int) -> int:
    """Section 6.8.4: ((bits - 1) / 8) + 1 octets, none for the default route."""
    return 0 if prefix_len == 0 else ((prefix_len - 1) // 8) + 1


def encode_tlv(tlv: Tlv) -> bytes:
    if isinstance(tlv, ParameterTlv):
        return _tlv(TLV_PARAMETER, bytes(tlv.k[:6]) + struct.pack("!H", tlv.hold_time))
    if isinstance(tlv, SequenceTlv):
        body = b"".join(b"\x04" + socket.inet_aton(a) for a in tlv.addresses)
        return _tlv(TLV_SEQUENCE, body)
    if isinstance(tlv, SoftwareVersionTlv):
        return _tlv(TLV_SOFTWARE_VERSION, bytes([tlv.vendor_major, tlv.vendor_minor,
                                                  tlv.eigrp_major, tlv.eigrp_minor]))
    if isinstance(tlv, MulticastSequenceTlv):
        return _tlv(TLV_MULTICAST_SEQUENCE, struct.pack("!I", tlv.sequence))
    if isinstance(tlv, PeerTerminationTlv):
        return _tlv(TLV_PEER_TERMINATION, tlv.raw)
    if isinstance(tlv, AuthenticationTlv):
        return _tlv(TLV_AUTHENTICATION, tlv.raw)
    if isinstance(tlv, Ipv4RouteTlv):
        n = dest_len_bytes(tlv.prefix_len)
        addr = socket.inet_aton(tlv.prefix)[:n]
        body = socket.inet_aton(tlv.next_hop) + tlv.metric.pack() + bytes([tlv.prefix_len]) + addr
        return _tlv(TLV_IPV4_INTERNAL, body)
    if isinstance(tlv, Ipv4ExternalTlv):
        return _tlv(TLV_IPV4_EXTERNAL, tlv.raw)
    if isinstance(tlv, UnknownTlv):
        return _tlv(tlv.type, tlv.value)
    raise TypeError(f"cannot encode {tlv!r}")


def decode_tlvs(data: bytes) -> List[Tlv]:
    out: List[Tlv] = []
    off = 0
    while off < len(data):
        if len(data) - off < 4:
            raise PacketError("truncated TLV header")
        t, length = struct.unpack_from("!HH", data, off)
        if length < 4 or off + length > len(data):
            raise PacketError(f"bad TLV length {length} for type {t:#06x}")
        val = data[off + 4: off + length]
        off += length
        out.append(_decode_one(t, val))
    return out


def _decode_one(t: int, val: bytes) -> Tlv:
    if t == TLV_PARAMETER:
        if len(val) != 8:
            raise PacketError("PARAMETER_TYPE must be 12 octets")
        return ParameterTlv(k=tuple(val[:6]), hold_time=struct.unpack("!H", val[6:8])[0])
    if t == TLV_SEQUENCE:
        addrs, i = [], 0
        while i < len(val):
            alen = val[i]
            if alen != 4 or i + 1 + alen > len(val):
                # IPv6/other address families are not carried in this IPv4 speaker.
                if alen in (10, 16) and i + 1 + alen <= len(val):
                    i += 1 + alen
                    continue
                raise PacketError("bad SEQUENCE_TYPE address")
            addrs.append(socket.inet_ntoa(val[i + 1:i + 5]))
            i += 1 + alen
        return SequenceTlv(addrs)
    if t == TLV_SOFTWARE_VERSION:
        if len(val) != 4:
            raise PacketError("SOFTWARE_VERSION_TYPE must be 8 octets")
        return SoftwareVersionTlv(*val)
    if t == TLV_MULTICAST_SEQUENCE:
        if len(val) != 4:
            raise PacketError("MULTICAST_SEQUENCE_TYPE must be 8 octets")
        return MulticastSequenceTlv(struct.unpack("!I", val)[0])
    if t == TLV_PEER_TERMINATION:
        return PeerTerminationTlv(bytes(val))
    if t == TLV_AUTHENTICATION:
        return AuthenticationTlv(bytes(val))
    if t == TLV_IPV4_INTERNAL:
        if len(val) < 4 + METRIC_LEN + 1:
            raise PacketError("IPv4 INTERNAL_TYPE too short")
        nh = socket.inet_ntoa(val[:4])
        metric = VectorMetric.unpack(val[4:4 + METRIC_LEN])
        plen = val[4 + METRIC_LEN]
        if plen > 32:
            raise PacketError("IPv4 prefix length > 32")
        n = dest_len_bytes(plen)
        rest = val[5 + METRIC_LEN:]
        if len(rest) != n:
            raise PacketError("IPv4 destination length mismatch")
        prefix = socket.inet_ntoa((bytes(rest) + b"\x00" * 4)[:4])
        net = ipaddress.ip_network(f"{prefix}/{plen}", strict=False)
        return Ipv4RouteTlv(str(net.network_address), plen, metric, nh)
    if t == TLV_IPV4_EXTERNAL:
        return Ipv4ExternalTlv(bytes(val))
    return UnknownTlv(t, bytes(val))  # Section 6.6: unrecognised TLVs are skipped


# --------------------------------------------------------------------------- packet

_HDR = struct.Struct("!BBHIIIHH")
HEADER_LEN = _HDR.size  # 20


@dataclass
class Packet:
    opcode: int
    flags: int = 0
    seq: int = 0
    ack: int = 0
    asn: int = 0
    vrid: int = VRID_UNICAST
    tlvs: List[Tlv] = field(default_factory=list)

    @property
    def is_ack(self) -> bool:
        """Section 6.5: a HELLO with non-zero ACK number is an ACK packet."""
        return self.opcode == OPC_HELLO and self.ack != 0

    def route_tlvs(self) -> List[Ipv4RouteTlv]:
        return [t for t in self.tlvs if isinstance(t, Ipv4RouteTlv)]

    def find(self, cls):
        for t in self.tlvs:
            if isinstance(t, cls):
                return t
        return None


def encode_packet(pkt: Packet) -> bytes:
    body = b"".join(encode_tlv(t) for t in pkt.tlvs)
    raw = _HDR.pack(HEADER_VERSION, pkt.opcode, 0, pkt.flags, pkt.seq, pkt.ack,
                    pkt.vrid, pkt.asn) + body
    ck = checksum(raw)
    return raw[:2] + struct.pack("!H", ck) + raw[4:]


def decode_packet(data: bytes) -> Packet:
    if len(data) < HEADER_LEN:
        raise PacketError("short EIGRP header")
    ver, opc, ck, flags, seq, ack, vrid, asn = _HDR.unpack_from(data)
    if ver != HEADER_VERSION:
        raise PacketError(f"unsupported header version {ver}")
    zeroed = data[:2] + b"\x00\x00" + data[4:]
    if checksum(zeroed) != ck:
        raise PacketError("bad checksum")
    return Packet(opc, flags, seq, ack, asn, vrid, decode_tlvs(data[HEADER_LEN:]))


def strip_ip_header(data: bytes) -> tuple[str, str, bytes]:
    """Return ``(src, dst, payload)`` from a raw IPv4 datagram of protocol 88."""
    if len(data) < 20 or data[0] >> 4 != 4:
        raise PacketError("not IPv4")
    ihl = (data[0] & 0x0F) * 4
    if ihl < 20 or len(data) < ihl or data[9] != IP_PROTO_EIGRP:
        raise PacketError("not an EIGRP datagram")
    total = struct.unpack("!H", data[2:4])[0]
    end = min(total, len(data)) if total >= ihl else len(data)
    return socket.inet_ntoa(data[12:16]), socket.inet_ntoa(data[16:20]), data[ihl:end]
