"""Network diagnostics (diag.py, ext_diag.py, the 'tdr' change action, bridge + routes). Fixtures and fakes only: no device, no network."""
import re, sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"))
import pytest
import diag, ext_diag, mcp_bridge, policy
from device import DeviceError
from policy import PolicyError, check_diag, check_tdr_cli, check_show
from change_engine import ChangeEngine
from conftest import FakeSwitch

SRC = Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"
SESS = {"id": "s1", "user": "ops", "role": "approver", "privilege": 15}
RO = {"id": "s2", "user": "viewer", "role": "read-only", "privilege": 3}

PING_OK = """ping 8.8.8.8 repeat 5 size 100 timeout 2
Type escape sequence to abort.
Sending 5, 100-byte ICMP Echos to 8.8.8.8, timeout is 2 seconds:
!!!!.
Success rate is 80 percent (4/5), round-trip min/avg/max = 1/2/4 ms
cat9300#"""
PING_DEAD = """Type escape sequence to abort.
Sending 5, 100-byte ICMP Echos to 10.9.9.9, timeout is 2 seconds:
.....
Success rate is 0 percent (0/5)
"""
PING_U = "Sending 5, 100-byte ICMP Echos to 10.9.9.9, timeout is 2 seconds:\nUUUUU\nSuccess rate is 0 percent (0/5)\n"
TRACE = """traceroute 8.8.8.8 numeric timeout 1 ttl 1 15
Type escape sequence to abort.
Tracing the route to 8.8.8.8
VRF info: (vrf in name/id, vrf out name/id)
  1 10.1.1.1 1 msec 1 msec 0 msec
  2 192.0.2.1 5 msec 4 msec 4 msec
    192.0.2.5 6 msec
  3 *  *  *
  4 *  *  *
cat9300#"""
TRACE_DONE = """Tracing the route to dns.google (8.8.8.8)
  1 10.1.1.1 1 msec 1 msec 0 msec
  2 8.8.8.8 9 msec 8 msec 9 msec
"""
TRACE_H = "Tracing the route to 10.5.5.5\n  1 10.1.1.1 1 msec !H  *\n"
TDR = """TDR test last run on: March 01 00:10:20

Interface Speed Local pair Pair length        Remote pair Pair status
--------- ----- ---------- ------------------ ----------- --------------------
Gi1/0/5   1000M Pair A     1    +/- 10 meters Pair A      Normal
                Pair B     1    +/- 10 meters Pair B      Normal
                Pair C     47   +/- 10 meters Pair C      Open
                Pair D     3    +/- 10 meters Pair D      Impedance Mismatch
"""
TDR_OK = TDR.replace("Open", "Normal").replace("Impedance Mismatch", "Normal")
TDR_SHORT = TDR.replace("Open", "Short")
TDR_NA = """Interface Speed Local pair Pair length        Remote pair Pair status
--------- ----- ---------- ------------------ ----------- --------------------
Gi1/0/6   auto  Pair A     N/A                N/A         N/A
                Pair B     N/A                N/A         N/A
"""
OPTICS = """GigabitEthernet1/1/1
transceiver is present
type is 10Gbase-SR

                                 High Alarm  High Warn  Low Warn   Low Alarm
              Temperature        Threshold   Threshold  Threshold  Threshold
Port          (Celsius)          (Celsius)   (Celsius)  (Celsius)  (Celsius)
------------  -----------------  ----------  ---------  ---------  ---------
Te1/1/1       33.5               75.0        70.0       0.0        -5.0

                              Optical   High Alarm  High Warn  Low Warn  Low Alarm
              Transmit        Tx Power  Threshold   Threshold  Threshold Threshold
Port          Power (dBm)     (dBm)     (dBm)       (dBm)      (dBm)     (dBm)
------------  --------------  --------  ----------  ---------  --------- ---------
Te1/1/1       -2.5            3.4       1.4         -7.3       -11.3

                              Optical   High Alarm  High Warn  Low Warn  Low Alarm
              Receive         Rx Power  Threshold   Threshold  Threshold Threshold
Port          Power (dBm)     (dBm)     (dBm)       (dBm)      (dBm)     (dBm)
------------  --------------  --------  ----------  ---------  --------- ---------
Te1/1/1       -15.8 -         3.4       1.4         -9.9       -13.9
Te1/1/2       -3.1            3.4       1.4         -9.9       -13.9
"""
OPTICS_SUMMARY = """Port        Temperature  Voltage  Current   Tx Power  Rx Power
            (Celsius)    (Volts)  (mA)      (dBm)     (dBm)
---------   -----------  -------  --------  --------  --------
Gi1/1/1     29.7         3.28     6.8       -2.6      -16.2
Gi1/1/2     30.1         3.28     6.9       -2.5      -5.0
"""
ERRORS = """Port        Align-Err     FCS-Err    Xmit-Err     Rcv-Err  UnderSize  OutDiscards
Gi1/0/1             0           0           0           0          0            0
Gi1/0/5             0         120           0         130          0            4

Port      Single-Col  Multi-Col   Late-Col  Excess-Col  Carri-Sen      Runts
Gi1/0/1            0          0          0           0          0          0
Gi1/0/5            0          0          2           0          0          3
"""
STATUS = """Port      Name               Status       Vlan       Duplex  Speed Type
Gi1/0/1   uplink to core     connected    trunk      a-full a-1000 10/100/1000BaseTX
Gi1/0/5   desk 5             connected    10         a-full a-1000 10/100/1000BaseTX
Gi1/0/6                      notconnect   1            auto   auto 10/100/1000BaseTX
Gi1/1/1                      connected    trunk      full    10G   SFP-10GBase-SR
Te1/1/2                      notconnect   1            auto   auto unknown
Ap1/0/1                      connected    routed     full   1000   App-Hosting Port
"""
ROUTE = """Routing entry for 10.0.0.0/24
  Known via "ospf 1", distance 110, metric 2, type intra area
  Last update from 10.1.1.2 on Vlan10, 00:01:00 ago
  Routing Descriptor Blocks:
  * 10.1.1.2, from 10.9.9.9, 00:01:00 ago, via Vlan10
      Route metric is 2, traffic share count is 1
"""
CEF = "10.0.0.0/24\n  nexthop 10.1.1.2 Vlan10\n"
ARP = "Protocol  Address          Age (min)  Hardware Addr   Type   Interface\nInternet  10.0.0.5                3  aabb.ccdd.eeff  ARPA   Vlan10\n"
MAC = "Vlan    Mac Address       Type        Ports\n----    -----------       --------    -----\n  10    aabb.ccdd.eeff    DYNAMIC     Gi1/0/5\n"


