"""IS-IS PDU build/parse (ISO 10589 §9, RFC 1195, RFC 5303).

Only what a Level-2 Ethernet neighbour needs: LAN IIH, P2P IIH, LSP, CSNP,
PSNP.  ``parse_pdu`` never trusts lengths: every length field is checked
against the buffer and malformed PDUs raise ``PDUError``.
"""

import struct
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .checksum import fletcher_generate, fletcher_verify
from .constants import *
from .tlv import (LspEntry, TLVError, dec_lsp_entries, parse_tlvs, enc_lsp_entries)


class PDUError(ValueError):
    pass


def _common(pdu_type: int, hdr_len: int) -> bytes:
    # ISO 10589 §9.5: IRPD, length indicator, version/protocol id ext, ID length,
    # R(3 bits)+PDU type(5), version, reserved, maximum area addresses.
    return bytes((IRPD, hdr_len, VERSION, 0, pdu_type & 0x1F, VERSION, 0, 0))


# --- dataclasses -------------------------------------------------------------------

@dataclass
class Hello:
    pdu_type: int
    circuit_type: int
    source_id: bytes
    holding_time: int
    priority: int = 0              # LAN only
    lan_id: bytes = b""            # LAN only (7 octets)
    local_circuit_id: int = 0      # P2P only
    tlvs: List[Tuple[int, bytes]] = field(default_factory=list)


@dataclass
class Lsp:
    pdu_type: int
    remaining_lifetime: int
    lsp_id: bytes
    seq: int
    checksum: int
    flags: int
    tlvs: List[Tuple[int, bytes]]
    raw: bytes = b""
    checksum_ok: bool = True


@dataclass
class Csnp:
    pdu_type: int
    source_id: bytes        # 7 octets (system id + circuit id)
    start_lsp_id: bytes
    end_lsp_id: bytes
    entries: List[LspEntry]


@dataclass
class Psnp:
    pdu_type: int
    source_id: bytes
    entries: List[LspEntry]


# --- builders ----------------------------------------------------------------------------

def build_lan_iih(circuit_type: int, source_id: bytes, holding_time: int, priority: int,
                  lan_id: bytes, tlv_bytes: bytes) -> bytes:
    """ISO 10589 §9.5 (L2 LAN IIH, type 16)."""
    length = LAN_IIH_FIXED + len(tlv_bytes)
    return (_common(PDU_L2_LAN_IIH, LAN_IIH_FIXED)
            + struct.pack("!B6sHHB", circuit_type, source_id, holding_time, length, priority & 0x7F)
            + lan_id + tlv_bytes)


def build_p2p_iih(circuit_type: int, source_id: bytes, holding_time: int,
                  local_circuit_id: int, tlv_bytes: bytes) -> bytes:
    """ISO 10589 §9.7 (point-to-point IIH, type 17)."""
    length = P2P_IIH_FIXED + len(tlv_bytes)
    return (_common(PDU_P2P_IIH, P2P_IIH_FIXED)
            + struct.pack("!B6sHHB", circuit_type, source_id, holding_time, length,
                          local_circuit_id & 0xFF) + tlv_bytes)


def build_lsp(lsp_id: bytes, seq: int, remaining_lifetime: int, tlv_bytes: bytes,
              flags: int = 0x03, pdu_type: int = PDU_L2_LSP) -> bytes:
    """ISO 10589 §9.8 with the Fletcher checksum (§7.3.11) filled in.

    ``flags`` default 0x03 = IS type Level 2 (P=0, ATT=0, OL=0).
    """
    length = LSP_FIXED + len(tlv_bytes)
    pdu = bytearray(_common(pdu_type, LSP_FIXED)
                    + struct.pack("!HH8sIHB", length, remaining_lifetime, lsp_id, seq, 0, flags)
                    + tlv_bytes)
    pdu[24:26] = fletcher_generate(bytes(pdu[12:]), 12)
    return bytes(pdu)


def with_lifetime(raw_lsp: bytes, lifetime: int) -> bytes:
    """Patch Remaining Lifetime (excluded from the checksum, ISO 10589 §7.3.11)."""
    return raw_lsp[:10] + struct.pack("!H", lifetime) + raw_lsp[12:]


def build_csnp(source_id: bytes, start: bytes, end: bytes, entries: List[LspEntry],
               pdu_type: int = PDU_L2_CSNP) -> bytes:
    tlvs = enc_lsp_entries(entries)
    length = CSNP_FIXED + len(tlvs)
    return _common(pdu_type, CSNP_FIXED) + struct.pack("!H7s8s8s", length, source_id, start, end) + tlvs


def build_psnp(source_id: bytes, entries: List[LspEntry], pdu_type: int = PDU_L2_PSNP) -> bytes:
    tlvs = enc_lsp_entries(entries)
    length = PSNP_FIXED + len(tlvs)
    return _common(pdu_type, PSNP_FIXED) + struct.pack("!H7s", length, source_id) + tlvs


# --- parser ----------------------------------------------------------------------------------

