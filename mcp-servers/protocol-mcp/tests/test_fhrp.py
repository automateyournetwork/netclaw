"""HSRP v1/v2 and VRRPv3: packet round trips, checksums, election and timer behaviour on a fake clock. No sockets."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest  # noqa: E402
from fhrp import hsrp, vrrp  # noqa: E402


class Clock:
    t = 100.0

    def __call__(self):
        return self.t


def hgroup(clk, **kw):
    out = []
    g = hsrp.HsrpGroup(1, "10.0.0.254", "10.0.0.2", send=out.append, now=clk, **kw)
    return g, out


def test_hsrp_v2_round_trip_and_mac():
    p = hsrp.parse(hsrp.build_v2(hsrp.HELLO, 5, 3000, 10000, 110, 7, "10.0.0.254", bytes(6)))
    assert (p["version"], p["state"], p["priority"], p["group"], p["vip"], p["hello_s"], p["hold_s"]) == (2, "active", 110, 7, "10.0.0.254", 3.0, 10.0)
    assert hsrp.virtual_mac(2, 7) == "00:00:0c:9f:f0:07" and hsrp.virtual_mac(1, 7) == "00:00:0c:07:ac:07"


def test_hsrp_v1_round_trip_and_garbage():
    p = hsrp.parse(hsrp.build_v1(hsrp.HELLO, 4, 3, 10, 100, 1, "10.0.0.254"))
    assert (p["version"], p["state"], p["auth"], p["vip"]) == (1, "standby", "cisco", "10.0.0.254")
    assert hsrp.parse(b"\x00" * 5) is None and hsrp.parse(b"\x09\x00") is None


def test_hsrp_learns_vip_then_follows_active():
    c = Clock()
    g, _ = hgroup(c)
    g.vip = None
    g.start()
    assert g.state == "learn"
    g.handle("10.0.0.1", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 110, 1, "10.0.0.254", bytes(6))))
    assert g.state == "listen" and g.vip == "10.0.0.254" and g.learned_vip
    g.handle("10.0.0.1", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 110, 1, "10.0.0.254", bytes(6))))
    assert g.active == {"ip": "10.0.0.1", "priority": 110}


def test_hsrp_becomes_standby_then_active_when_active_dies():
    c = Clock()
    g, out = hgroup(c)
    g.start()
    hello = hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 110, 1, "10.0.0.254", bytes(6)))
    for _ in range(4):                       # keep the active alive for 12 s while we listen
        g.handle("10.0.0.1", hello)
        c.t += 3
        g.tick()
    assert g.state == "speak"
    c.t += 10.5
    g.handle("10.0.0.1", hello)              # still alive, we become the standby when the standby timer fires
    g.tick()
    assert g.state == "standby"
    c.t += 11                                # active goes quiet past the hold time
    g.tick()
    assert g.state == "active" and g.active["ip"] == "10.0.0.2"
    assert out, "an Active router must be sending hellos"
    assert hsrp.parse(out[-1])["state"] == "active"


def test_hsrp_preempt_sends_coup_and_active_yields():
    c = Clock()
    g, out = hgroup(c, priority=200, preempt=True)
    g.start()
    g.state = "standby"
    g.handle("10.0.0.1", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 100, 1, "10.0.0.254", bytes(6))))
    assert g.state == "active" and hsrp.parse(out[0])["op"] == hsrp.COUP
    # and the mirror: an Active router that hears a coup from a better router resigns
    g2, out2 = hgroup(c, priority=50)
    g2.start()
    g2._become_active("test")
    g2.handle("10.0.0.9", hsrp.parse(hsrp.build_v2(hsrp.COUP, 3, 3000, 10000, 150, 1, "10.0.0.254", bytes(6))))
    assert g2.state == "speak" and any(hsrp.parse(b)["op"] == hsrp.RESIGN for b in out2)


def test_hsrp_equal_priority_higher_ip_wins_and_no_preempt_by_default():
    c = Clock()
    g, out = hgroup(c, priority=100)
    g.start()
    g.state = "standby"
    g.handle("10.0.0.1", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 90, 1, "10.0.0.254", bytes(6))))
    assert g.state == "standby", "without preempt a better standby must not take over a live active"
    g2, _ = hgroup(c, priority=100)
    g2.start()
    g2._become_active("t")
    g2.handle("10.0.0.99", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 100, 1, "10.0.0.254", bytes(6))))
    assert g2.state == "speak", "equal priority: higher IP (10.0.0.99) outranks 10.0.0.2"


def test_hsrp_ignores_other_groups_and_self():
    c = Clock()
    g, _ = hgroup(c)
    g.start()
    g.handle("10.0.0.1", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 110, 9, "10.0.0.254", bytes(6))))
    g.handle("10.0.0.2", hsrp.parse(hsrp.build_v2(0, 5, 3000, 10000, 110, 1, "10.0.0.254", bytes(6))))
    assert g.active is None and g.rx == 0


def test_vrrp_round_trip_checksum_and_corruption():
    b = vrrp.build("10.0.0.1", 5, 120, 100, ["10.0.0.253"])
    a = vrrp.parse("10.0.0.1", b)
    assert a == {"legacy_checksum": False, "vrid": 5, "priority": 120, "adver_cs": 100, "vips": ["10.0.0.253"]}
    assert vrrp.parse("10.0.0.1", b[:5] + b"\xff" + b[6:]) is None
    assert vrrp.parse("10.0.0.9", b) is None, "pseudo-header covers the source address"
    assert vrrp.virtual_mac(5) == "00:00:5e:00:01:05"


def test_vrrp_rejects_owner_and_bad_vrid():
    for kw in ({"priority": 255}, {"priority": 0}):
        with pytest.raises(ValueError):
            vrrp.VrrpRouter(1, ["10.0.0.253"], "10.0.0.2", now=Clock(), **kw)
    with pytest.raises(ValueError):
        vrrp.VrrpRouter(0, ["10.0.0.253"], "10.0.0.2", now=Clock())


def vr(c, **kw):
    out = []
    return vrrp.VrrpRouter(1, ["10.0.0.253"], "10.0.0.2", send=out.append, now=c, **kw), out


def adv(prio, src="10.0.0.1", cs=100):
    return vrrp.parse(src, vrrp.build(src, 1, prio, cs, ["10.0.0.253"]))


def test_vrrp_backup_follows_master_then_takes_over_on_timeout():
    c = Clock()
    r, out = vr(c, priority=50)
    r.start()
    assert r.state == "backup"
    for _ in range(5):
        c.t += 1
        r.handle("10.0.0.1", 255, adv(120))
        r.tick()
    assert r.state == "backup" and r.master["ip"] == "10.0.0.1"
    c.t += 3.2                                   # 3 x adver + skew = 3.0 + (206/256) = 3.80
    r.tick()
    assert r.state == "backup"
    c.t += 1
    r.tick()
    assert r.state == "master" and vrrp.parse("10.0.0.2", out[-1], "224.0.0.18")["priority"] == 50


def test_vrrp_priority_zero_makes_backup_take_over_within_skew():
    c = Clock()
    r, _ = vr(c, priority=50)
    r.start()
    r.handle("10.0.0.1", 255, adv(0))
    c.t += 0.9
    r.tick()
    assert r.state == "master"


def test_vrrp_master_yields_to_higher_priority_and_ties_by_ip():
    c = Clock()
    r, _ = vr(c, priority=100)
    r.start()
    r._become_master("t")
    r.handle("10.0.0.1", 255, adv(100))          # equal priority, lower IP: we keep master
    assert r.state == "master"
    r.handle("10.0.0.9", 255, adv(100, "10.0.0.9"))
    assert r.state == "backup" and r.master["ip"] == "10.0.0.9"
    r2, _ = vr(c, priority=100)
    r2.start()
    r2._become_master("t")
    r2.handle("10.0.0.1", 255, adv(150))
    assert r2.state == "backup"


def test_vrrp_preempt_ignores_lower_priority_master():
    c = Clock()
    r, _ = vr(c, priority=150, preempt=True)
    r.start()
    c.t += 2
    r.handle("10.0.0.1", 255, adv(100))
    c.t += 2.1
    r.tick()
    assert r.state == "master"
    r2, _ = vr(c, priority=50, preempt=False)
    r2.start()
    c.t += 2
    r2.handle("10.0.0.1", 255, adv(10))
    c.t += 2
    r2.tick()
    assert r2.state == "backup", "no preempt: a live lower-priority master is accepted"


def test_vrrp_drops_bad_ttl_and_mismatched_addresses():
    c = Clock()
    r, _ = vr(c)
    r.start()
    r.handle("10.0.0.1", 64, adv(120))
    r.handle("10.0.0.1", 255, vrrp.parse("10.0.0.1", vrrp.build("10.0.0.1", 1, 120, 100, ["10.9.9.9"])))
    assert r.rx == 0 and r.rx_bad == 2 and r.master is None


def test_vrrp_stop_sends_priority_zero():
    c = Clock()
    r, out = vr(c)
    r.start()
    r._become_master("t")
    r.stop()
    assert vrrp.parse("10.0.0.2", out[-1])["priority"] == 0 and r.state == "initialize"


# Captured live from a Catalyst 9300 (IOS XE 26.02) on 2026-12-28.
IOS_VRRP = bytes.fromhex("31026e010064b673ac1ffe04")
IOS_HSRP2 = bytes.fromhex("0128020006040001acf5e65de5f70000006e00000bb800002710ac1ffe060000000000000000000000000308636973636f000000")


def test_live_ios_vrrp_checksum_has_no_pseudo_header_and_is_accepted():
    a = vrrp.parse("172.31.254.1", IOS_VRRP)
    assert a["priority"] == 110 and a["vips"] == ["172.31.254.4"] and a["legacy_checksum"] is True
    assert vrrp.parse("172.31.254.1", vrrp.build("172.31.254.1", 2, 110, 100, ["172.31.254.4"], legacy=True)) == a
    assert vrrp.parse("172.31.254.1", vrrp.build("172.31.254.1", 2, 110, 100, ["172.31.254.4"]))["legacy_checksum"] is False
    assert vrrp.parse("172.31.254.1", IOS_VRRP[:5] + b"\xff" + IOS_VRRP[6:]) is None


def test_vrrp_auto_checksum_copies_the_masters_form():
    c = Clock()
    out = []
    r = vrrp.VrrpRouter(2, ["172.31.254.4"], "172.31.254.2", send=out.append, now=c, checksum_mode="auto")
    r.start()
    r.handle("172.31.254.1", 255, vrrp.parse("172.31.254.1", IOS_VRRP))
    r._become_master("t")
    assert vrrp.parse("172.31.254.2", out[-1])["legacy_checksum"] is True


def test_live_ios_hsrp2_active_is_wire_state_6_and_our_packets_carry_the_default_auth_tlv():
    p = hsrp.parse(IOS_HSRP2)
    assert (p["state"], p["priority"], p["group"], p["vip"], p["hold_s"]) == ("active", 110, 1, "172.31.254.6", 10.0)
    mine = hsrp.build_v2(hsrp.HELLO, 5, 3000, 10000, 50, 1, "172.31.254.6", bytes(6))
    assert mine[2 + 2] == 6 and mine.endswith(b"\x03\x08cisco\x00\x00\x00") and hsrp.parse(mine)["state"] == "active"
