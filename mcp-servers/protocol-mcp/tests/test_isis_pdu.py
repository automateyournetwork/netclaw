"""IS-IS PDU, TLV, checksum and framing tests (no privileges needed)."""
import random
import struct

import pytest

from isis import tlv as T
from isis.checksum import fletcher_generate, fletcher_verify
from isis.constants import *
from isis.pdu import (Csnp, Hello, Lsp, PDUError, Psnp, build_csnp, build_frame, build_lan_iih,
                      build_lsp, build_p2p_iih, build_psnp, parse_frame, parse_pdu, with_lifetime)

SYS = bytes.fromhex("000000000001")
LSPID = SYS + b"\x00\x00"


# ---- Fletcher (ISO 8473 Annex C) -----------------------------------------------
def test_fletcher_roundtrip_random():
    rnd = random.Random(1)
    for _ in range(300):
        n = rnd.randint(14, 300)
        buf = bytearray(rnd.randrange(256) for _ in range(n))
        off = rnd.randint(0, n - 2)
        buf[off:off + 2] = b"\x00\x00"
        buf[off:off + 2] = fletcher_generate(bytes(buf), off)
        assert fletcher_verify(bytes(buf))
        # all octets must be non-zero check octets (0 is encoded as 255)
        assert buf[off] != 0 and buf[off + 1] != 0


def test_fletcher_detects_corruption():
    buf = bytearray(b"\x00" * 30)
    buf[5:7] = b"\x00\x00"
    buf[5:7] = fletcher_generate(bytes(buf), 5)
    assert fletcher_verify(bytes(buf))
    buf[20] ^= 0x01
    assert not fletcher_verify(bytes(buf))


def test_fletcher_requires_zeroed_field():
    with pytest.raises(ValueError):
        fletcher_generate(b"\x01\x02\x03\x04", 1)


def test_fletcher_known_vector():
    # Worked example: C0=C1=0 after inserting X,Y into "abcde" + 2 check octets at offset 5
    data = b"abcde\x00\x00fg"
    ck = fletcher_generate(data, 5)
    assert fletcher_verify(data[:5] + ck + data[7:])


# ---- LSP ---------------------------------------------------------------------------
def test_lsp_checksum_and_lifetime_independence():
    raw = build_lsp(LSPID, 7, 1200, T.enc_hostname("r1"))
    p = parse_pdu(raw)
    assert isinstance(p, Lsp) and p.checksum_ok and p.seq == 7 and p.lsp_id == LSPID
    assert p.pdu_type == PDU_L2_LSP and p.remaining_lifetime == 1200
    # remaining lifetime is excluded from the checksum (ISO 10589 7.3.11)
    assert parse_pdu(with_lifetime(raw, 17)).checksum_ok
    bad = bytearray(raw)
    bad[-1] ^= 0xFF
    assert not parse_pdu(bytes(bad)).checksum_ok


def test_lsp_header_layout():
    raw = build_lsp(LSPID, 1, 1200, b"")
    assert raw[0] == 0x83 and raw[1] == 27 and raw[2] == 1 and raw[4] & 0x1F == 20
    assert struct.unpack("!H", raw[8:10])[0] == len(raw) == 27
    assert raw[12:20] == LSPID and raw[26] == 0x03


# ---- IIH ------------------------------------------------------------------------------
def test_lan_iih_roundtrip():
    tl = T.enc_areas([bytes.fromhex("490001")]) + T.enc_protocols([NLPID_IPV4]) \
        + T.enc_ipv4_addrs(["10.0.0.1"]) + T.enc_lan_neighbors([bytes(range(6))])
    raw = build_lan_iih(CIRCUIT_L2, SYS, 30, 64, SYS + b"\x01", tl)
    h = parse_pdu(raw)
    assert isinstance(h, Hello) and h.pdu_type == PDU_L2_LAN_IIH
    assert (h.source_id, h.holding_time, h.priority, h.lan_id) == (SYS, 30, 64, SYS + b"\x01")
    types = [t for t, _ in h.tlvs]
    assert types == [1, 129, 132, 6]


