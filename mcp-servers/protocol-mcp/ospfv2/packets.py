"""
OSPFv2 packet formats - RFC 2328 Appendix A.3 (A.3.1 header, A.3.2 Hello,
A.3.3 Database Description, A.3.4 LSR, A.3.5 LSU, A.3.6 LSAck) and D.4.3
(checksum, null authentication).
"""

import struct
from dataclasses import dataclass, field
from typing import List, Tuple

from .constants import *
from .lsa import LSA, LSAHeader, b2ip, ip2b


class PacketError(ValueError):
    pass


def ip_checksum(data: bytes) -> int:
    """Standard 16-bit one's complement checksum (D.4.3 / RFC 1071)."""
    if len(data) % 2:
        data += b"\x00"
    s = 0
    for (w,) in struct.iter_unpack("!H", data):
        s += w
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return (~s) & 0xFFFF


@dataclass
class Hello:
    network_mask: str
    hello_interval: int
    options: int
    priority: int
    dead_interval: int
    dr: str
    bdr: str
    neighbors: List[str] = field(default_factory=list)

    def encode(self) -> bytes:
        out = struct.pack("!4sHBBI4s4s", ip2b(self.network_mask), self.hello_interval,
                          self.options, self.priority, self.dead_interval,
                          ip2b(self.dr), ip2b(self.bdr))
        return out + b"".join(ip2b(n) for n in self.neighbors)

    @classmethod
    def decode(cls, b: bytes) -> "Hello":
        if len(b) < 20:
            raise PacketError("short Hello")
        mask, hi, opt, pri, dead, dr, bdr = struct.unpack("!4sHBBI4s4s", b[:20])
        nbrs = [b2ip(b[i:i + 4]) for i in range(20, len(b) - 3, 4)]
        return cls(b2ip(mask), hi, opt, pri, dead, b2ip(dr), b2ip(bdr), nbrs)


@dataclass
class DBD:
    mtu: int
    options: int
    flags: int
    seq: int
    headers: List[LSAHeader] = field(default_factory=list)

    @property
    def init(self): return bool(self.flags & DBD_I)
    @property
    def more(self): return bool(self.flags & DBD_M)
    @property
    def master(self): return bool(self.flags & DBD_MS)

    def encode(self) -> bytes:
        return struct.pack("!HBBI", self.mtu, self.options, self.flags, self.seq) + \
            b"".join(h.encode() for h in self.headers)

    @classmethod
    def decode(cls, b: bytes) -> "DBD":
        if len(b) < 8 or (len(b) - 8) % LSAHeader.LEN:
            raise PacketError("bad DBD length")
        mtu, opt, fl, seq = struct.unpack("!HBBI", b[:8])
        hdrs = [LSAHeader.decode(b[i:i + 20]) for i in range(8, len(b), 20)]
        return cls(mtu, opt, fl, seq, hdrs)


@dataclass
class LSR:
    requests: List[Tuple[int, str, str]]

    def encode(self) -> bytes:
        return b"".join(struct.pack("!I4s4s", t, ip2b(i), ip2b(a)) for t, i, a in self.requests)

    @classmethod
    def decode(cls, b: bytes) -> "LSR":
        if len(b) % 12:
            raise PacketError("bad LSR length")
        return cls([(t, b2ip(i), b2ip(a)) for t, i, a in struct.iter_unpack("!I4s4s", b)])


@dataclass
class LSU:
    lsas: List[LSA]
    ages: List[int] = field(default_factory=list)   # optional per-LSA age override on encode

    def encode(self) -> bytes:
        out = struct.pack("!I", len(self.lsas))
        for i, l in enumerate(self.lsas):
            out += l.encode(self.ages[i] if i < len(self.ages) else None)
        return out

    @classmethod
    def decode(cls, b: bytes) -> "LSU":
        """Undecodable/bad-checksum LSAs are returned as ``None`` entries so the
        caller can discard them individually (13, step 1)."""
        if len(b) < 4:
            raise PacketError("short LSU")
        (n,) = struct.unpack("!I", b[:4])
        off, lsas = 4, []
        for _ in range(n):
            if len(b) - off < LSAHeader.LEN:
                break
            ln = struct.unpack("!H", b[off + 18:off + 20])[0]
            if ln < LSAHeader.LEN or off + ln > len(b):
                break
            try:
                lsa, used = LSA.decode(b[off:])
                lsas.append(lsa)
            except ValueError:
                lsas.append(None)
                used = ln
            off += used
        return cls(lsas)


@dataclass
class LSAck:
    headers: List[LSAHeader]

    def encode(self) -> bytes:
        return b"".join(h.encode() for h in self.headers)

    @classmethod
    def decode(cls, b: bytes) -> "LSAck":
        if len(b) % LSAHeader.LEN:
            raise PacketError("bad LSAck length")
        return cls([LSAHeader.decode(b[i:i + 20]) for i in range(0, len(b), 20)])


_BODIES = {PKT_HELLO: Hello, PKT_DBD: DBD, PKT_LSR: LSR, PKT_LSU: LSU, PKT_LSACK: LSAck}


@dataclass
class Packet:
    ptype: int
    router_id: str
    area_id: str
    auth_type: int
    body: object


def encode_packet(ptype: int, router_id: str, area_id: str, body) -> bytes:
    """A.3.1: header + body, length and checksum filled in, null auth."""
    payload = body.encode()
    hdr = struct.pack("!BBH4s4sHH8s", VERSION, ptype, 24 + len(payload), ip2b(router_id),
                      ip2b(area_id), 0, AUTH_NULL, b"\x00" * 8)
    pkt = hdr + payload
    ck = ip_checksum(pkt)
    return pkt[:12] + struct.pack("!H", ck) + pkt[14:]


def decode_packet(data: bytes) -> Packet:
    """Validates version, length and checksum (8.2).  Bytes beyond the OSPF
    length (e.g. link-local signalling data) are ignored.  Raises PacketError."""
    if len(data) < 24:
        raise PacketError("short packet")
    ver, ptype, length, rid, aid, ck, autype = struct.unpack("!BBH4s4sHH", data[:16])
    if ver != VERSION:
        raise PacketError("bad version %d" % ver)
    if length < 24 or length > len(data):
        raise PacketError("bad length")
    pkt = data[:length]
    # checksum excludes the 64-bit authentication field (D.4.3); null auth => zeros
    if autype != AUTH_NULL:
        raise PacketError("unsupported authentication type %d" % autype)
    if ip_checksum(pkt[:16] + b"\x00" * 8 + pkt[24:]) != 0:
        raise PacketError("bad checksum")
    cls = _BODIES.get(ptype)
    if cls is None:
        raise PacketError("unknown packet type %d" % ptype)
    return Packet(ptype, b2ip(rid), b2ip(aid), autype, cls.decode(pkt[24:]))
