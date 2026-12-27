"""LLDPDU encode/decode (IEEE 802.1AB). Pure functions, no I/O."""
import socket
import struct
from typing import Dict, List, Optional, Tuple

LLDP_MAC = bytes.fromhex("0180c200000e")
ETHERTYPE = 0x88CC
T_END, T_CHASSIS, T_PORT, T_TTL, T_PORT_DESC, T_SYS_NAME, T_SYS_DESC, T_SYS_CAPS, T_MGMT = range(9)
CHASSIS_MAC, PORT_IFNAME, PORT_MAC = 4, 5, 3
CAPS = {"other": 1, "repeater": 2, "bridge": 4, "wlan": 8, "router": 16, "telephone": 32, "docsis": 64, "station": 128}


def _tlv(t: int, value: bytes) -> bytes:
    if len(value) > 511:
        raise ValueError("TLV value too long")
    return struct.pack("!H", (t << 9) | len(value)) + value


def build_lldpdu(chassis_mac: bytes, port_id: str, ttl: int = 120, sys_name: str = "", sys_desc: str = "",
                 port_desc: str = "", capabilities=("station",), mgmt_ipv4: Optional[str] = None) -> bytes:
    caps = sum(CAPS[c] for c in capabilities)
    out = _tlv(T_CHASSIS, bytes([CHASSIS_MAC]) + chassis_mac)
    out += _tlv(T_PORT, bytes([PORT_IFNAME]) + port_id.encode())
    out += _tlv(T_TTL, struct.pack("!H", ttl))
    if port_desc:
        out += _tlv(T_PORT_DESC, port_desc.encode())
    if sys_name:
        out += _tlv(T_SYS_NAME, sys_name.encode())
    if sys_desc:
        out += _tlv(T_SYS_DESC, sys_desc.encode())
    out += _tlv(T_SYS_CAPS, struct.pack("!HH", caps, caps))
    if mgmt_ipv4:
        out += _tlv(T_MGMT, bytes([5, 1]) + socket.inet_aton(mgmt_ipv4) + bytes([1]) + struct.pack("!I", 0) + bytes([0]))
    return out + _tlv(T_END, b"")


def build_frame(src_mac: bytes, pdu: bytes) -> bytes:
    f = LLDP_MAC + src_mac + struct.pack("!H", ETHERTYPE) + pdu
    return f + b"\x00" * max(0, 60 - len(f))


def parse_frame(frame: bytes) -> Optional[Tuple[bytes, bytes]]:
    """(src_mac, lldpdu) for an LLDP frame (an 802.1Q tag is skipped), else None."""
    if len(frame) < 14:
        return None
    et, off = struct.unpack("!H", frame[12:14])[0], 14
    if et == 0x8100 and len(frame) >= 18:
        et, off = struct.unpack("!H", frame[16:18])[0], 18
    return (frame[6:12], frame[off:]) if et == ETHERTYPE else None


def _fmt_id(sub: int, v: bytes) -> str:
    if sub in (CHASSIS_MAC, PORT_MAC) and len(v) == 6:
        return ":".join(f"{b:02x}" for b in v)
    return v.decode(errors="replace")


def parse_lldpdu(pdu: bytes) -> Optional[Dict]:
    """Decode the TLVs. Returns None if the mandatory chassis/port/TTL TLVs are missing or the data is malformed."""
    i, d = 0, {"capabilities": [], "mgmt": None}
    seen = set()
    while i + 2 <= len(pdu):
        h = struct.unpack("!H", pdu[i:i + 2])[0]
        t, n = h >> 9, h & 0x1FF
        v = pdu[i + 2:i + 2 + n]
        if len(v) < n:
            return None
        i += 2 + n
        if t == T_END:
            break
        seen.add(t)
        if t == T_CHASSIS and n >= 2:
            d["chassis_subtype"], d["chassis_id"] = v[0], _fmt_id(v[0], v[1:])
        elif t == T_PORT and n >= 2:
            d["port_subtype"], d["port_id"] = v[0], _fmt_id(v[0], v[1:])
        elif t == T_TTL and n == 2:
            d["ttl"] = struct.unpack("!H", v)[0]
        elif t == T_PORT_DESC:
            d["port_desc"] = v.decode(errors="replace")
        elif t == T_SYS_NAME:
            d["sys_name"] = v.decode(errors="replace")
        elif t == T_SYS_DESC:
            d["sys_desc"] = v.decode(errors="replace")
        elif t == T_SYS_CAPS and n == 4:
            enabled = struct.unpack("!HH", v)[1]
            d["capabilities"] = [k for k, bit in CAPS.items() if enabled & bit]
        elif t == T_MGMT and n >= 6 and v[1] == 1 and v[0] >= 5:
            d["mgmt"] = socket.inet_ntoa(v[2:6])
    if not {T_CHASSIS, T_PORT, T_TTL} <= seen:
        return None
    return d
