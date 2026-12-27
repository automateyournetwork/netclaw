"""
OSPFv2 Link State Advertisements.

RFC 2328 Appendix A.4 (formats), 12.1.7 (checksum, Fletcher per RFC 905 Annex B),
12.4.1 (Router-LSA origination) and 13.1 (comparing LSA instances).
"""

import socket
import struct
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .constants import *


def ip2b(ip: str) -> bytes:
    return socket.inet_aton(ip)


def b2ip(b: bytes) -> str:
    return socket.inet_ntoa(b)


def ip2i(ip: str) -> int:
    return struct.unpack("!I", socket.inet_aton(ip))[0]


def i2ip(i: int) -> str:
    return socket.inet_ntoa(struct.pack("!I", i & 0xFFFFFFFF))


def prefix_to_mask(plen: int) -> str:
    return i2ip((0xFFFFFFFF << (32 - plen)) & 0xFFFFFFFF if plen else 0)


def mask_to_prefix(mask: str) -> int:
    return bin(ip2i(mask)).count("1")


def network_of(ip: str, mask: str) -> str:
    return i2ip(ip2i(ip) & ip2i(mask))


def fletcher_checksum(lsa: bytes) -> int:
    """12.1.7 / RFC 905 Annex B: Fletcher checksum over the LSA excluding the
    LS age field, with the checksum field (offset 16) treated as zero."""
    buf = bytearray(lsa[2:])
    off = 14  # checksum (header offset 16) inside the age-excluded region
    buf[off:off + 2] = b"\x00\x00"
    c0 = c1 = 0
    for byte in buf:
        c0 = (c0 + byte) % 255
        c1 = (c1 + c0) % 255
    x = ((len(buf) - off - 1) * c0 - c1) % 255
    if x == 0:
        x = 255
    y = 510 - c0 - x
    if y > 255:
        y -= 255
    return (x << 8) | y


def checksum_ok(lsa: bytes) -> bool:
    c0 = c1 = 0
    for byte in lsa[2:]:
        c0 = (c0 + byte) % 255
        c1 = (c1 + c0) % 255
    return c0 == 0 and c1 == 0


def signed_seq(seq: int) -> int:
    return seq - 0x100000000 if seq & 0x80000000 else seq


@dataclass
class LSAHeader:
    age: int
    options: int
    ls_type: int
    ls_id: str
    adv_router: str
    seq: int
    checksum: int
    length: int

    LEN = 20
    _FMT = "!HBB4s4sIHH"

    @property
    def key(self) -> Tuple[int, str, str]:
        return (self.ls_type, self.ls_id, self.adv_router)

    def encode(self) -> bytes:
        return struct.pack(self._FMT, self.age, self.options, self.ls_type,
                           ip2b(self.ls_id), ip2b(self.adv_router), self.seq,
                           self.checksum, self.length)

    @classmethod
    def decode(cls, data: bytes) -> "LSAHeader":
        if len(data) < cls.LEN:
            raise ValueError("short LSA header")
        age, opt, t, lid, adv, seq, ck, ln = struct.unpack(cls._FMT, data[:cls.LEN])
        return cls(age, opt, t, b2ip(lid), b2ip(adv), seq, ck, ln)

    def copy(self, **kw) -> "LSAHeader":
        d = dict(age=self.age, options=self.options, ls_type=self.ls_type,
                 ls_id=self.ls_id, adv_router=self.adv_router, seq=self.seq,
                 checksum=self.checksum, length=self.length)
        d.update(kw)
        return LSAHeader(**d)


def compare_instances(a: LSAHeader, b: LSAHeader) -> int:
    """13.1: >0 if ``a`` is more recent, <0 if ``b`` is, 0 if identical."""
    sa, sb = signed_seq(a.seq), signed_seq(b.seq)
    if sa != sb:
        return 1 if sa > sb else -1
    if a.checksum != b.checksum:
        return 1 if a.checksum > b.checksum else -1
    a_max, b_max = a.age >= MAX_AGE, b.age >= MAX_AGE
    if a_max != b_max:
        return 1 if a_max else -1
    if abs(a.age - b.age) > MAX_AGE_DIFF:
        return 1 if a.age < b.age else -1
    return 0