def test_p2p_iih_roundtrip_with_3way():
    tw = T.ThreeWay(THREEWAY_INIT, 5, bytes.fromhex("000000000002"), 9)
    raw = build_p2p_iih(CIRCUIT_L2, SYS, 30, 3, T.enc_3way(tw))
    h = parse_pdu(raw)
    assert h.pdu_type == PDU_P2P_IIH and h.local_circuit_id == 3
    (t, v), = h.tlvs
    assert t == TLV_P2P_3WAY and T.dec_3way(v) == tw


@pytest.mark.parametrize("v", [b"", b"\x01\x02", b"\x00" * 7, b"\x00" * 16])
def test_3way_bad_length(v):
    with pytest.raises(T.TLVError):
        T.dec_3way(v)


def test_3way_short_forms():
    assert T.dec_3way(b"\x02").state == THREEWAY_DOWN
    s = T.dec_3way(b"\x02\x00\x00\x00\x07")
    assert s.ext_circuit_id == 7 and s.neighbor_sysid is None


# ---- SNPs ------------------------------------------------------------------------------
def test_csnp_psnp_roundtrip():
    ents = [T.LspEntry(1100 - i, SYS + bytes((0, i)), i + 1, 0x1234 + i) for i in range(40)]
    c = parse_pdu(build_csnp(SYS + b"\x00", b"\x00" * 8, b"\xff" * 8, ents))
    assert isinstance(c, Csnp) and c.entries == ents and c.end_lsp_id == b"\xff" * 8
    p = parse_pdu(build_psnp(SYS + b"\x01", ents[:3]))
    assert isinstance(p, Psnp) and p.entries == ents[:3]


# ---- robustness ----------------------------------------------------------------------
def _samples():
    yield build_lsp(LSPID, 3, 1200, T.enc_hostname("abc") + T.enc_ext_is_reach([T.IsReach(SYS + b"\x01", 10)]))
    yield build_lan_iih(CIRCUIT_L2, SYS, 30, 0, SYS + b"\x01", T.enc_areas([b"\x49\x00\x01"]))
    yield build_p2p_iih(CIRCUIT_L2, SYS, 30, 1, T.enc_3way(T.ThreeWay(2, 1)))
    yield build_csnp(SYS + b"\x00", b"\x00" * 8, b"\xff" * 8, [T.LspEntry(1, LSPID, 1, 1)])
    yield build_psnp(SYS + b"\x01", [T.LspEntry(1, LSPID, 1, 1)])


def test_truncations_only_raise_pdu_error():
    for raw in _samples():
        for n in range(len(raw)):
            try:
                parse_pdu(raw[:n])
            except PDUError:
                pass


def test_random_mutations_never_crash():
    rnd = random.Random(7)
    for raw in _samples():
        for _ in range(300):
            b = bytearray(raw)
            for _ in range(rnd.randint(1, 4)):
                b[rnd.randrange(len(b))] = rnd.randrange(256)
            try:
                parse_pdu(bytes(b))
            except PDUError:
                pass


@pytest.mark.parametrize("idx,val", [(0, 0x82), (2, 2), (3, 8), (5, 2)])
def test_header_validation(idx, val):
    raw = bytearray(build_lsp(LSPID, 1, 1200, b""))
    raw[idx] = val
    with pytest.raises(PDUError):
        parse_pdu(bytes(raw))


def test_pdu_length_exceeding_buffer_rejected():
    raw = bytearray(build_lsp(LSPID, 1, 1200, b""))
    raw[8:10] = struct.pack("!H", 500)
    with pytest.raises(PDUError):
        parse_pdu(bytes(raw))


def test_tlv_overrun_rejected():
    with pytest.raises(T.TLVError):
        T.parse_tlvs(b"\x01\x05\x01")


# ---- TLVs ------------------------------------------------------------------------------------
def test_ext_ip_reach_roundtrip():
    items = [T.IpReach("10.255.0.2/32", 0), T.IpReach("192.168.4.0/22", 20), T.IpReach("0.0.0.0/0", 5)]
    out = []
    for t, v in T.parse_tlvs(T.enc_ext_ip_reach(items)):
        out += T.dec_ext_ip_reach(v)
    assert [(r.prefix, r.metric) for r in out] == [(i.prefix, i.metric) for i in items]


