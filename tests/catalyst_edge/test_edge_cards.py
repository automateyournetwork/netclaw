"""Spec 9000: L3 interfaces parser, counters/l3 routes, security chips, default card order, startup test baseline."""
import asyncio
import json
import re

import edge_cards
from test_chat import setup
from test_edge_app import login

SAMPLE = """Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     10.10.20.181    YES TFTP   up                    up
Vlan1                  unassigned      YES unset  administratively down down
Vlan3999               172.31.254.1    YES NVRAM  up                    up
GigabitEthernet1/0/1   unassigned      YES unset  down                  down
Loopback9000           192.0.2.9       YES manual up                    up
TwentyFiveGigE1/1/1    unassigned      YES unset  up                    down
TenGigabitEthernet1/1/1000000
                       10.9.9.9        YES manual up                    up
"""


def signed(tmp_path):
    c, rt, gw = setup(tmp_path)
    login(c, "admin")
    return c, rt


def test_parser_handles_realistic_rows():
    rows = {r["interface"]: r for r in edge_cards.parse_ip_interface_brief(SAMPLE)}
    assert rows["Vlan3999"]["ip"] == "172.31.254.1" and rows["Vlan3999"]["method"] == "NVRAM" and rows["Vlan3999"]["up"]
    assert rows["GigabitEthernet0/0"]["ip"] == "10.10.20.181" and rows["GigabitEthernet0/0"]["method"] == "TFTP"
    assert rows["Vlan1"]["status"] == "administratively down" and rows["Vlan1"]["protocol"] == "down" and not rows["Vlan1"]["up"]
    assert rows["TwentyFiveGigE1/1/1"]["status"] == "up" and rows["TwentyFiveGigE1/1/1"]["protocol"] == "down" and not rows["TwentyFiveGigE1/1/1"]["up"]
    assert rows["TenGigabitEthernet1/1/1000000"]["ip"] == "10.9.9.9"           # wrapped name joined to its continuation line
    assert len(rows) == 7 and "Interface" not in rows


def test_parser_ignores_garbage_and_filters_unassigned():
    assert edge_cards.parse_ip_interface_brief("") == [] and edge_cards.parse_ip_interface_brief("% Invalid input\nfoo bar") == []
    v = edge_cards.l3_view(SAMPLE, False)
    assert v["total"] == 7 and v["assigned"] == 4 and all(r["ip"] != "unassigned" for r in v["rows"])


def test_l3_route_needs_sign_in_and_is_always_200(tmp_path):
    c, rt, gw = setup(tmp_path)
    assert c.get("/edge/api/l3interfaces").status_code == 401 and c.get("/edge/api/ifcounters").status_code == 401
    c, rt = signed(tmp_path)

    class Dev:
        def show(self, cmd):
            assert cmd == "show ip interface brief"
            return SAMPLE
    rt.device = lambda: Dev()
    d = c.get("/edge/api/l3interfaces").json()
    assert d["available"] and d["total"] == 7 and d["assigned"] == 4
    rt.device = lambda: (_ for _ in ()).throw(RuntimeError("no switch"))
    r = c.get("/edge/api/l3interfaces")
    assert r.status_code == 200 and r.json()["available"] is False and r.json()["reason"]


def test_show_ip_interface_brief_is_allowed_read_only():
    from policy import check_show
    assert check_show("show ip interface brief") == "show ip interface brief"


def test_counter_rows_and_route_from_sampler(tmp_path):
    rows = edge_cards.counter_rows([{"name": "Gi1/0/1", "oper": "if-oper-state-ready", "admin": "if-state-up",
                                     "counters": {"in-octets": 5, "out-octets": 1 << 60, "in-errors": 2}}, {"nope": 1}])
    assert len(rows) == 1 and rows[0]["up"] and rows[0]["counters"]["in-errors"] == 2 and rows[0]["counters"]["out-discards"] is None
    assert isinstance(rows[0]["counters"]["out-octets"], str)
    c, rt = signed(tmp_path)
    import time

    class S:
        latest = {"t": time.time(), "interfaces": [{"name": "Gi1/0/1", "oper": "up", "up": True, "admin": "up", "counters": {"in-octets": 9}}]}
    rt._viz = S()
    d = c.get("/edge/api/ifcounters").json()
    assert d["available"] and d["rows"][0]["name"] == "Gi1/0/1" and d["source"] == "telemetry sampler"
    rt._viz = None
    rt.restconf = None
    d = c.get("/edge/api/ifcounters").json()
    assert d["available"] is False and d["reason"]