@dataclass
class LSA:
    header: LSAHeader
    body: bytes

    @property
    def key(self):
        return self.header.key

    def encode(self, age: Optional[int] = None) -> bytes:
        h = self.header if age is None else self.header.copy(age=min(age, MAX_AGE))
        return h.encode() + self.body

    @classmethod
    def decode(cls, data: bytes) -> Tuple["LSA", int]:
        """Decode one LSA from ``data``; returns (lsa, bytes consumed).
        Raises ValueError on length or checksum failure (13, step 1)."""
        h = LSAHeader.decode(data)
        if h.length < LSAHeader.LEN or h.length > len(data):
            raise ValueError("bad LSA length")
        raw = data[:h.length]
        if not checksum_ok(raw):
            raise ValueError("bad LSA checksum")
        return cls(h, raw[LSAHeader.LEN:]), h.length

    # ---- convenience views (A.4.2 - A.4.5) ----
    def router_links(self):
        """Returns (flags, [(link_id, link_data, type, metric)])."""
        flags = self.body[0]
        (n,) = struct.unpack("!H", self.body[2:4])
        links, off = [], 4
        for _ in range(n):
            lid, ldata, t, ntos, metric = struct.unpack("!4s4sBBH", self.body[off:off + 12])
            links.append((b2ip(lid), b2ip(ldata), t, metric))
            off += 12 + 4 * ntos
        return flags, links

    def network_info(self):
        """Returns (mask, [attached router ids])."""
        mask = b2ip(self.body[:4])
        return mask, [b2ip(self.body[i:i + 4]) for i in range(4, len(self.body) - 3, 4)]

    def summary_info(self):
        """Returns (mask, metric) for types 3/4."""
        return b2ip(self.body[:4]), struct.unpack("!I", b"\x00" + self.body[5:8])[0]

    def external_info(self):
        """Returns (mask, e2_bit, metric, forwarding_address, tag) for type 5/7."""
        mask = b2ip(self.body[:4])
        e2 = bool(self.body[4] & 0x80)
        metric = struct.unpack("!I", b"\x00" + self.body[5:8])[0]
        fwd = b2ip(self.body[8:12])
        (tag,) = struct.unpack("!I", self.body[12:16])
        return mask, e2, metric, fwd, tag


def finalize_lsa(header: LSAHeader, body: bytes) -> LSA:
    """Fill in length and Fletcher checksum."""
    h = header.copy(length=LSAHeader.LEN + len(body), checksum=0)
    raw = h.encode() + body
    return LSA(h.copy(checksum=fletcher_checksum(raw)), body)


def build_router_lsa_body(flags: int, links: List[Tuple[str, str, int, int]]) -> bytes:
    """A.4.2.  ``links`` = (link_id, link_data, type, metric); no TOS metrics."""
    out = struct.pack("!BBH", flags, 0, len(links))
    for lid, ldata, t, metric in links:
        out += struct.pack("!4s4sBBH", ip2b(lid), ip2b(ldata), t, 0, metric)
    return out


def build_router_lsa(router_id: str, seq: int, flags: int, links, age: int = 0,
                     options: int = OPT_E) -> LSA:
    hdr = LSAHeader(age, options, LS_ROUTER, router_id, router_id, seq, 0, 0)
    return finalize_lsa(hdr, build_router_lsa_body(flags, links))


def build_summary_or_external(ls_type: int, ls_id: str, adv: str, seq: int, mask: str,
                              metric: int, fwd: str = "0.0.0.0", e2: bool = True,
                              tag: int = 0, age: int = 0) -> LSA:
    """Helper used by tests (and never by the speaker itself)."""
    body = ip2b(mask)
    if ls_type == LS_AS_EXTERNAL:
        body += bytes([0x80 if e2 else 0]) + struct.pack("!I", metric)[1:] + ip2b(fwd) + struct.pack("!I", tag)
    else:
        body += b"\x00" + struct.pack("!I", metric)[1:]
    hdr = LSAHeader(age, OPT_E, ls_type, ls_id, adv, seq, 0, 0)
    return finalize_lsa(hdr, body)