# ---------------------------------------------------------------- validators / policy
@pytest.mark.parametrize("bad", ["8.8.8.8; reload", "$(x)", "8.8.8.8\nreload", "`id`", "8.8.8.8 | include x", "8.8.8.8 > flash:x",
                                 "8.8.8.8 repeat 1000", "", "-8.8.8.8", "a b", "0.0.0.0", "224.0.0.1", "255.255.255.255", "999.1.1.1", "1.2.3",
                                 "::", "fe80::1%eth0", "host..name", "ho$t", "x" * 300, "Mgmt-vrf", "reload", "127.0.0.1", "ff02::1"])
def test_targets_with_injection_or_garbage_are_refused(bad):
    with pytest.raises(PolicyError):
        diag.valid_target(bad)
    with pytest.raises(PolicyError):
        diag.build_ping(bad)
    with pytest.raises(PolicyError):
        diag.build_trace(bad)


@pytest.mark.parametrize("good", ["8.8.8.8", "10.1.1.1", "2001:db8::1", "dns.google", "host-1.example.com", "example.com."])
def test_good_targets_build_policy_clean_commands(good):
    c, _ = diag.build_ping(good)
    assert check_diag(c) == c
    c2, _ = diag.build_trace(good, "BLUE")
    assert check_diag(c2) == c2


def test_command_shapes():
    c, v = diag.build_ping("8.8.8.8", "BLUE", 3, 64)
    assert c == "ping vrf BLUE 8.8.8.8 repeat 3 size 64 timeout 2" and v["wait"] <= diag.WAIT_CAP_S
    assert diag.build_ping("2001:db8::1")[0] == "ping ipv6 2001:db8::1 repeat 5 size 100 timeout 2"
    assert diag.build_trace("8.8.8.8")[0] == "traceroute 8.8.8.8 numeric timeout 1 ttl 1 15"
    assert diag.build_trace("8.8.8.8", max_ttl=30)[1]["wait"] <= diag.WAIT_CAP_S


@pytest.mark.parametrize("kw", [{"repeat": 21}, {"repeat": 0}, {"repeat": 10 ** 6}, {"repeat": "5; reload"}, {"repeat": True}, {"repeat": -1},
                                {"size": 35}, {"size": 1501}, {"size": "x"}, {"vrf": "a b"}, {"vrf": "x;reload"}, {"vrf": "$(x)"},
                                {"vrf": "v" * 33}, {"vrf": "Mgmt-vrf"}, {"vrf": "BLUE\nreload"}])
def test_bounds_and_vrf_are_enforced(kw):
    with pytest.raises(PolicyError):
        diag.build_ping("8.8.8.8", **kw)


def test_trace_bounds():
    for bad in (0, 31, "x", "10; reload"):
        with pytest.raises(PolicyError):
            diag.build_trace("8.8.8.8", max_ttl=bad)


@pytest.mark.parametrize("line", ["ping 8.8.8.8", "ping 8.8.8.8 repeat 5 size 100 timeout 2; reload", "ping 8.8.8.8 repeat 21 size 100 timeout 2",
                                  "ping 8.8.8.8 repeat 5 size 35 timeout 2", "ping 8.8.8.8 repeat 5 size 100 timeout 4", "ping", "ping ip 8.8.8.8",
                                  "reload", "show version", "ping 8.8.8.8 repeat 5 size 100 timeout 2 | include x", "traceroute 8.8.8.8",
                                  "traceroute 8.8.8.8 numeric timeout 1 ttl 1 31", "ping vrf Mgmt-vrf 8.8.8.8 repeat 5 size 100 timeout 2",
                                  "ping 8.8.8.8 repeat 5 size 010 timeout 2", "ping 8.8.8.8\nreload", "ping $(x) repeat 5 size 100 timeout 2",
                                  "traceroute 8.8.8.8 numeric timeout 1 ttl 1 15\nreload"])
def test_check_diag_is_a_strict_allow_list(line):
    with pytest.raises(PolicyError):
        check_diag(line)


def test_check_show_was_not_widened():
    for c in ("ping 8.8.8.8", "traceroute 8.8.8.8", "test cable-diagnostics tdr interface Gi1/0/5"):
        with pytest.raises(PolicyError):
            check_show(c)


@pytest.mark.parametrize("name", ["AppGigabitEthernet1/0/1", "Vlan10", "Loopback0", "Port-channel1", "GigabitEthernet0/0", "Gi0/0", "Mgmt0",
                                  "Gi1/0/5; reload", "Gi1/0/5\nreload", "Gi1/0/5 Gi1/0/6", "Tunnel1", "Ap1/0/1", "GigabitEthernet1", "", None,
                                  "TwentyFiveGigE1/1/1", "Gi1/0/5.100", "Po1", "Vl1"])
