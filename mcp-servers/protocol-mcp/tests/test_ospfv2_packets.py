"""OSPFv2 wire formats, checksums and LSA ordering (RFC 2328 A.3, A.4, 12.1.7, 13.1). No sockets."""
import pytest

from ospfv2.constants import *
from ospfv2.lsa import *
from ospfv2.packets import *


def _router_lsa(seq=INITIAL_SEQ, age=0):
    return build_router_lsa("1.1.1.1", seq, 0, [("2.2.2.2", "10.0.0.1", LINK_P2P, 10),
                                                  ("10.0.0.0", "255.255.255.252", LINK_STUB, 10)], age=age)


def test_fletcher_checksum_verifies_and_is_age_independent():
    l = _router_lsa()
    assert checksum_ok(l.encode())
    assert checksum_ok(l.encode(age=1234))              # age excluded from checksum (12.1.7)
    raw = bytearray(l.encode())
    raw[-1] ^= 0x01
    assert not checksum_ok(bytes(raw))


def test_checksum_field_position_is_header_offset_16():
    raw = _router_lsa().encode()
    assert int.from_bytes(raw[16:18], "big") == fletcher_checksum(raw)
    assert int.from_bytes(raw[18:20], "big") == len(raw)


@pytest.mark.parametrize("body", [
    Hello("255.255.255.0", 10, OPT_E, 0, 40, "10.0.0.2", "0.0.0.0", ["2.2.2.2", "3.3.3.3"]),
    DBD(1500, OPT_E, DBD_I | DBD_M | DBD_MS, 0x1234, []),
    LSR([(1, "1.1.1.1", "1.1.1.1"), (5, "9.9.9.0", "3.3.3.3")]),
    LSAck([_router_lsa().header]),
])
def test_packet_roundtrip(body):
    ptype = {Hello: PKT_HELLO, DBD: PKT_DBD, LSR: PKT_LSR, LSAck: PKT_LSACK}[type(body)]
    pkt = decode_packet(encode_packet(ptype, "1.1.1.1", "0.0.0.0", body))
    assert pkt.body == body and pkt.router_id == "1.1.1.1" and pkt.area_id == "0.0.0.0"


def test_lsu_roundtrip_and_bad_lsa_isolated():
    good = _router_lsa()
    bad = bytearray(_router_lsa(seq=INITIAL_SEQ + 1).encode())
    bad[-2] ^= 0x01
    raw = struct.pack("!I", 2) + good.encode() + bytes(bad)
    lsu = LSU.decode(raw)
    assert lsu.lsas[0].key == good.key and lsu.lsas[1] is None


def test_packet_checksum_version_length_and_trailing_bytes():
    p = encode_packet(PKT_HELLO, "1.1.1.1", "0.0.0.0", Hello("0.0.0.0", 10, OPT_E, 0, 40, "0.0.0.0", "0.0.0.0"))
    decode_packet(p + b"LLS-trailer")                   # bytes past the OSPF length are ignored
    with pytest.raises(PacketError):
        decode_packet(p[:-1] + bytes([p[-1] ^ 1]))
    with pytest.raises(PacketError):
        decode_packet(bytes([3]) + p[1:])
    with pytest.raises(PacketError):
        decode_packet(p[:10])
    with pytest.raises(PacketError):                    # authentication other than null
        q = bytearray(p); q[15] = 1
        decode_packet(bytes(q))


def test_lsa_instance_comparison_13_1():
    a = _router_lsa(seq=INITIAL_SEQ).header
    b = _router_lsa(seq=INITIAL_SEQ + 1).header
    assert compare_instances(b, a) > 0 and compare_instances(a, b) < 0
    assert compare_instances(a, a) == 0
    # sequence numbers are signed: 0x7fffffff is newer than 0x80000001
    assert compare_instances(a.copy(seq=0x7FFFFFFF), a) > 0
    assert compare_instances(a.copy(age=MAX_AGE), a) > 0            # MaxAge wins
    assert compare_instances(a.copy(age=10), a.copy(age=10 + MAX_AGE_DIFF + 1)) > 0   # younger wins
    assert compare_instances(a.copy(age=10), a.copy(age=10 + MAX_AGE_DIFF)) == 0
