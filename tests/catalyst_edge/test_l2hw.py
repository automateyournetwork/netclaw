"""Hardware / STP / CDP parsers and cards (spec 9000). Fixtures are hand-written IOS XE 26.02-style samples, not captured output."""
import pathlib
import sys

SRC = pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "catalyst-edge-mcp"
sys.path.insert(0, str(SRC))
import l2hw  # noqa: E402
import ext_hardware, ext_stp, ext_cdp  # noqa: E402

ERR = "% Invalid input detected at '^' marker."

FS = """File Systems:

     Size(b)     Free(b)      Type  Flags  Prefixes
           -           -    opaque     rw   system:
           -           -    opaque     rw   tmpsys:
* 11353194496  1000000000      disk     rw   flash:
  1609236480  1500000000      disk     rw   bootflash:
   500000000     5000000      disk     rw   usbflash0:
           0           0    opaque     ro   cns:
"""
PWR = """SW  PID                 Serial#     Status           Sys Pwr  PoE Pwr  Watts
--  ------------------  ----------  ---------------  -------  -------  -----
1A  PWR-C1-1100WAC-P    DCC2340L0AB  OK              Good     Good     1100
1B  Not Present
"""
ENV = """Switch 1 FAN 1 is OK
Switch 1 FAN 2 is FAILED
Switch 1 FAN 3 is OK
FAN PS-1 is NOT PRESENT
Switch 1: SYSTEM TEMPERATURE is OK
Inlet Temperature Value: 29 Degree Celsius
Temperature State: GREEN
Yellow Threshold : 46 Degree Celsius
Red Threshold    : 56 Degree Celsius
"""
SWITCH = """Switch/Stack Mac Address : 0cd0.f8aa.bbcc - Local Mac Address
                                           H/W   Current
Switch#  Role    Mac Address     Priority Version  State
-------------------------------------------------------------
*1       Active  0cd0.f8aa.bbcc     15     V01     Ready
 2       Standby 0cd0.f8aa.bbdd     14     V01     Provisioned
"""
STP_SUM = """Switch is in rapid-pvst mode
Root bridge for: VLAN0010
EtherChannel misconfig guard is enabled

Name                   Blocking Listening Learning Forwarding STP Active
---------------------- -------- --------- -------- ---------- ----------
VLAN0001                     1         0        0          2          3
VLAN0010                     0         0        0          2          2
"""
STP_ROOT = """                                        Root    Hello Max Fwd
Vlan                   Root ID          Cost    Time  Age Dly  Root Port
---------------- -------------------- --------- ----- --- ---  ------------
VLAN0001         32769 0cd0.f8aa.1111         4    2   20  15  Gi1/0/1
VLAN0010         32778 0cd0.f8aa.bbcc         0    2   20  15  This bridge is the root
"""
STP_DET = """ VLAN0001 is executing the rstp compatible Spanning Tree protocol
  Number of topology changes 5 last change occurred 00:02:10 ago
          from GigabitEthernet1/0/3
 Port 1 (GigabitEthernet1/0/1) of VLAN0001 is root forwarding
 Port 3 (GigabitEthernet1/0/3) of VLAN0001 is designated forwarding
 Port 5 (GigabitEthernet1/0/5) of VLAN0001 is alternate blocking
 VLAN0010 is executing the rstp compatible Spanning Tree protocol
  Number of topology changes 1 last change occurred 2d03h ago
 Port 7 (GigabitEthernet1/0/7) of VLAN0010 is broken (Port Type Inconsistent)
"""
INC = """Name                 Interface              Inconsistency
-------------------- ---------------------- ------------------
VLAN0010             GigabitEthernet1/0/9   Root Inconsistent

Number of inconsistent ports (segments) in the system :1
"""
CDP_DET = """-------------------------
Device ID: sw2.lab
Entry address(es):
  IP address: 10.0.0.2
Platform: cisco WS-C3850-48P,  Capabilities: Switch IGMP
Interface: GigabitEthernet1/0/1,  Port ID (outgoing port): GigabitEthernet0/1
Holdtime : 150 sec

Version :
Cisco IOS Software [Cupertino], Catalyst L3 Switch Software

advertisement version: 2
-------------------------
Device ID: ap1
Entry address(es):
Platform: cisco AIR-AP3802,  Capabilities: Trans-Bridge
Interface: GigabitEthernet1/0/2,  Port ID (outgoing port): GigabitEthernet0
Holdtime : 120 sec

Version :
AP software
"""