def test_tdr_refuses_non_physical_and_injection(name):
    with pytest.raises(PolicyError):
        diag.tdr_interface(name)


def test_tdr_accepts_physical_ports_and_flags_uplinks():
    assert diag.tdr_interface("Gi1/0/5") == ("GigabitEthernet1/0/5", [])
    i, f = diag.tdr_interface("TenGigabitEthernet1/1/2")
    assert i == "TenGigabitEthernet1/1/2" and "uplink_module" in f
    assert diag.tdr_interface("TwoFiveGigabitEthernet2/0/3")[0] == "TwoFiveGigabitEthernet2/0/3"
    cli = diag.build_tdr_cli("GigabitEthernet1/0/5")
    assert check_tdr_cli(cli) == cli


def test_check_tdr_cli_refuses_anything_else():
    for bad in (["test cable-diagnostics tdr interface Gi1/0/5; reload"], ["reload"], ["test cable-diagnostics tdr interface AppGigabitEthernet1/0/1"],
                ["test cable-diagnostics tdr interface GigabitEthernet1/0/5", "configure terminal"], ["test cable-diagnostics tdr interface Vlan1"]):
        with pytest.raises(PolicyError):
            check_tdr_cli(bad)


# ---------------------------------------------------------------- parsers
def test_ping_parser():
    p = diag.parse_ping(PING_OK)
    assert (p["sent"], p["received"], p["loss_pct"], p["min_ms"], p["avg_ms"], p["max_ms"]) == (5, 4, 20.0, 1, 2, 4)
    assert p["pattern"] == "!!!!." and p["timeouts"] == 1
    d = diag.parse_ping(PING_DEAD)
    assert d["loss_pct"] == 100.0 and d["avg_ms"] is None and d["timeouts"] == 5
    assert diag.parse_ping(PING_U)["unreachable"] == 5
    for junk in ("", "% Unrecognized host or address, or protocol not running.", None, "garbage \x00\x01"):
        assert diag.parse_ping(junk) is None


def test_trace_parser():
    t = diag.parse_trace(TRACE)
    assert [h["hop"] for h in t["hops"]] == [1, 2, 3, 4] and t["hops"][0]["rtt_ms"] == [1, 1, 0]
    assert t["hops"][1]["addrs"] == ["192.0.2.1", "192.0.2.5"]           # ECMP continuation line
    assert t["hops"][2]["stars"] == 3 and not t["hops"][2]["addrs"]
    assert t["silent_from"] == 3 and not t["reached"]
    d = diag.parse_trace(TRACE_DONE)
    assert d["reached"] and d["target"] == "8.8.8.8" and d["silent_from"] is None
    h = diag.parse_trace(TRACE_H)
    assert h["hops"][0]["flags"] == ["!H"] and h["hops"][0]["stars"] == 1 and h["unreachable_flag"] == ["!H"]
    assert diag.parse_trace("% Unrecognized host") is None and diag.parse_trace("") is None


def test_tdr_parser():
    r = diag.parse_tdr(TDR)
    assert r["state"] == "completed" and r["interface"] == "Gi1/0/5" and r["speed"] == "1000M" and r["verdict"] == "fault"
    c = [p for p in r["pairs"] if p["pair"] == "C"][0]
    assert (c["status_norm"], c["length_m"], c["tolerance_m"]) == ("open", 47, 10)
    assert diag.parse_tdr(TDR_OK)["verdict"] == "ok" and diag.parse_tdr(TDR_SHORT)["verdict"] == "fault"
    na = diag.parse_tdr(TDR_NA)
    assert na["verdict"] == "unknown" and na["pairs"][0]["length_m"] is None and na["pairs"][0]["status"] == "N/A"
    assert diag.parse_tdr("% TDR test was never issued on Gi1/0/5")["state"] == "not_run"
    assert diag.parse_tdr("TDR test is not supported on this interface")["state"] == "unsupported"
    assert diag.parse_tdr("TDR test is in progress")["state"] == "in_progress"
    assert diag.parse_tdr("Gi1/0/5 1000M Pair A N/A N/A Not Completed")["state"] == "in_progress"
    assert diag.parse_tdr("") is None and diag.parse_tdr("who knows") is None


def test_transceiver_parser_detail_and_summary():
    p = diag.parse_transceiver(OPTICS)["ports"]
    assert p["Te1/1/1"]["temp_c"] == 33.5 and p["Te1/1/1"]["tx_dbm"] == -2.5 and p["Te1/1/1"]["rx_dbm"] == -15.8
    assert p["Te1/1/1"]["thresholds"]["rx_dbm"]["low_warn"] == -9.9 and p["Te1/1/1"]["flags"]["rx_dbm"] == "-"
    assert diag.optics_warnings(p["Te1/1/1"]) and not diag.optics_warnings(p["Te1/1/2"])
    s = diag.parse_transceiver(OPTICS_SUMMARY)["ports"]
    assert s["Gi1/1/1"]["rx_dbm"] == -16.2 and diag.optics_warnings(s["Gi1/1/1"])      # no device thresholds: -14 dBm fallback
    assert not diag.optics_warnings(s["Gi1/1/2"])
    assert diag.parse_transceiver("") is None and diag.parse_transceiver("% nothing") is None
    assert diag.parse_transceiver("Gi1/0/1\ntransceiver is not present")["absent"] == ["Gi1/0/1"]


def test_counters_parser_merges_both_tables():
    p = diag.parse_counters_errors(ERRORS)["ports"]
    assert p["Gi1/0/5"]["fcs_err"] == 120 and p["Gi1/0/5"]["late_col"] == 2 and p["Gi1/0/5"]["runts"] == 3
    assert p["Gi1/0/5"]["input_errors"] == 253 and p["Gi1/0/1"]["score"] == 0
    assert diag.parse_counters_errors("") is None and diag.parse_counters_errors("junk") is None