def parse_pdu(data: bytes):
    """Parse one IS-IS PDU.  Returns Hello | Lsp | Csnp | Psnp."""
    if len(data) < HDR_LEN:
        raise PDUError("short PDU")
    irpd, hlen, ver, idlen, t, ver2, _res, maxarea = data[:8]
    if irpd != IRPD:
        raise PDUError(f"bad IRPD 0x{irpd:02x}")
    if ver != VERSION or ver2 != VERSION:
        raise PDUError("unsupported version")
    if idlen not in (0, ID_LEN):  # 0 means the default of 6 (ISO 10589 §9.5)
        raise PDUError(f"unsupported ID length {idlen}")
    t &= 0x1F
    try:
        if t in (PDU_L1_LAN_IIH, PDU_L2_LAN_IIH):
            return _parse_lan_iih(data, t, hlen)
        if t == PDU_P2P_IIH:
            return _parse_p2p_iih(data, hlen)
        if t in (PDU_L1_LSP, PDU_L2_LSP):
            return _parse_lsp(data, t, hlen)
        if t in (PDU_L1_CSNP, PDU_L2_CSNP):
            return _parse_csnp(data, t, hlen)
        if t in (PDU_L1_PSNP, PDU_L2_PSNP):
            return _parse_psnp(data, t, hlen)
    except (struct.error, TLVError) as exc:
        raise PDUError(str(exc)) from exc
    raise PDUError(f"unknown PDU type {t}")


def _check_len(data: bytes, hlen: int, fixed: int, plen: int) -> bytes:
    if hlen != fixed:
        raise PDUError(f"header length {hlen} != {fixed}")
    if plen < fixed or plen > len(data):
        raise PDUError(f"PDU length {plen} inconsistent with {len(data)} octets")
    return data[fixed:plen]


def _parse_lan_iih(data: bytes, t: int, hlen: int) -> Hello:
    if len(data) < LAN_IIH_FIXED:
        raise PDUError("short LAN IIH")
    ctype, src, hold, plen, prio = struct.unpack("!B6sHHB", data[8:20])
    lan_id = data[20:27]
    body = _check_len(data, hlen, LAN_IIH_FIXED, plen)
    return Hello(t, ctype & 0x03, src, hold, prio & 0x7F, lan_id, 0, parse_tlvs(body))


def _parse_p2p_iih(data: bytes, hlen: int) -> Hello:
    if len(data) < P2P_IIH_FIXED:
        raise PDUError("short P2P IIH")
    ctype, src, hold, plen, lcid = struct.unpack("!B6sHHB", data[8:20])
    body = _check_len(data, hlen, P2P_IIH_FIXED, plen)
    return Hello(PDU_P2P_IIH, ctype & 0x03, src, hold, 0, b"", lcid, parse_tlvs(body))


def _parse_lsp(data: bytes, t: int, hlen: int) -> Lsp:
    if len(data) < LSP_FIXED:
        raise PDUError("short LSP")
    plen, life, lid, seq, ck, flags = struct.unpack("!HH8sIHB", data[8:27])
    body = _check_len(data, hlen, LSP_FIXED, plen)
    raw = data[:plen]
    # A zero checksum is only legal with a zero sequence number (§7.3.15.1).
    ok = fletcher_verify(raw[12:]) if ck != 0 else False
    return Lsp(t, life, lid, seq, ck, flags, parse_tlvs(body), raw, ok)


def _entries(body: bytes) -> List[LspEntry]:
    out: List[LspEntry] = []
    for ty, val in parse_tlvs(body):
        if ty == TLV_LSP_ENTRIES:
            out.extend(dec_lsp_entries(val))
    return out


def _parse_csnp(data: bytes, t: int, hlen: int) -> Csnp:
    if len(data) < CSNP_FIXED:
        raise PDUError("short CSNP")
    plen, src, start, end = struct.unpack("!H7s8s8s", data[8:33])
    body = _check_len(data, hlen, CSNP_FIXED, plen)
    return Csnp(t, src, start, end, _entries(body))


def _parse_psnp(data: bytes, t: int, hlen: int) -> Psnp:
    if len(data) < PSNP_FIXED:
        raise PDUError("short PSNP")
    plen, src = struct.unpack("!H7s", data[8:17])
    body = _check_len(data, hlen, PSNP_FIXED, plen)
    return Psnp(t, src, _entries(body))


# --- Ethernet / LLC framing (ISO 10589 §8.4.8, IEEE 802.3 + 802.2) -----------------------------

def build_frame(dst_mac: bytes, src_mac: bytes, pdu: bytes) -> bytes:
    payload = LLC_HEADER + pdu
    return dst_mac + src_mac + struct.pack("!H", len(payload)) + payload


def parse_frame(frame: bytes) -> Optional[Tuple[bytes, bytes, bytes]]:
    """Return (dst, src, pdu) when ``frame`` is an LLC-0xFEFE IS-IS frame."""
    if len(frame) < 17:
        return None
    ln = struct.unpack("!H", frame[12:14])[0]
    if ln > 1500 or ln < 4 or 14 + ln > len(frame):
        return None  # Ethernet II frame, or truncated
    if frame[14:17] != LLC_HEADER:
        return None
    return frame[0:6], frame[6:12], frame[17:14 + ln]
