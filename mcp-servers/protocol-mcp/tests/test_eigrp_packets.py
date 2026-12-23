"""EIGRP packet/TLV/metric codec — RFC 7868 Sections 5.6 and 6.  No privileges needed."""
import struct

import pytest

from eigrp.constants import *
from eigrp.metric import VectorMetric, composite, wire_bandwidth, wire_delay
from eigrp.packets import (Ipv4RouteTlv, MulticastSequenceTlv, Packet, PacketError,
                           ParameterTlv, SequenceTlv, SoftwareVersionTlv, UnknownTlv,
                           checksum, decode_packet, encode_packet, strip_ip_header)


def test_checksum_ones_complement_known_value():
    # Words 0x0001 + 0xF203 + 0xF4F5 + 0xF6F7 = 0x2DDF0 -> fold 0xDDF2 -> ~ = 0x220D
    assert checksum(bytes.fromhex("0001f203f4f5f6f7")) == 0x220D


def test_checksum_odd_length_padded():
    assert checksum(b"\x01") == checksum(b"\x01\x00") == 0xFEFF


def test_header_layout_and_roundtrip():
    pkt = Packet(OPC_UPDATE, flags=FLAG_INIT, seq=7, ack=3, asn=100)
    raw = encode_packet(pkt)
    assert len(raw) == 20
    ver, opc, ck, flags, seq, ack, vrid, asn = struct.unpack("!BBHIIIHH", raw)
    assert (ver, opc, flags, seq, ack, vrid, asn) == (2, 1, 1, 7, 3, 0, 100)
    # a correctly computed checksum makes the whole packet sum to 0xFFFF
    assert checksum(raw) == 0
    back = decode_packet(raw)
    assert (back.opcode, back.flags, back.seq, back.ack, back.asn) == (1, 1, 7, 3, 100)


def test_bad_checksum_and_version_discarded():
    raw = bytearray(encode_packet(Packet(OPC_HELLO, asn=1)))
    raw[8] ^= 0xFF
    with pytest.raises(PacketError):
        decode_packet(bytes(raw))
    raw = bytearray(encode_packet(Packet(OPC_HELLO, asn=1)))
    raw[0] = 3
    with pytest.raises(PacketError):
        decode_packet(bytes(raw))


def test_hello_parameter_tlv_encoding():
    raw = encode_packet(Packet(OPC_HELLO, asn=100, tlvs=[ParameterTlv((1, 0, 1, 0, 0, 0), 15)]))
    assert raw[20:] == bytes.fromhex("0001000c" "010001000000" "000f")
    p = decode_packet(raw).find(ParameterTlv)
    assert p.k == (1, 0, 1, 0, 0, 0) and p.hold_time == 15 and not p.goodbye


def test_goodbye_k_values():
    assert ParameterTlv((255, 255, 255, 255, 255, 0), 0).goodbye
    assert not ParameterTlv((1, 0, 1, 0, 0, 0), 15).goodbye


def test_software_version_and_multicast_sequence_tlvs():
    raw = encode_packet(Packet(OPC_HELLO, asn=1, tlvs=[SoftwareVersionTlv(15, 6, 2, 0),
                                                        MulticastSequenceTlv(9)]))
    p = decode_packet(raw)
    assert p.find(SoftwareVersionTlv).vendor_major == 15
    assert p.find(MulticastSequenceTlv).sequence == 9
    assert raw[20:24] == bytes.fromhex("00040008")


def test_sequence_tlv_lists_ipv4_addresses():
    p = decode_packet(encode_packet(Packet(OPC_HELLO, asn=1, tlvs=[SequenceTlv(["10.0.0.1", "10.0.0.2"])])))
    assert p.find(SequenceTlv).addresses == ["10.0.0.1", "10.0.0.2"]


@pytest.mark.parametrize("plen,expected_len", [(0, 0), (1, 1), (8, 1), (9, 2), (24, 3), (25, 4), (32, 4)])
def test_ipv4_internal_destination_length(plen, expected_len):
    """RFC 7868 Section 6.8.4: ((bits-1)/8)+1 destination octets."""
    vm = VectorMetric(wire_delay(5000), wire_bandwidth(8_000_000))
    raw = encode_packet(Packet(OPC_UPDATE, asn=1, tlvs=[Ipv4RouteTlv("192.168.255.255" if plen else "0.0.0.0", plen, vm)]))
    # TLV = type(2) len(2) nexthop(4) metric(16) plen(1) dest(n)
    assert struct.unpack("!HH", raw[20:24]) == (TLV_IPV4_INTERNAL, 4 + 4 + 16 + 1 + expected_len)
    r = decode_packet(raw).route_tlvs()[0]
    assert r.prefix_len == plen and r.metric == vm


