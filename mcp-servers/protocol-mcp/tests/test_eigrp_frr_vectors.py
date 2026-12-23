"""Regression vectors captured on the wire from FRR 10.2.1 eigrpd (Docker bridge,
AS 100, 10.77.0.10 -> 10.77.0.20).  They pin the codec to a real implementation's bytes."""
from eigrp.constants import *
from eigrp.packets import (SoftwareVersionTlv, ParameterTlv, checksum, decode_packet,
                           encode_packet)

FRR_HELLO = bytes.fromhex(
    "0205f06a000000000000000000000000000000640001000c010001000000000f000400080a020102")
FRR_INIT_UPDATE = bytes.fromhex("0201fd9800000001000000010000000000000064")
FRR_ROUTE_UPDATE = bytes.fromhex(
    "02016c33000000080000000200000000000000640102001d0000000000000a000000640000000100ff0100"
    "0020cb007101")


def test_frr_hello_decodes_and_reencodes_identically():
    p = decode_packet(FRR_HELLO)
    assert (p.opcode, p.flags, p.seq, p.ack, p.asn, p.vrid) == (OPC_HELLO, 0, 0, 0, 100, 0)
    assert p.find(ParameterTlv).k == DEFAULT_K and p.find(ParameterTlv).hold_time == 15
    sw = p.find(SoftwareVersionTlv)
    assert (sw.vendor_major, sw.vendor_minor, sw.eigrp_major, sw.eigrp_minor) == (10, 2, 1, 2)
    assert encode_packet(p) == FRR_HELLO     # our checksum matches FRR's byte for byte


def test_frr_init_update_is_null_update_with_init_flag():
    p = decode_packet(FRR_INIT_UPDATE)
    assert p.opcode == OPC_UPDATE and p.flags == FLAG_INIT and p.seq == 1 and p.tlvs == []
    assert encode_packet(p) == FRR_INIT_UPDATE


def test_frr_route_update_carries_eot_flag_and_metric():
    p = decode_packet(FRR_ROUTE_UPDATE)
    assert p.flags == FLAG_EOT and p.seq == 2            # RFC 7868 Section 6.5: EOT = 0x08
    (r,) = p.route_tlvs()
    assert (r.prefix, r.prefix_len, r.next_hop) == ("203.0.113.1", 32, "0.0.0.0")
    m = r.metric
    assert (m.delay, m.bandwidth, m.hop_count, m.reliability, m.load) == (2560, 25600, 0, 255, 1)
    assert checksum(FRR_ROUTE_UPDATE) == 0
    assert encode_packet(p) == FRR_ROUTE_UPDATE