def test_status_route_cef_arp_mac_parsers():
    rows = {r["port"]: r for r in diag.parse_interfaces_status(STATUS)}
    assert rows["Gi1/0/5"]["copper"] and rows["Gi1/0/5"]["interface"] == "GigabitEthernet1/0/5"
    assert not rows["Gi1/1/1"]["copper"] and rows["Gi1/1/1"]["uplink"] and not rows["Te1/1/2"]["copper"]
    r = diag.parse_route(ROUTE)
    assert r["found"] and r["prefix"] == "10.0.0.0/24" and r["protocol"] == "ospf 1" and r["distance"] == 110
    assert r["next_hops"] == [{"next_hop": "10.1.1.2", "interface": "Vlan10"}]
    assert diag.parse_route("% Network not in table") == {"found": False} and diag.parse_route("") is None
    assert diag.parse_cef(CEF)["nexthops"] == [{"next_hop": "10.1.1.2", "interface": "Vlan10"}] and diag.parse_cef("") is None
    assert diag.parse_arp(ARP)["mac"] == "aabb.ccdd.eeff" and diag.parse_arp("")  is None
    assert diag.parse_mac_table(MAC)["entries"][0]["port"] == "Gi1/0/5"


def test_clean_strips_echo_prompt_control_and_caps():
    out = diag.clean("cat9300#ping 8.8.8.8 repeat 5\r\n!!!!!\x07\r\nSuccess\r\ncat9300#", "ping 8.8.8.8 repeat 5")
    assert out == "!!!!!\nSuccess"
    assert len(diag.clean("x\n" * 9000)) < diag.RAW_MAX + 20 and diag.clean("x\n" * 9000).endswith("[truncated]")
    assert "[redacted]" in diag.clean("key " + "A" * 60)


# ---------------------------------------------------------------- rate limiter + service
class Clock:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class Audit:
    def __init__(self): self.rows = []
    def record(self, action, outcome, **kw): self.rows.append((action, outcome, kw))


def mkservice(outputs=None, clock=None, fail=None):
    clock = clock or Clock()
    audit, calls = Audit(), []
    out = dict(outputs or {})

    def run(cmd, wait=0):
        calls.append(("diag", cmd, wait))
        if fail:
            raise fail
        return out.get(cmd.split()[0], "")

    def show(cmd):
        calls.append(("show", cmd, 0))
        check_show(cmd)
        for k, v in out.items():
            if cmd.startswith(k):
                return v
        return ""
    return diag.DiagService(run, show, audit=audit, clock=clock), audit, calls, clock


def test_rate_limiter_gap_and_per_minute():
    c = Clock()
    rl = diag.RateLimiter(3.0, 20, c)
    rl.take()
    c.t += 1
    with pytest.raises(PolicyError) as e:
        rl.take()
    assert e.value.code == "rate_limited"
    rl2 = diag.RateLimiter(1.0, 20, Clock())            # same 20-per-minute cap with a short gap
    for _ in range(20):
        rl2.take(); rl2.clock.t += 1.0
    with pytest.raises(PolicyError):
        rl2.take()
    rl2.clock.t += 60
    rl2.take()                                           # the window slides


def test_rate_limit_is_shared_across_ping_and_trace_and_audited():
    svc, audit, calls, clock = mkservice({"ping": PING_OK, "traceroute": TRACE_DONE})
    svc.ping(SESS, "8.8.8.8")
    with pytest.raises(PolicyError) as e:
        svc.trace(RO, "8.8.8.8")
    assert e.value.code == "rate_limited" and len([c for c in calls if c[0] == "diag"]) == 1
    assert ("diag.trace", "refused") == audit.rows[-1][:2]
    clock.t += 3.1
    assert svc.trace(RO, "8.8.8.8")["parsed"]["reached"]


def test_ping_runs_audits_and_remembers():
    svc, audit, calls, _ = mkservice({"ping": PING_OK})
    r = svc.ping(SESS, "8.8.8.8", "BLUE", 5, 100)
    assert r["command"] == "ping vrf BLUE 8.8.8.8 repeat 5 size 100 timeout 2" and r["parsed"]["loss_pct"] == 20.0 and "cat9300#" not in r["raw"]
    assert calls[0][0] == "diag" and calls[0][2] <= diag.WAIT_CAP_S
    a = audit.rows[-1]
    assert a[0] == "diag.ping" and a[1] == "ok" and a[2]["target"] == "8.8.8.8" and a[2]["actor"] == "ops" and a[2]["session"] == "s1"
    h = svc.history_list()[0]
    assert (h["kind"], h["target"], h["loss_pct"], h["avg_ms"], h["by"]) == ("ping", "8.8.8.8", 20.0, 2, "ops")


def test_refusals_are_audited_and_never_reach_the_switch():
    svc, audit, calls, _ = mkservice({"ping": PING_OK})
    for bad in ("8.8.8.8; reload", "$(x)", "x\nreload"):
        with pytest.raises(PolicyError):
            svc.ping(SESS, bad)
    with pytest.raises(PolicyError):
        svc.ping(SESS, "8.8.8.8", repeat=99)
    assert not calls and [r[1] for r in audit.rows] == ["refused"] * 4


def test_unparseable_output_returns_raw_and_null_parsed_never_raises():
    svc, audit, _, c = mkservice({"ping": "% Unrecognized host or address, or protocol not running.\n"})
    r = svc.ping(SESS, "nohost.example")
    assert r["parsed"] is None and "Unrecognized" in r["raw"] and r["note"].startswith("Unrecognized")
    c.t += 4
    svc2, *_ = mkservice({"traceroute": "totally unexpected"})
    assert svc2.trace(SESS, "8.8.8.8")["parsed"] is None