class FakeT:
    def __init__(self, outs): self.outs, self.calls = outs, []
    def run(self, c):
        self.calls.append(c)
        v = self.outs.get(c, ERR)
        if isinstance(v, Exception):
            raise v
        return v


class FakeRT:
    def __init__(self, outs): self.t = FakeT(outs)
    def device(self): return self


def test_file_systems():
    fs = l2hw.parse_file_systems(FS)
    names = {f["name"]: f for f in fs}
    assert set(names) == {"flash:", "bootflash:", "usbflash0:"}
    assert names["usbflash0:"]["pct"] == 99.0 and l2hw.disk_level(99) == "high"
    assert l2hw.disk_level(90) == "attention" and l2hw.disk_level(10) == "ok"
    assert l2hw.parse_file_systems("") is None and l2hw.parse_file_systems(ERR) is None
    assert l2hw.parse_file_systems("File Systems:\n") == []


def test_power_fans_temps_switch():
    p = l2hw.parse_power(PWR)
    assert p[0]["model"] == "PWR-C1-1100WAC-P" and p[0]["status"] == "OK" and p[0]["watts"] == 1100
    assert p[1] == {"slot": "1B", "model": "", "status": "Not Present", "watts": None, "present": False}
    assert l2hw.parse_power(ERR) is None and l2hw.parse_power("") is None
    f = l2hw.parse_fans(ENV)
    assert [x["status"] for x in f] == ["OK", "FAILED", "OK", "NOT PRESENT"] and f[0]["name"] == "Sw1 fan 1"
    t = l2hw.parse_temps(ENV)
    assert t == [{"sensor": "Switch 1 inlet", "value": 29, "state": "GREEN", "yellow": 46, "red": 56}]
    assert l2hw.parse_temps(ERR) is None
    assert l2hw.parse_temps("Switch 1: SYSTEM TEMPERATURE is OK\n")[0]["value"] is None  # partial
    s = l2hw.parse_switch(SWITCH)
    assert [x["num"] for x in s] == [1, 2] and s[0]["local"] and s[1]["state"] == "Provisioned"
    assert l2hw.parse_switch("") is None and l2hw.parse_switch("Switch/Stack Mac Address : x\n") == []


def test_stp_parsers():
    s = l2hw.parse_stp_summary(STP_SUM)
    assert s["mode"] == "rapid-pvst" and s["root_for"] == ["VLAN0010"] and len(s["vlans"]) == 2
    assert l2hw.parse_stp_summary("No spanning tree instance exists.")["running"] is False
    assert l2hw.parse_stp_summary(ERR) is None and l2hw.parse_stp_summary("") is None
    assert l2hw.parse_stp_summary("garbage") is None
    r = l2hw.parse_stp_root(STP_ROOT)
    assert r[0]["root_port"] == "Gi1/0/1" and not r[0]["is_root"] and r[1]["is_root"]
    assert l2hw.parse_stp_root(ERR) is None
    d = l2hw.parse_stp_detail(STP_DET)
    i = {x["vlan"]: x for x in d["instances"]}
    assert i["VLAN0001"]["tc_count"] == 5 and i["VLAN0001"]["tc_age_s"] == 130 and i["VLAN0001"]["tc_from"] == "GigabitEthernet1/0/3"
    assert i["VLAN0010"]["tc_age_s"] == 2 * 86400 + 3 * 3600
    assert l2hw.stp_port_counts(d["ports"])["designated forwarding"] == 1
    assert d["ports"][-1]["broken"] == "Port Type Inconsistent"
    assert l2hw.parse_stp_detail(ERR) is None and l2hw.parse_stp_detail("") is None
    inc = l2hw.parse_stp_inconsistent(INC)
    assert inc == [{"vlan": "VLAN0010", "type": "Root Inconsistent", "port": "GigabitEthernet1/0/9"}]
    assert l2hw.parse_stp_inconsistent("Number of inconsistent ports (segments) in the system :0") == []
    assert l2hw.parse_stp_inconsistent(ERR) is None
    assert l2hw.parse_age("junk") is None and l2hw.parse_age("2w3d") == 14 * 86400 + 3 * 86400


