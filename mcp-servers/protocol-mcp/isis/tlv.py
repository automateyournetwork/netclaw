"""TLV encode/decode for the IS-IS TLVs this speaker needs.

References: ISO 10589 §9 (TLV framing), RFC 1195 §5, RFC 5305 §3/§4,
RFC 5308 §2/§3, RFC 5301 (hostname), RFC 5303 §3.1.
"""

import ipaddress
import struct
from dataclasses import dataclass
from typing import List, Optional, Tuple

from .constants import *


class TLVError(ValueError):
    pass


def parse_tlvs(data: bytes) -> List[Tuple[int, bytes]]:
    """Split a TLV region into (type, value) pairs (ISO 10589 §9: 1+1+n)."""
    out, i = [], 0
    while i < len(data):
        if i + 2 > len(data):
            raise TLVError("truncated TLV header")
        t, ln = data[i], data[i + 1]
        if i + 2 + ln > len(data):
            raise TLVError(f"TLV {t} length {ln} overruns PDU")
        out.append((t, data[i + 2:i + 2 + ln]))
        i += 2 + ln
    return out


def tlv(t: int, value: bytes) -> bytes:
    if len(value) > 255:
        raise TLVError("TLV value > 255")
    return bytes((t, len(value))) + value


def tlv_chunks(t: int, items: List[bytes], fixed: bool = True) -> bytes:
    """Pack whole items into as many TLVs of type ``t`` as needed."""
    out, cur = b"", b""
    for it in items:
        if len(cur) + len(it) > 255:
            out += tlv(t, cur)
            cur = b""
        cur += it
    if cur:
        out += tlv(t, cur)
    return out


# --- system / LAN identifiers ---------------------------------------------

def sysid_to_str(b: bytes) -> str:
    h = b.hex()
    return ".".join(h[i:i + 4] for i in range(0, len(h), 4))


def sysid_from_str(s: str) -> bytes:
    h = s.replace(".", "").replace(":", "").replace("-", "").lower()
    if len(h) != 12:
        raise ValueError(f"system id must be 6 octets: {s!r}")
    return bytes.fromhex(h)


def lspid_to_str(lspid: bytes, hostnames: Optional[dict] = None) -> str:
    base = sysid_to_str(lspid[:6])
    return f"{base}.{lspid[6]:02x}-{lspid[7]:02x}"


def area_to_str(a: bytes) -> str:
    h = a.hex()
    head, tail = h[:2], h[2:]
    return head + ("." + ".".join(tail[i:i + 4] for i in range(0, len(tail), 4)) if tail else "")


def area_from_str(s: str) -> bytes:
    h = s.replace(".", "").lower()
    if len(h) % 2 or not 2 <= len(h) <= 26:
        raise ValueError(f"bad area address {s!r}")
    return bytes.fromhex(h)


def mac_to_str(b: bytes) -> str:
    return ":".join(f"{x:02x}" for x in b)


# --- TLV 1 area addresses (ISO 10589 §9.5) ------------------------------------

def enc_areas(areas: List[bytes]) -> bytes:
    return tlv(TLV_AREA_ADDRESSES, b"".join(bytes((len(a),)) + a for a in areas))


def dec_areas(v: bytes) -> List[bytes]:
    out, i = [], 0
    while i < len(v):
        n = v[i]
        if n == 0 or n > 13 or i + 1 + n > len(v):
            raise TLVError("bad area address")
        out.append(v[i + 1:i + 1 + n])
        i += 1 + n
    return out


# --- TLV 129 protocols supported (RFC 1195 §5.1) ---------------------------

def enc_protocols(nlpids: List[int]) -> bytes:
    return tlv(TLV_PROTOCOLS_SUPPORTED, bytes(nlpids))


# --- TLV 132 / 232 interface addresses --------------------------------------

def enc_ipv4_addrs(addrs: List[str]) -> bytes:
    return tlv_chunks(TLV_IP_INTERFACE_ADDR,
                      [ipaddress.IPv4Address(a).packed for a in addrs])


