"""LLDP speaker: PDU round trip, neighbour learning, TTL ageing, shutdown PDU. No sockets."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lldp.pdu import build_frame, build_lldpdu, parse_frame, parse_lldpdu  # noqa: E402
from lldp.speaker import LldpSpeaker  # noqa: E402

MAC_A, MAC_B = bytes.fromhex("5254dd85dbf0"), bytes.fromhex("aabbccddeeff")


class FakeTr:
    ifname, mac = "eth1", MAC_A

    def __init__(self):
        self.sent = []

    def send(self, pdu):
        self.sent.append(pdu)

    def fileno(self):
        return 0

    def close(self):
        pass


def test_pdu_round_trip():
    d = parse_lldpdu(build_lldpdu(MAC_B, "eth0", 90, "frr-lab", "FRR", capabilities=("router", "station"), mgmt_ipv4="172.31.254.3"))
    assert d["chassis_id"] == "aa:bb:cc:dd:ee:ff" and d["port_id"] == "eth0" and d["ttl"] == 90
    assert d["sys_name"] == "frr-lab" and d["mgmt"] == "172.31.254.3" and set(d["capabilities"]) == {"router", "station"}


def test_frame_round_trip_and_vlan_tag():
    pdu = build_lldpdu(MAC_B, "p1")
    assert parse_frame(build_frame(MAC_B, pdu))[0] == MAC_B
    f = build_frame(MAC_B, pdu)
    tagged = f[:12] + bytes.fromhex("81000fa0") + f[12:]
    assert parse_frame(tagged)[1].startswith(pdu[:4])
    assert parse_frame(b"\x00" * 20) is None


def test_malformed_is_rejected():
    assert parse_lldpdu(b"\x02\x07\x04") is None       # truncated TLV
    assert parse_lldpdu(b"\x00\x00") is None            # no mandatory TLVs


def test_neighbour_learning_ageing_and_shutdown():
    now = [100.0]
    sp = LldpSpeaker(FakeTr(), "eth1", clock=lambda: now[0])
    sp.handle(MAC_B, build_lldpdu(MAC_B, "Ap1/0/1", 120, "cat9300"))
    n = sp.neighbors()
    assert len(n) == 1 and n[0]["sys_name"] == "cat9300" and n[0]["remaining_s"] == 120
    now[0] += 60
    assert sp.neighbors()[0]["age_s"] == 60
    now[0] += 61
    assert sp.neighbors() == []                          # aged out
    sp.handle(MAC_B, build_lldpdu(MAC_B, "Ap1/0/1", 120, "cat9300"))
    sp.handle(MAC_B, build_lldpdu(MAC_B, "Ap1/0/1", 0))   # shutdown PDU removes it
    assert sp.neighbors() == [] and sp.rx_frames == 3


def test_transmit_and_counters():
    tr = FakeTr()
    sp = LldpSpeaker(tr, "eth1", mgmt_ipv4="172.31.254.2")
    sp.transmit()
    d = parse_lldpdu(tr.sent[0])
    assert d["chassis_id"] == "52:54:dd:85:db:f0" and d["port_id"] == "eth1" and d["mgmt"] == "172.31.254.2"
    assert sp.summary()["tx_frames"] == 1