def test_route_tlv_masks_host_bits_and_roundtrips():
    vm = VectorMetric(128000, 256, 1514, 0, 255, 1, 7, ROUTE_FLAG_CANDIDATE_DEFAULT)
    p = decode_packet(encode_packet(Packet(OPC_UPDATE, asn=1,
                                           tlvs=[Ipv4RouteTlv("10.1.2.0", 24, vm, "10.1.1.1")])))
    r = p.route_tlvs()[0]
    assert (r.prefix, r.prefix_len, r.next_hop) == ("10.1.2.0", 24, "10.1.1.1")
    assert r.metric.mtu == 1514 and r.metric.tag == 7 and r.metric.flags == 2


def test_vector_metric_wire_layout():
    vm = VectorMetric(delay=0x01020304, bandwidth=0x05060708, mtu=0x090A0B, hop_count=0x0C,
                      reliability=0x0D, load=0x0E, tag=0x0F, flags=0x10)
    assert vm.pack() == bytes(range(1, 17))
    assert VectorMetric.unpack(vm.pack()) == vm


def test_unknown_tlv_skipped_but_preserved():
    raw = encode_packet(Packet(OPC_UPDATE, asn=1, tlvs=[UnknownTlv(0x0999, b"\x01\x02")]))
    t = decode_packet(raw).tlvs[0]
    assert isinstance(t, UnknownTlv) and t.type == 0x0999 and t.value == b"\x01\x02"


def test_malformed_tlv_discards_whole_packet():
    good = encode_packet(Packet(OPC_HELLO, asn=1, tlvs=[ParameterTlv()]))
    body = good[20:-2]  # TLV claims 12 octets, only 10 present
    hdr = struct.pack("!BBHIIIHH", 2, OPC_HELLO, 0, 0, 0, 0, 0, 1)
    raw = hdr + body
    raw = raw[:2] + struct.pack("!H", checksum(raw)) + raw[4:]
    with pytest.raises(PacketError):
        decode_packet(raw)
    for bad_len in (0, 3):  # shorter than the TLV header itself
        hdr_tlv = struct.pack("!HH", 0x0001, bad_len)
        raw = hdr + hdr_tlv
        raw = raw[:2] + struct.pack("!H", checksum(raw)) + raw[4:]
        with pytest.raises(PacketError):
            decode_packet(raw)


def test_strip_ip_header():
    eigrp = encode_packet(Packet(OPC_HELLO, asn=1))
    ip = struct.pack("!BBHHHBBH4s4s", 0x45, 0xC0, 20 + len(eigrp), 0, 0, 2, 88, 0,
                     bytes([10, 0, 0, 1]), bytes([224, 0, 0, 10]))
    assert strip_ip_header(ip + eigrp) == ("10.0.0.1", "224.0.0.10", eigrp)
    with pytest.raises(PacketError):
        strip_ip_header(ip[:9] + b"\x06" + ip[10:] + eigrp)  # TCP, not EIGRP


# ---- metrics (Section 5.6.1)

def test_default_composite_is_256_times_bw_plus_delay():
    """metric = 256 * ((10^7/BWmin) + sum of delays) for default K-values."""
    # Section 5.6.1.1 Ethernet example: BW 10 Mb/s, delay 1 ms => 256*(1000+100)
    vm = VectorMetric(delay=wire_delay(1000), bandwidth=wire_bandwidth(10_000))
    assert composite(vm) == 256 * (1000 + 100) == 281600


def test_cisco_loopback_metric():
    vm = VectorMetric(delay=wire_delay(5000), bandwidth=wire_bandwidth(8_000_000))
    assert composite(vm) == 128256  # the value Cisco IOS shows for a connected loopback


def test_k_values_weight_terms():
    vm = VectorMetric(delay=1000, bandwidth=2000, load=1, reliability=255)
    assert composite(vm, (1, 0, 0, 0, 0, 0)) == 2000
    assert composite(vm, (0, 0, 1, 0, 0, 0)) == 1000
    assert composite(vm, (1, 1, 1, 0, 0, 0)) == 2000 + 1000 + 2000 // 255
    assert composite(vm, (1, 0, 1, 0, 1, 0)) == 3000 * 1 // (255 + 0)


def test_unreachable_is_infinite():
    vm = VectorMetric(DELAY_INFINITY, 256)
    assert vm.unreachable and composite(vm) == 0xFFFFFFFF


def test_through_link_accumulates():
    adv = VectorMetric(delay=wire_delay(5000), bandwidth=wire_bandwidth(8_000_000), mtu=1514)
    v = adv.through_link(wire_bandwidth(1_000_000), wire_delay(10), 1500)
    assert v.delay == wire_delay(5000) + wire_delay(10)
    assert v.bandwidth == wire_bandwidth(1_000_000)  # slower link wins (larger scaled value)
    assert v.mtu == 1500 and v.hop_count == 1