def dec_ipv4_addrs(v: bytes) -> List[str]:
    if len(v) % 4:
        raise TLVError("bad TLV 132")
    return [str(ipaddress.IPv4Address(v[i:i + 4])) for i in range(0, len(v), 4)]


def dec_ipv6_addrs(v: bytes) -> List[str]:
    if len(v) % 16:
        raise TLVError("bad TLV 232")
    return [str(ipaddress.IPv6Address(v[i:i + 16])) for i in range(0, len(v), 16)]


# --- TLV 6 LAN neighbours (MACs) ----------------------------------------------

def enc_lan_neighbors(macs: List[bytes]) -> bytes:
    return tlv_chunks(TLV_IS_NEIGHBORS_LAN, list(macs))


def dec_lan_neighbors(v: bytes) -> List[bytes]:
    if len(v) % 6:
        raise TLVError("bad TLV 6")
    return [v[i:i + 6] for i in range(0, len(v), 6)]


# --- TLV 9 LSP entries (ISO 10589 §9.10) --------------------------------------

@dataclass
class LspEntry:
    lifetime: int
    lsp_id: bytes
    seq: int
    checksum: int

    def pack(self) -> bytes:
        return struct.pack("!H8sIH", self.lifetime, self.lsp_id, self.seq, self.checksum)


def enc_lsp_entries(entries: List[LspEntry]) -> bytes:
    out, cur = b"", b""
    for e in entries:
        if len(cur) + 16 > 240:  # 15 entries per TLV (ISO: multiple of 16)
            out += tlv(TLV_LSP_ENTRIES, cur)
            cur = b""
        cur += e.pack()
    if cur:
        out += tlv(TLV_LSP_ENTRIES, cur)
    return out


def dec_lsp_entries(v: bytes) -> List[LspEntry]:
    if len(v) % 16:
        raise TLVError("bad TLV 9")
    out = []
    for i in range(0, len(v), 16):
        lt, lid, seq, ck = struct.unpack("!H8sIH", v[i:i + 16])
        out.append(LspEntry(lt, lid, seq, ck))
    return out


# --- TLV 22 extended IS reachability (RFC 5305 §3) ----------------------------

@dataclass
class IsReach:
    neighbor: bytes   # 7 octets: system id + pseudonode id
    metric: int


def enc_ext_is_reach(items: List[IsReach]) -> bytes:
    recs = [n.neighbor + (n.metric & 0xFFFFFF).to_bytes(3, "big") + b"\x00" for n in items]
    return tlv_chunks(TLV_EXT_IS_REACH, recs)


def dec_ext_is_reach(v: bytes) -> List[IsReach]:
    out, i = [], 0
    while i < len(v):
        if i + 11 > len(v):
            raise TLVError("truncated TLV 22")
        nb = v[i:i + 7]
        metric = int.from_bytes(v[i + 7:i + 10], "big")
        sub = v[i + 10]
        if i + 11 + sub > len(v):
            raise TLVError("TLV 22 sub-TLVs overrun")
        out.append(IsReach(nb, metric))
        i += 11 + sub
    return out


def dec_narrow_is_reach(v: bytes) -> List[IsReach]:
    """TLV 2 (ISO 10589 §9.8): 1 virtual-flag octet then 11-octet entries."""
    out = []
    for i in range(1, len(v) - 10, 11):
        out.append(IsReach(v[i + 4:i + 11], v[i] & 0x3F))
    return out


# --- TLV 135 extended IPv4 reachability (RFC 5305 §4) ---------------------------

@dataclass
class IpReach:
    prefix: str        # CIDR text
    metric: int
    updown: bool = False
    external: bool = False


def _pfx_octets(plen: int) -> int:
    return (plen + 7) // 8


def enc_ext_ip_reach(items: List[IpReach]) -> bytes:
    recs = []
    for r in items:
        net = ipaddress.IPv4Network(r.prefix, strict=False)
        ctrl = net.prefixlen | (0x80 if r.updown else 0)
        recs.append(struct.pack("!IB", r.metric, ctrl)
                    + net.network_address.packed[:_pfx_octets(net.prefixlen)])
    return tlv_chunks(TLV_EXT_IP_REACH, recs)