def body(c):
    return c.get("/edge", headers={"host": "example.test"}).text


def test_page_has_new_cards_gated_and_wired(tmp_path):
    c, rt = signed(tmp_path)
    t = body(c)
    for frag in ['id=l3card data-cap=interfaces', 'class=ondemand id=l3run', 'id=ctrcard data-cap=interfaces', 'id=ifup', 'id=ifshown', 'id=ctrq', 'id=ctrup',
                 "/edge/api/l3interfaces", "/edge/api/ifcounters", "cardCheck('l3run',loadL3)", "data-k=", "CROSE", "id=secf", "data-sf=", "nc.edge.'+k"]:
        assert frag in t, frag
    assert 'id=l3up checked' in t and "PREF('l3up','1')" in t                          # L3 Up only defaults on
    assert "PREF('secfilter','all')" in t                                              # default All
    assert "' N of M" not in t and "' of '+Object.keys(ifs).length+' shown'" in t
    assert 'data-nodyn=1><h2>Interface counters' in t                                  # counters never drive dynamic mode
    assert "nosig" in t.split("function cardSig")[1].split("\n")[0]
    assert "gohud" not in t.split("id=l3card")[1].split("id=memcard")[0]


def test_change_workflow_is_after_security_posture_in_default_order(tmp_path):
    c, rt = signed(tmp_path)
    t = body(c)
    cards = re.findall(r'<div class="card [^"]*"([^>]*)>', t.split("<main>")[1].split("</main>")[0])
    order = [re.search(r"data-cap=([\w.]+)", a).group(1) for a in cards if "data-cap=" in a]
    assert order.index("change_workflow") > order.index("security") > order.index("tests")
    assert order.index("change_workflow") > order.index("psirt") and order.index("change_workflow") < order.index("model.border")


# ---- startup baseline ----------------------------------------------------------------------------------------------------
class FakeDelegator:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def run(self, member, action, body, ctx, force=False):
        self.calls.append((member, action, force))
        return self.replies.pop(0)


def test_baseline_runs_once_stores_and_labels_results(tmp_path):
    import member_delegate
    c, rt = signed(tmp_path)
    ids = [t["id"] for t in member_delegate.TEST_CATALOG]
    assert len(ids) == 13
    res = {"ok": True, "results": {i: {"status": "pass", "detail": "fine"} for i in ids}, "ran_at": 1000.0}
    rt._delegator = FakeDelegator([{"pending": True}, res])
    sleeps = []

    async def nosleep(s):
        sleeps.append(s)
    out = asyncio.run(rt._run_baseline(sleep=nosleep))
    assert out == "ran" and rt._delegator.calls[0][2] is True and rt._delegator.calls[1][2] is False and sleeps == [3]
    saved = json.loads((tmp_path / "tests-last.json").read_text())
    assert set(saved) == set(ids) and all(v["baseline"] and v["status"] == "pass" for v in saved.values())
    assert rt._ondemand.holder is None
    st = c.get("/edge/api/state").json()
    assert all(t["last"]["baseline"] for t in st["tests"])
    # a manual run replaces the baseline label
    rt._delegator = FakeDelegator([res])
    assert c.post("/edge/api/tests", json={"force": True}).status_code == 200
    assert not any(json.loads((tmp_path / "tests-last.json").read_text())[i].get("baseline") for i in ids)
    assert "baseline at start" in body(c)


def test_baseline_skips_when_manual_run_in_progress_and_never_raises(tmp_path):
    c, rt = signed(tmp_path)
    rt._delegator = FakeDelegator([])
    assert rt._ondemand.acquire("pyats/tests") is None
    assert asyncio.run(rt._run_baseline()).startswith("skipped") and rt._delegator.calls == []
    rt._ondemand.release("pyats/tests")

    class Boom:
        def run(self, *a, **k):
            raise RuntimeError("member gone")
    rt._delegator = Boom()
    assert asyncio.run(rt._run_baseline()).startswith("failed") and rt._ondemand.holder is None

    async def instant(s):
        assert s == 90
    rt._delegator = FakeDelegator([{"ok": False}])
    asyncio.run(rt._baseline_after(90, sleep=instant))
    assert rt._delegator.calls                                                         # ran after the (injected) 90 s delay