def test_device_failure_is_audited_and_propagates():
    svc, audit, _, _ = mkservice(fail=DeviceError("device_unreachable", "x", True))
    with pytest.raises(DeviceError):
        svc.ping(SESS, "8.8.8.8")
    assert audit.rows[-1][:2] == ("diag.ping", "failed")


def test_history_keeps_last_20_newest_first():
    svc, _, _, c = mkservice({"ping": PING_OK})
    for i in range(25):
        c.t += 4
        svc.ping(SESS, f"10.0.0.{i + 1}")
    h = svc.history_list()
    assert len(h) == 20 and h[0]["target"] == "10.0.0.25" and h[-1]["target"] == "10.0.0.6"


def test_lookup_runs_only_show_commands_and_follows_arp_to_mac():
    svc, audit, calls, _ = mkservice({"show ip route": ROUTE, "show ip cef": CEF, "show ip arp": ARP, "show mac address-table": MAC})
    r = svc.lookup(RO, "10.0.0.5", "BLUE")
    assert [c[1] for c in calls] == ["show ip route vrf BLUE 10.0.0.5", "show ip cef vrf BLUE 10.0.0.5", "show ip arp vrf BLUE 10.0.0.5",
                                     "show mac address-table address aabb.ccdd.eeff"]
    assert all(c[0] == "show" for c in calls)
    assert r["route"]["parsed"]["protocol"] == "ospf 1" and r["mac"]["parsed"]["entries"][0]["port"] == "Gi1/0/5"
    with pytest.raises(PolicyError):
        svc.lookup(RO, "dns.google")                 # a literal IP is required
    assert audit.rows[-1][1] == "refused"


def test_optics_and_errors_are_cached_and_parsed():
    svc, _, calls, c = mkservice({"show interfaces transceiver": OPTICS, "show interfaces counters": ERRORS})
    r = svc.optics(RO)
    assert any(p["low_light"] for p in r["parsed"]["ports"])
    c.t += 1
    svc.optics(RO)
    assert len(calls) == 1                           # second read inside the cache window does not touch the switch
    c.t += 1
    assert svc.errors(RO, "Gi1/0/5")["command"] == "show interfaces Gi1/0/5 counters errors"
    with pytest.raises(PolicyError):
        svc.optics(RO, "Gi1/0/1; reload")


# ---------------------------------------------------------------- TDR through the change engine
class TdrSwitch(FakeSwitch):
    def __init__(self, tdr=TDR, trunk=False, boom=None, in_progress=0):
        super().__init__()
        self.tdr, self.trunk, self.boom, self.ip = tdr, trunk, boom, in_progress

    def run(self, c):
        self.calls.append(c)
        if self.boom and c.startswith("test cable"):
            raise DeviceError("device_unreachable", "lost", True)
        if c.startswith("show interfaces") and c.endswith("switchport"):
            return "Operational Mode: " + ("trunk" if self.trunk else "static access")
        if c.startswith("show cable-diagnostics"):
            if self.ip:
                self.ip -= 1
                return "Gi1/0/5 1000M Pair A N/A N/A Not Completed"
            return self.tdr
        return ""


def eng(tmp_path, sw, sleeps=None):
    from audit import Audit as RealAudit
    return ChangeEngine(lambda: sw, RealAudit(tmp_path / "audit"), tmp_path / "changes", mode="lab", sleep=(sleeps.append if sleeps is not None else (lambda s: None)))


def audit_rows(tmp_path):
    return [json.loads(l) for l in (tmp_path / "audit" / "audit.jsonl").read_text().splitlines()]


def test_tdr_propose_does_not_touch_the_switch_and_warns_plainly(tmp_path):
    sw = TdrSwitch(); e = eng(tmp_path, sw)
    p = e.propose_tdr(SESS, {"interface": "Gi1/0/5", "reason": "CRC errors"})
    assert p["state"] == "proposed" and p["target"] == "tdr:GigabitEthernet1/0/5"
    assert "drop the link for up to ~10 seconds" in p["diff"] and "nothing to roll back" in p["diff"] and "CRC errors" in p["diff"]
    assert not sw.calls                                          # nothing ran
    with pytest.raises(PolicyError):
        e.apply(p["id"], SESS)                                   # not approved yet
    assert not sw.calls


def test_tdr_refusals_are_audited(tmp_path):
    e = eng(tmp_path, TdrSwitch())
    for bad in ("AppGigabitEthernet1/0/1", "Vlan10", "Loopback0", "Port-channel1", "GigabitEthernet0/0", "Gi1/0/5; reload"):
        with pytest.raises(PolicyError):
            e.propose_tdr(SESS, {"interface": bad})
    with pytest.raises(PolicyError):
        e.propose_tdr(RO, {"interface": "Gi1/0/5"})              # read-only privilege cannot even propose
    assert [r["outcome"] for r in audit_rows(tmp_path) if r["action"] == "propose"] == ["refused"] * 6