def test_ext_ip_reach_prefix_octets():
    (t, v), = T.parse_tlvs(T.enc_ext_ip_reach([T.IpReach("10.255.0.2/32", 0)]))
    assert v == b"\x00\x00\x00\x00\x20\x0a\xff\x00\x02"  # metric(4) ctrl=32 prefix(4)


def test_ext_is_reach_roundtrip_and_subtlvs():
    r = [T.IsReach(SYS + b"\x00", 10), T.IsReach(SYS + b"\x05", 0xFFFFFF)]
    (t, v), = T.parse_tlvs(T.enc_ext_is_reach(r))
    assert t == 22 and [(x.neighbor, x.metric) for x in T.dec_ext_is_reach(v)] == [(x.neighbor, x.metric) for x in r]
    # entry with 2 octets of sub-TLVs is skipped correctly
    v2 = SYS + b"\x00" + b"\x00\x00\x0a" + b"\x02\x03\x00" + SYS + b"\x01" + b"\x00\x00\x01\x00"
    assert [x.metric for x in T.dec_ext_is_reach(v2)] == [10, 1]


def test_tlv_split_over_255():
    t = T.enc_ext_ip_reach([T.IpReach(f"10.{i}.0.0/16", 1) for i in range(60)])
    assert all(x[0] == 135 and len(x[1]) <= 255 for x in T.parse_tlvs(t)) and len(T.parse_tlvs(t)) > 1


def test_ipv6_reach_decode():
    # RFC 5308 2: metric(4) flags prefixlen prefix
    v = struct.pack("!IBB", 10, 0x00, 64) + bytes.fromhex("20010db800010002")
    r, = T.dec_ipv6_reach(v)
    assert r.prefix == "2001:db8:1:2::/64" and r.metric == 10


def test_narrow_decoders():
    ip = bytes((10, 0x80, 0x80, 0x80)) + bytes((10, 1, 0, 0)) + bytes((255, 255, 0, 0))
    r, = T.dec_narrow_ip_reach(ip)
    assert r.prefix == "10.1.0.0/16" and r.metric == 10
    isn = b"\x00" + bytes((20, 0x80, 0x80, 0x80)) + SYS + b"\x03"
    n, = T.dec_narrow_is_reach(isn)
    assert n.neighbor == SYS + b"\x03" and n.metric == 20


def test_identifier_formatting():
    assert T.sysid_to_str(SYS) == "0000.0000.0001"
    assert T.sysid_from_str("0000.0000.0001") == SYS
    assert T.lspid_to_str(SYS + b"\x00\x00") == "0000.0000.0001.00-00"
    assert T.area_to_str(bytes.fromhex("490001")) == "49.0001"
    assert T.area_from_str("49.0001") == bytes.fromhex("490001")
    with pytest.raises(ValueError):
        T.sysid_from_str("0000.0001")


# ---- Ethernet / LLC -------------------------------------------------------------------------
def test_frame_roundtrip_and_padding():
    pdu = build_p2p_iih(CIRCUIT_L2, SYS, 30, 1, b"")
    fr = build_frame(MAC_ALL_L2_IS, bytes(range(6)), pdu)
    assert fr[0:6] == bytes.fromhex("0180c2000015") and fr[14:17] == b"\xfe\xfe\x03"
    assert struct.unpack("!H", fr[12:14])[0] == len(pdu) + 3
    assert parse_frame(fr + b"\x00" * 20) == (MAC_ALL_L2_IS, bytes(range(6)), pdu)  # NIC padding ignored


def test_parse_frame_rejects_non_isis():
    ethii = bytes(12) + b"\x08\x00" + bytes(50)
    assert parse_frame(ethii) is None
    assert parse_frame(bytes(12) + struct.pack("!H", 20) + b"\xaa\xaa\x03" + bytes(40)) is None
    assert parse_frame(b"\x00" * 10) is None