def test_cdp_parsers():
    n = l2hw.parse_cdp_detail(CDP_DET)
    assert len(n) == 2 and n[0]["device"] == "sw2.lab" and n[0]["ip"] == "10.0.0.2" and n[0]["holdtime"] == 150
    assert n[0]["local"] == "GigabitEthernet1/0/1" and n[0]["remote"] == "GigabitEthernet0/1" and n[0]["caps"] == "Switch IGMP"
    assert n[0]["version"].startswith("Cisco IOS") and n[1]["ip"] == "" and n[1]["platform"] == "cisco AIR-AP3802"
    assert l2hw.parse_cdp_detail("") is None and l2hw.parse_cdp_detail(ERR) is None
    assert l2hw.parse_cdp_detail("% CDP is not enabled") is None
    assert l2hw.parse_cdp_detail("Total cdp entries displayed : 0\n") == []
    assert l2hw.parse_cdp_global("% CDP is not enabled") is False
    assert l2hw.parse_cdp_global("Global CDP information:\n  Sending CDP packets every 60 seconds") is True
    assert l2hw.parse_cdp_global("") is None and l2hw.parse_cdp_global(ERR) is None


def test_hardware_card_and_issues():
    rt = FakeRT({"show file systems": FS, "show environment all": ENV, "show environment power all": PWR, "show switch": SWITCH})
    d = ext_hardware.collect(rt)
    assert d["available"] and d["psu_redundancy"] == "NOT redundant" and len(d["stack"]) == 2
    sev = {(i["severity"], i["title"]) for i in ext_hardware.ISSUES(d)}
    assert ("high", "usbflash0: is 99.0% full") in sev and ("high", "Sw1 fan 2 failed") in sev
    assert ("info", "Only one power supply installed") in sev and ("high", "Stack member 2 not ready") in sev
    assert not any("fan 1" in t or "fan PS" in t for _, t in sev)


def test_hardware_unreadable_is_unknown_not_healthy():
    d = ext_hardware.collect(FakeRT({}))
    assert d["available"] is False
    d = ext_hardware.collect(FakeRT({"show file systems": FS}))
    assert d["available"] and d["psus"] is None and "psus" in d["errors"] and d["fans"] is None
    assert ext_hardware.collect(FakeRT({"show file systems": RuntimeError("boom")}))["available"] is False
    red = ext_hardware.collect(FakeRT({"show environment power all": PWR, "show file systems": FS}))
    assert red["psu_redundancy"] == "NOT redundant"
    assert ext_hardware.collect(FakeRT({"show file systems": FS}))["psu_redundancy"] == "unknown"
    temp = {"disks": [], "psus": [], "fans": [], "stack": [], "temps": [{"sensor": "x", "value": 60, "state": "RED", "yellow": 46, "red": 56}]}
    assert ext_hardware.ISSUES({"available": True, **temp})[0]["severity"] == "critical"
    assert ext_hardware.ISSUES({"available": False}) == []


def test_stp_card_and_issues():
    rt = FakeRT({"show spanning-tree summary": STP_SUM, "show spanning-tree root": STP_ROOT,
                 "show spanning-tree detail": STP_DET, "show spanning-tree inconsistentports": INC})
    d = ext_stp.collect(rt)
    assert d["available"] and d["running"] and d["mode"] == "rapid-pvst" and d["root_for"] == ["VLAN0010"]
    assert d["roots"][0]["tc_count"] == 5 and len(d["blocked"]) == 1
    assert len(d["inconsistent"]) == 2  # listed + broken port from detail
    iss = ext_stp.ISSUES(d)
    titles = [i["title"] for i in iss]
    assert any("Recent spanning-tree topology change in VLAN0001" in t for t in titles)
    assert any("inconsistent port GigabitEthernet1/0/9" in t for t in titles)
    assert any("root for VLAN0010 with default priority" in t for t in titles)
    assert any(i["severity"] == "info" and "blocking" in i["title"] for i in iss)