def test_tdr_approve_apply_stores_the_parsed_result(tmp_path):
    sw, sl = TdrSwitch(), []
    e = eng(tmp_path, sw, sl)
    p = e.propose_tdr(SESS, {"interface": "Gi1/0/5"})
    e.approve(p["id"], SESS)
    out = e.apply(p["id"], SESS)
    assert out["state"] == "verified" and sl == [10]
    test_i = [i for i, c in enumerate(sw.calls) if c.startswith("test cable-diagnostics")][0]
    assert sw.calls[test_i] == "test cable-diagnostics tdr interface GigabitEthernet1/0/5"
    assert sw.calls[-1] == "show cable-diagnostics tdr interface GigabitEthernet1/0/5" and test_i < len(sw.calls) - 1
    assert "lock" not in sw.calls and not any(c == "restore" for c in sw.calls)          # not a configuration change
    st = e.tdr_status(p["id"])
    assert st["result"]["verdict"] == "fault" and st["result"]["pairs"][2]["status"] == "Open" and "~10 seconds" in st["warning"]
    assert e.tdr_results()["GigabitEthernet1/0/5"]["result"]["verdict"] == "fault"
    assert (tmp_path / "diag" / "tdr.json").exists() and oct((tmp_path / "diag" / "tdr.json").stat().st_mode & 0o777) == "0o600"
    again = ChangeEngine(lambda: sw, e.audit, tmp_path / "changes", mode="lab")
    assert again.tdr_results()["GigabitEthernet1/0/5"]["id"] == p["id"]                 # survives a restart
    acts = [(r["action"], r["outcome"]) for r in audit_rows(tmp_path)]
    assert ("propose", "ok") in acts and ("approve", "ok") in acts and ("apply", "ok") in acts


def test_tdr_polls_while_in_progress_and_flags_trunks(tmp_path):
    sw, sl = TdrSwitch(trunk=True, in_progress=2), []
    e = eng(tmp_path, sw, sl)
    p = e.propose_tdr(SESS, {"interface": "TenGigabitEthernet1/1/2"})
    e.approve(p["id"], SESS)
    out = e.apply(p["id"], SESS)
    assert sl == [10, 5, 5] and out["evidence"]["result"]["state"] == "completed"
    w = " ".join(out["evidence"]["warnings"])
    assert "trunk" in w and "uplink" in w


def test_tdr_unsupported_and_unparseable_are_reported_not_raised(tmp_path):
    for text, key in (("% TDR test is not supported on this interface", "state"), ("something odd", None)):
        e = eng(tmp_path / str(key), TdrSwitch(tdr=text))
        p = e.propose_tdr(SESS, {"interface": "Gi1/0/5"}); e.approve(p["id"], SESS)
        out = e.apply(p["id"], SESS)
        assert out["state"] == "verified"
        if key:
            assert out["evidence"]["result"]["state"] == "unsupported"
        else:
            assert out["evidence"]["result"] is None and out["evidence"]["raw"] == "something odd"


def test_tdr_device_failure_marks_failed_and_audits(tmp_path):
    e = eng(tmp_path, TdrSwitch(boom=True))
    p = e.propose_tdr(SESS, {"interface": "Gi1/0/5"}); e.approve(p["id"], SESS)
    out = e.apply(p["id"], SESS)
    assert out["state"] == "failed"
    assert ("apply", "failed") in [(r["action"], r["outcome"]) for r in audit_rows(tmp_path)]


def test_tdr_rollback_is_a_documented_noop(tmp_path):
    sw = TdrSwitch(); e = eng(tmp_path, sw)
    p = e.propose_tdr(SESS, {"interface": "Gi1/0/5"}); e.approve(p["id"], SESS); e.apply(p["id"], SESS)
    before = list(sw.calls)
    out = e.rollback(p["id"], SESS)
    assert out["state"] == "verified" and "nothing to roll back" in out["evidence"]["rollback_note"] and sw.calls == before
    q = e.propose_tdr(SESS, {"interface": "Gi1/0/6"})
    assert e.rollback(q["id"], SESS)["state"] == "rolled_back"        # a proposal that never ran is simply cancelled
    assert not any(c == "restore" for c in sw.calls)


def test_tdr_cli_tampering_is_refused_at_apply(tmp_path):
    sw = TdrSwitch(); e = eng(tmp_path, sw)
    p = e.propose_tdr(SESS, {"interface": "Gi1/0/5"}); e.approve(p["id"], SESS)
    e._p[p["id"]]["cli"] = ["test cable-diagnostics tdr interface GigabitEthernet1/0/5", "reload"]
    with pytest.raises(PolicyError):
        e.apply(p["id"], SESS)
    assert "reload" not in sw.calls and not any(c.startswith("test cable") for c in sw.calls)


def test_tdr_status_rejects_other_proposals(tmp_path):
    e = eng(tmp_path, TdrSwitch())
    q = e.propose(SESS, "update", "x", "d", cli=["description x"])
    with pytest.raises(PolicyError):
        e.tdr_status(q["id"])


def test_tdr_changes_need_a_write_session_via_the_edge_api_and_the_bridge_cannot_run_one():
    app = (SRC / "edge_app_main.py").read_text()
    block = app[app.index("async def api_mcp"):app.index("async def hud_proxy")]
    assert 'action == "tdr_propose"' in block and "tdr_approve" not in block and "tdr_apply" not in block and "tdr_run" not in block
    ch = app[app.index("async def api_change"):app.index("# ---- network diagnostics")]
    assert 'action == "tdr_propose"' in ch and "need(request, write=True)" in ch
    src = (SRC / "mcp_bridge.py").read_text()
    assert "run_tdr" not in src and "_apply_tdr" not in src and "apply(" not in src.split("# ---- diagnostics")[1]


# ---------------------------------------------------------------- tools, forbidden commands
TOOLS = ("diag_ping", "diag_trace", "diag_lookup", "diag_optics", "diag_errors", "tdr_propose", "tdr_status")


def test_tools_registered_and_thin():
    src = (SRC / "server.py").read_text()
    for n in TOOLS:
        assert f"def {n}(" in src and f'_call("{n}"' in src
    for bad in ("def tdr_approve", "def tdr_apply", "def tdr_run", "def change_approve", "def change_apply"):
        assert bad not in src
    assert "Runtime(" not in src


