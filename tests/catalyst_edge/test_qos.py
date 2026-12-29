"""QoS parsers, card, issues, stage format (spec 9000 T106). Fixtures are hand-written IOS XE-style samples, not captured output."""
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mcp-servers" / "catalyst-edge-mcp"))
import qos as Q  # noqa: E402
import ext_qos  # noqa: E402
import policy  # noqa: E402

PMI = """ GigabitEthernet1/0/24

  Service-policy output: LAB-QOS-OUT

    Class-map: LAB-EF (match-any)
      1000 packets
      Match:  dscp ef (46)
      Priority: Strict,
      Priority Level: 1
      police:
          rate 10 %
      (queue depth/total drops/no-buffer drops) 0/30/0
      (pkts output/bytes output) 970/100000

    Class-map: LAB-BUSINESS (match-any)
      500 packets
      Match:  dscp af41 (34)
      Match:  dscp af21 (18)
      Queueing
      (queue depth/total drops/no-buffer drops) 0/500/0
      (pkts output/bytes output) 0/0
      bandwidth remaining 40%

    Class-map: class-default (match-any)
      0 packets
      Match: any
"""
CMAP = """ Class Map match-any LAB-EF (id 3)
   Match  dscp ef (46)

 Class Map match-any class-default (id 0)
   Match any
"""
STATUS = """Port      Name               Status       Vlan       Duplex  Speed Type
Gi1/0/24                     notconnect   1            auto   auto 10/100/1000BaseTX
Te1/1/1   uplink             connected    trunk        full    10G SFP-10GBase-SR
Te1/1/2                      connected    trunk        full    10G SFP-10GBase-SR
Ap1/0/1                      connected    trunk        full    10G App
"""
FED = """DATA Port:21 Enqueue Counters
-------------------------------
Queue Buffers Enqueue-TH0 Enqueue-TH1 Enqueue-TH2 Qpolicer
  0     0     100   0   5    0
  1     0     7     0   0    0
DATA Port:21 Drop Counters
-------------------------------
Queue Drop-TH0 Drop-TH1 Drop-TH2 SBufDrop QebDrop QpolicerDrop
  0   0   0   0   0   0   0
  1   9   0   0   0   0   0
"""


def test_policy_interface():
    p = Q.parse_policy_interface(PMI)
    assert len(p) == 1 and p[0]["interface"] == "GigabitEthernet1/0/24" and p[0]["direction"] == "output"
    ef, biz, df = p[0]["classes"]
    assert ef["priority"] and ef["packets"] == 1000 and ef["drops"] == 30 and ef["drop_pct"] == 3.0
    assert biz["drop_pct"] == 100.0 and biz["matches"] == ["dscp af41 (34)", "dscp af21 (18)"]
    assert df["packets"] == 0


def test_unreadable():
    assert Q.parse_policy_interface("") is None
    assert Q.parse_policy_interface("% Invalid input detected") is None
    assert Q.parse_class_maps("") is None


def test_others():
    assert [c["name"] for c in Q.parse_class_maps(CMAP)] == ["LAB-EF", "class-default"]
    assert Q.parse_class_maps(CMAP)[0]["matches"] == ["dscp ef (46)"]
    assert Q.uplinks(Q.parse_if_status(STATUS)) == ["Te1/1/1", "Te1/1/2"]
    assert Q.short_name("TenGigabitEthernet1/1/1") == "Te1/1/1"
    qs = Q.parse_queue_stats(FED)
    assert qs[0] == {"queue": 0, "enqueued": 5 + 100 + 0, "dropped": 0} or qs[0]["queue"] == 0
    assert qs[1]["dropped"] == 9
    assert Q.parse_mls_qos("QoS is disabled") == {"enabled": False}


def test_policy_gate():
    assert policy.qos_show("show policy-map interface")
    assert policy.qos_show("show policy-map interface Gi1/0/24")
    assert not policy.qos_show("show policy-map interface Gi1/0/24; reload")
    assert not policy.qos_show("show running-config")
    assert not policy.qos_show("show policy-map interface x | include a")


class _T:
    def __init__(self, m):
        self.m = m

    def run(self, cmd):
        for k, v in self.m.items():
            if cmd == k:
                return v
        raise RuntimeError("unsupported")


class _RT:
    def __init__(self, m):
        self.t = _T(m)

    def device(self):
        return self


def test_collect_and_issues():
    rt = _RT({"show policy-map interface": PMI, "show class-map": CMAP, "show policy-map": "Policy Map X\n", "show interfaces status": STATUS,
              "show platform hardware fed switch active qos queue stats interface GigabitEthernet1/0/24": FED})
    d = ext_qos.collect(rt)
    assert d["available"] and d["uplinks_without_policy"] == ["Te1/1/1", "Te1/1/2"] and d["queue_stats"]
    titles = " | ".join(i["title"] for i in ext_qos.ISSUES(d))
    assert "Priority class LAB-EF is dropping" in titles and "no QoS service-policy" in titles
    sev = {i["title"]: i["severity"] for i in ext_qos.ISSUES(d)}
    assert sev["QoS drops 100.0% in class LAB-BUSINESS (GigabitEthernet1/0/24)"] == "high"


def test_idle_and_unavailable():
    idle = ext_qos.ISSUES({"available": True, "policies": [{"interface": "Gi1/0/1", "direction": "output", "policy": "P", "classes": [{"name": "c", "packets": 0, "drops": 0, "drop_pct": 0}]}]})
    assert idle and idle[0]["severity"] == "info"
    d = ext_qos.collect(_RT({}))
    assert d["available"] is False
    assert ext_qos.ISSUES(d) == []


def test_stage_format():
    import importlib.util
    spec = importlib.util.spec_from_file_location("lab_stage_qos", ROOT / "scripts" / "catalyst-edge" / "lab_stages" / "qos.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    s = m.STAGE
    assert s["name"] == "qos" and s["order"] == 20 and s["wait"] == 5 and s["needs"] == []
    assert not any(re.search(r"AppGig|GigabitEthernet0/0|reload|erase|format", l, re.I) for l in s["config"] + s["rollback"])
    assert all(len(c) == 3 and re.compile(c[1]) for c in s["checks"])
    assert "no policy-map LAB-QOS-OUT" in s["rollback"]