def dec_ext_ip_reach(v: bytes) -> List[IpReach]:
    out, i = [], 0
    while i < len(v):
        if i + 5 > len(v):
            raise TLVError("truncated TLV 135")
        metric, ctrl = struct.unpack("!IB", v[i:i + 5])
        plen = ctrl & 0x3F
        if plen > 32:
            raise TLVError("bad prefix length in TLV 135")
        n = _pfx_octets(plen)
        raw = v[i + 5:i + 5 + n]
        if len(raw) < n:
            raise TLVError("truncated prefix in TLV 135")
        i += 5 + n
        if ctrl & 0x40:  # sub-TLVs present
            if i >= len(v):
                raise TLVError("missing sub-TLV length")
            i += 1 + v[i]
        net = ipaddress.IPv4Network((raw.ljust(4, b"\x00"), plen), strict=False)
        out.append(IpReach(str(net), metric, bool(ctrl & 0x80)))
    return out


def dec_narrow_ip_reach(v: bytes, external: bool = False) -> List[IpReach]:
    """TLV 128/130 (RFC 1195 §5.2): 12 octets: 4 metric octets, addr, mask."""
    out = []
    for i in range(0, len(v) - 11, 12):
        metric = v[i] & 0x3F
        addr, mask = v[i + 4:i + 8], v[i + 8:i + 12]
        try:
            net = ipaddress.IPv4Network((addr, str(ipaddress.IPv4Address(mask))), strict=False)
        except ValueError:
            continue
        out.append(IpReach(str(net), metric, False, external))
    return out


# --- TLV 236 IPv6 reachability (RFC 5308 §2) ----------------------------------

def dec_ipv6_reach(v: bytes) -> List[IpReach]:
    out, i = [], 0
    while i < len(v):
        if i + 6 > len(v):
            raise TLVError("truncated TLV 236")
        metric, flags, plen = struct.unpack("!IBB", v[i:i + 6])
        if plen > 128:
            raise TLVError("bad prefix length in TLV 236")
        n = _pfx_octets(plen)
        raw = v[i + 6:i + 6 + n]
        if len(raw) < n:
            raise TLVError("truncated prefix in TLV 236")
        i += 6 + n
        if flags & 0x20:  # S bit: sub-TLVs
            if i >= len(v):
                raise TLVError("missing sub-TLV length")
            i += 1 + v[i]
        net = ipaddress.IPv6Network((raw.ljust(16, b"\x00"), plen), strict=False)
        out.append(IpReach(str(net), metric, bool(flags & 0x80), bool(flags & 0x40)))
    return out


# --- misc ------------------------------------------------------------------------

def enc_hostname(name: str) -> bytes:
    return tlv(TLV_HOSTNAME, name.encode("ascii", "replace")[:255])


def enc_te_router_id(addr: str) -> bytes:
    return tlv(TLV_TE_ROUTER_ID, ipaddress.IPv4Address(addr).packed)


# --- TLV 240 point-to-point three-way adjacency (RFC 5303 §3.1) -----------------

@dataclass
class ThreeWay:
    state: int
    ext_circuit_id: int
    neighbor_sysid: Optional[bytes] = None
    neighbor_ext_circuit_id: Optional[int] = None


def enc_3way(tw: ThreeWay) -> bytes:
    v = bytes((tw.state,)) + struct.pack("!I", tw.ext_circuit_id)
    if tw.neighbor_sysid is not None:
        v += tw.neighbor_sysid + struct.pack("!I", tw.neighbor_ext_circuit_id or 0)
    return tlv(TLV_P2P_3WAY, v)


def dec_3way(v: bytes) -> ThreeWay:
    """Length is 1, 5, or 15 octets for ID length 6 (RFC 5303 §3.1: 1..17)."""
    if len(v) == 1:
        return ThreeWay(v[0], 0)
    if len(v) == 5:
        return ThreeWay(v[0], struct.unpack("!I", v[1:5])[0])
    if len(v) == 15:
        return ThreeWay(v[0], struct.unpack("!I", v[1:5])[0], v[5:11],
                        struct.unpack("!I", v[11:15])[0])
    raise TLVError(f"bad TLV 240 length {len(v)}")