def test_nothing_in_the_diag_surface_contains_forbidden_commands():
    for f in ("diag.py", "ext_diag.py"):
        for line in (SRC / f).read_text().splitlines():
            if line.strip().startswith(("#", '"""')):
                continue
            for m in re.findall(r'f?"((?:ping|traceroute|show|test) [^"]*)"', line):
                assert not policy.is_forbidden(m)
    for cmd in (diag.build_ping("8.8.8.8")[0], diag.build_trace("8.8.8.8")[0], *diag.build_tdr_cli("GigabitEthernet1/0/5")):
        assert not policy.is_forbidden(cmd) and not policy.is_protected(cmd)
        assert not any(w in cmd for w in ("reload", "write", "erase", "format", "configure", ";", "|"))


# ---------------------------------------------------------------- card
class FakeDev:
    def __init__(self, out): self.out, self.log = out, []
    def show(self, c):
        self.log.append(c); check_show(c)
        for k, v in self.out.items():
            if c.startswith(k):
                if isinstance(v, Exception):
                    raise v
                return v
        return ""
    def diag(self, c, w=0): raise AssertionError("the card must never send probes: " + c)


class FakeRT:
    def __init__(self, tmp_path, out, sw=None):
        from audit import Audit as RealAudit
        self.audit = RealAudit(tmp_path / "audit")
        self.dev = FakeDev(out)
        self.engine = ChangeEngine(lambda: sw or TdrSwitch(), self.audit, tmp_path / "changes", mode="lab", sleep=lambda s: None)
    def device(self): return self.dev


CARD_OUT = {"show interfaces status": STATUS, "show interfaces transceiver": OPTICS, "show interfaces counters": ERRORS,
            "show ip route 0.0.0.0": "Routing entry for 0.0.0.0/0\n  Known via \"static\", distance 1, metric 0\n  Routing Descriptor Blocks:\n  * 10.1.1.1\n"}


def test_card_contract():
    assert ext_diag.ID == "diag" and ext_diag.TITLE == "Diagnostics" and ext_diag.JS.strip().startswith("d =>")
    import card_ext
    assert "diag" in card_ext.registry() and not [p for p in card_ext.problems() if "ext_diag" in p]
    assert "/edge/api/diag/" in ext_diag.JS and "/edge/api/change/tdr_propose" in ext_diag.JS and "esc(" in ext_diag.JS
    assert "drop the link" in ext_diag.JS and "chip bad" in ext_diag.JS
    for n in ("diag_ping", "diag_trace", "diag_lookup", "diag_optics", "diag_errors", "tdr_propose"):
        assert n in ext_diag.CHAT_HINT
    assert "drop the link" in ext_diag.CHAT_HINT


def test_card_collect_is_read_only_cached_and_never_probes(tmp_path):
    rt = FakeRT(tmp_path, dict(CARD_OUT))
    d = ext_diag.collect(rt)
    assert d["available"] and d["gateway"] == "10.1.1.1"
    ports = {p["interface"]: p for p in d["tdr"]["ports"]}
    assert set(ports) == {"GigabitEthernet1/0/1", "GigabitEthernet1/0/5", "GigabitEthernet1/0/6"}       # copper only; fibre/AppGig/Te excluded
    assert not any(c.startswith(("ping", "traceroute", "test ")) for c in rt.dev.log)
    n = len(rt.dev.log)
    ext_diag.collect(rt); ext_diag.collect(rt)
    assert len(rt.dev.log) == n                                                                       # cached for >= 60 s
    assert d["errors"]["ports"][0]["port"] == "Gi1/0/5" and d["optics"]["ports"][0]["low_light"]
    json.dumps(d)


def test_card_unreadable_switch_is_reported_not_raised(tmp_path):
    boom = DeviceError("device_unreachable", "x", True)
    rt = FakeRT(tmp_path, {"show": boom})
    d = ext_diag.collect(rt)
    assert d["available"] is False and "could not be read" in d["error"]
    svc = diag.service(rt)
    svc._cache.clear()
    svc.history.append({"kind": "ping", "target": "x", "at": 1})
    d2 = ext_diag.collect(rt)
    assert d2["available"] and d2["tdr"]["error"] and d2["optics"]["error"] and d2["errors"]["error"]


def test_card_issues_cover_tdr_optics_errors_and_gateway_loss(tmp_path, monkeypatch):
    sw = TdrSwitch()
    rt = FakeRT(tmp_path, dict(CARD_OUT), sw)
    e = rt.engine
    p = e.propose_tdr(SESS, {"interface": "Gi1/0/5"}); e.approve(p["id"], SESS); e.apply(p["id"], SESS)
    svc = diag.service(rt)
    svc.history.append({"kind": "ping", "target": "10.1.1.1", "at": __import__("time").time(), "loss_pct": 40.0, "ok": True})
    first = ext_diag.collect(rt)
    assert not [i for i in ext_diag.ISSUES(first) if "rising" in i["title"]]                      # no baseline yet: nothing "rising"
    svc._cache.pop("show interfaces counters errors")
    rt.dev.out["show interfaces counters"] = ERRORS.replace("0         120", "0         150")      # 30 more FCS errors
    second = ext_diag.collect(rt)
    titles = {i["title"]: i for i in ext_diag.ISSUES(second)}
    assert any(t.startswith("TDR: GigabitEthernet1/0/5 cable fault") and i["severity"] == "high" for t, i in titles.items())
    assert any(t.startswith("Optic Te1/1/1 low light") and i["severity"] == "high" for t in titles for i in [titles[t]])
    assert any("input errors rising" in t for t in titles)
    assert any(t.startswith("Ping loss to the gateway 10.1.1.1: 40.0%") for t in titles)
    assert all(i["severity"] in ("high", "attention") for i in titles.values())