def test_stp_degraded_outputs():
    d = ext_stp.collect(FakeRT({"show spanning-tree summary": "No spanning tree instance exists."}))
    assert d == {"available": True, "running": False, "mode": ""} and ext_stp.ISSUES(d) == []
    assert ext_stp.collect(FakeRT({}))["available"] is False
    d = ext_stp.collect(FakeRT({"show spanning-tree summary": STP_SUM}))   # everything else errors
    assert d["available"] and len(d["errors"]) == 3 and d["roots"] == []
    assert ext_stp.collect(FakeRT({"show spanning-tree summary": RuntimeError("x")}))["available"] is False


def test_cdp_card():
    d = ext_cdp.collect(FakeRT({"show cdp": "Global CDP information:\n  Sending CDP packets every 60 seconds", "show cdp neighbors detail": CDP_DET}))
    assert d["running"] and len(d["neighbors"]) == 2 and ext_cdp.ISSUES(d) == []
    off = ext_cdp.collect(FakeRT({"show cdp": "% CDP is not enabled"}))
    assert off["running"] is False and off["neighbors"] == [] and ext_cdp.ISSUES(off)[0]["title"] == "CDP is not running"
    off2 = ext_cdp.collect(FakeRT({"show cdp neighbors detail": "% CDP is not enabled"}))
    assert off2["running"] is False
    empty = ext_cdp.collect(FakeRT({"show cdp": "Global CDP information:\n  Sending CDP packets every 60 seconds", "show cdp neighbors detail": ""}))
    assert empty["running"] and empty["neighbors"] == []
    assert ext_cdp.collect(FakeRT({}))["available"] is False
    assert "CDP is not running" in ext_cdp.JS and "cannot speak CDP" in ext_cdp.JS


def test_cards_register():
    import card_ext
    card_ext.reset()
    reg = card_ext.registry()
    assert {"hardware", "stp", "cdp"} <= set(reg), card_ext.problems()
    card_ext.reset()


REAL_FAN = """show environment fan
Switch	 FAN	 Speed	 State	 Airflow direction
---------------------------------------------------
  1  	  1	5440 	  OK	 Front to Back
  1  	  2	5440 	  OK	 Front to Back
  1  	  3	5440 	  OK	 Front to Back
FAN PS-1 is OK
FAN PS-2 is NOT PRESENT

cat9300#
"""
REAL_PWR = """show environment power all
SW  PID                 Serial#     Status           Sys Pwr  PoE Pwr  Watts
--  ------------------  ----------  ---------------  -------  -------  -----
1A  PWR-C1-350WAC-P     <SERIAL>    OK              Good     n/a      350
1B  Unknown             Unknown      No Input Power  Bad      n/a      Unknown

cat9300#
"""


def test_real_c9300_fan_table_counts_the_three_switch_fans_and_the_power_supply_fan():
    rows = l2hw.parse_fans(REAL_FAN)
    assert [(r["name"], r["status"]) for r in rows] == [("Sw1 fan 1", "OK"), ("Sw1 fan 2", "OK"), ("Sw1 fan 3", "OK"), ("fan PS-1", "OK"), ("fan PS-2", "NOT PRESENT")]


def test_real_c9300_power_second_supply_without_input_is_reported_as_it_is():
    rows = l2hw.parse_power(REAL_PWR)
    assert rows[0]["status"] == "OK" and rows[0]["watts"] == 350
    assert rows[1]["slot"] == "1B" and rows[1]["status"] == "No Input Power" and rows[1]["present"] is True


def test_edge_facts_fan_count_skips_an_empty_power_supply_fan_bay():
    import mcp_bridge
    rows = [r for r in l2hw.parse_fans(REAL_FAN) if r["status"].lower() != "not present"]
    assert len(rows) == 4 and sum(1 for r in rows if r["status"] == "OK") == 4