def test_card_issues_quiet_when_healthy(tmp_path):
    ok = {"available": True, "history": [{"kind": "ping", "target": "10.1.1.1", "at": __import__("time").time(), "loss_pct": 0.0}], "gateway": "10.1.1.1",
          "tdr": {"ports": [{"interface": "GigabitEthernet1/0/5", "last": {"result": diag.parse_tdr(TDR_OK)}}]},
          "optics": {"ports": [{"port": "Te1/1/2", "low_light": False}]}, "errors": {"ports": [{"port": "Gi1/0/1", "rising": False}]}}
    assert ext_diag.ISSUES(ok) == [] and ext_diag.ISSUES({"available": False}) == [] and ext_diag.ISSUES(None) == []
    assert ext_diag.ISSUES(dict(ok, tdr={"ports": [{"interface": "Gi1/0/5", "last": {"result": diag.parse_tdr(TDR_SHORT)}}]}))[0]["severity"] == "high"


# ---------------------------------------------------------------- routes (session guard, roles, audit) and the loopback bridge
def _app(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_chat import setup, login
    c, rt, gw = setup(tmp_path)
    svc, audit, calls, clock = mkservice({"ping": PING_OK, "traceroute": TRACE_DONE, "show ip route": ROUTE, "show ip cef": CEF,
                                          "show ip arp": ARP, "show mac": MAC})
    svc.audit = rt.audit
    rt._diag = svc
    return c, rt, login, calls, clock


def test_diag_routes_need_sign_in_enforce_roles_and_audit(tmp_path):
    c, rt, login, calls, clock = _app(tmp_path)
    assert c.post("/edge/api/diag/ping", json={"target": "8.8.8.8"}).status_code == 401
    assert login(c, "viewer").status_code == 303                       # privilege 3 = read-only
    r = c.post("/edge/api/diag/ping", json={"target": "8.8.8.8"})
    assert r.status_code == 200 and r.json()["result"]["parsed"]["loss_pct"] == 20.0
    clock.t += 4
    assert c.post("/edge/api/diag/ping", json={"target": "8.8.8.8; reload"}).status_code == 403
    clock.t += 4
    assert c.post("/edge/api/diag/lookup", json={"target": "10.0.0.5"}).json()["result"]["route"]["parsed"]["found"]
    assert c.post("/edge/api/diag/bogus", json={}).status_code == 404
    assert c.post("/edge/api/diag/ping", content=b"not json").status_code == 403        # empty target refused, not a 500
    clock.t += 4
    t = c.post("/edge/api/diag/trace", json={"target": "8.8.8.8", "vrf": "BLUE"})
    assert t.status_code == 200 and t.json()["result"]["command"].startswith("traceroute vrf BLUE")
    # read-only users can never propose a TDR; the card button uses this route
    assert c.post("/edge/api/change/tdr_propose", json={"interface": "Gi1/0/5"}).status_code == 403
    rows = [json.loads(l) for l in (Path(rt.audit.path)).read_text().splitlines()]
    mine = [(r["action"], r["outcome"], r["actor"]) for r in rows if r["action"].startswith("diag.")]
    assert ("diag.ping", "ok", "viewer") in mine and ("diag.ping", "refused", "viewer") in mine and ("diag.trace", "ok", "viewer") in mine


def test_an_approver_can_propose_a_tdr_from_the_dashboard_but_not_run_it(tmp_path):
    c, rt, login, calls, clock = _app(tmp_path)
    assert login(c, "admin").status_code == 303
    r = c.post("/edge/api/change/tdr_propose", json={"interface": "Gi1/0/5", "reason": "x"})
    assert r.status_code == 200 and r.json()["change"]["state"] == "proposed"
    assert c.post("/edge/api/change/tdr_propose", json={"interface": "AppGigabitEthernet1/0/1"}).status_code == 403
    assert not calls


def test_bridge_exposes_diag_and_tdr_proposal_only(tmp_path):
    c, rt, login, calls, clock = _app(tmp_path)
    from starlette.testclient import TestClient
    tok = mcp_bridge.ensure_token(rt.env if isinstance(getattr(rt, "env", None), dict) else None)
    local = TestClient(c.app, client=("127.0.0.1", 50000))
    H = {"Authorization": "Bearer " + tok}
    assert local.post("/edge/mcp/diag_ping", json={"target": "8.8.8.8"}).status_code == 401
    assert TestClient(c.app, client=("10.0.0.9", 1)).post("/edge/mcp/diag_ping", json={"target": "8.8.8.8"}, headers=H).status_code == 401
    r = local.post("/edge/mcp/diag_ping", json={"target": "8.8.8.8"}, headers=H)
    assert r.status_code == 200 and r.json()["result"]["parsed"]["received"] == 4
    assert local.post("/edge/mcp/diag_ping", json={"target": "$(x)"}, headers=H).status_code == 403
    clock.t += 4
    assert local.post("/edge/mcp/diag_trace", json={"target": "8.8.8.8"}, headers=H).json()["result"]["parsed"]["reached"]
    assert local.post("/edge/mcp/diag_lookup", json={"target": "10.0.0.5"}, headers=H).json()["result"]["mac"]
    t = local.post("/edge/mcp/tdr_propose", json={"interface": "Gi1/0/5", "reason": "flaps"}, headers=H).json()
    assert t["ok"] and t["change"]["state"] == "proposed"
    s = local.post("/edge/mcp/tdr_status", json={"id": t["change"]["id"]}, headers=H).json()["tdr"]
    assert s["state"] == "proposed" and s["result"] is None
    assert local.post("/edge/mcp/tdr_apply", json={"id": t["change"]["id"]}, headers=H).status_code == 404
    assert local.post("/edge/mcp/tdr_propose", json={"interface": "Vlan1"}, headers=H).status_code == 403
    assert rt.engine._p[t["change"]["id"]]["state"] == "proposed"
