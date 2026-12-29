"""HSRP/VRRP card: switch parsers, Border-vs-switch agreement, the card's read-only collector, and the exporter's fhrp.json."""
import asyncio
import json
import pathlib
import sys
import types

import fhrp_switch as F
import ext_fhrp

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "protocol-mcp"))

STANDBY = """                     P indicates configured to preempt.
                     |
Interface   Grp  Pri P State   Active          Standby         Virtual IP
Vl3999      1    110 P Active  local           172.31.254.2    172.31.254.254
Vl3998      7    90    Standby 10.0.0.9        local           10.0.0.254
"""
VRRP = """Interface          Grp Pri Time  Own Pre State   Master addr/Group addr
Vl3999             2   110 3609       Y  Master  172.31.254.1
                                              172.31.254.253
Vl3998             3   100 3609       Y  Backup  10.0.0.9        10.0.0.253
"""


def test_parse_standby_brief():
    r = F.parse_standby_brief(STANDBY)
    assert [(x["interface"], x["group"], x["priority"], x["preempt"], x["state"], x["active"], x["standby"], x["virtual_ip"]) for x in r] == [
        ("Vl3999", 1, 110, True, "active", "local", "172.31.254.2", "172.31.254.254"),
        ("Vl3998", 7, 90, False, "standby", "10.0.0.9", "local", "10.0.0.254")]


LIVE_VRRP = """Interface          Grp  A-F Pri  Time Own Pre State   Master addr/Group addr
  Vl3999               2 IPv4 110     0  N   Y  MASTER  172.31.254.1(local) 172.31.254.4
"""


def test_parse_vrrp_brief_live_ios_xe_26_layout():
    r = F.parse_vrrp_brief(LIVE_VRRP)
    assert len(r) == 1 and (r[0]["interface"], r[0]["group"], r[0]["priority"], r[0]["state"], r[0]["master"], r[0]["virtual_ips"]) == (
        "Vl3999", 2, 110, "master", "172.31.254.1", ["172.31.254.4"])
    assert r[0]["preempt"] is True and r[0]["owner"] is False and r[0]["master_is_local"] is True


def test_parse_vrrp_brief_and_garbage():
    r = F.parse_vrrp_brief(VRRP)
    assert (r[0]["interface"], r[0]["group"], r[0]["state"], r[0]["master"], r[0]["preempt"]) == ("Vl3999", 2, "master", "172.31.254.1", True)
    assert r[1]["state"] == "backup" and r[1]["master"] == "10.0.0.9" and r[1]["virtual_ips"] == ["10.0.0.253"]
    assert F.parse_vrrp_brief("% Invalid input detected") == [] and F.parse_standby_brief("") == []


def border(state, proto="hsrp", group=1, active=None):
    d = {"protocol": proto, "state": state, "priority": 50}
    d["group" if proto == "hsrp" else "vrid"] = group
    d["active" if proto == "hsrp" else "master"] = active
    return d


SW = [{"protocol": "hsrp", "interface": "Vl3999", "group": 1, "state": "active"}]


def test_agreement_healthy_pair_is_silent():
    assert F.agreement(SW, [border("standby", active={"ip": "172.31.254.1"})], "172.31.254.1", "172.31.254.2") == []


def test_agreement_flags_split_brain_and_wrong_peer_and_deaf_border():
    assert "two actives" in F.agreement(SW, [border("active")], "172.31.254.1", "172.31.254.2")[0]["title"]
    assert "different active" in F.agreement(SW, [border("standby", active={"ip": "9.9.9.9"})], "172.31.254.1", "172.31.254.2")[0]["title"]
    assert "does not hear" in F.agreement(SW, [border("speak")], "172.31.254.1", "172.31.254.2")[0]["title"]


def test_agreement_border_missing_is_info_not_attention():
    r = F.agreement(SW, [], "172.31.254.1", "172.31.254.2")
    assert r[0]["severity"] == "info"


class T:
    def __init__(self, fail=False):
        self.fail = fail

    def run(self, cmd):
        if self.fail:
            raise RuntimeError("boom")
        return STANDBY if "standby" in cmd else VRRP


def rt(fail=False):
    return types.SimpleNamespace(device=lambda: types.SimpleNamespace(t=T(fail)))


def test_collect_reads_switch_and_border_snapshot(tmp_path, monkeypatch):
    nv = tmp_path / "neighbour-view"
    nv.mkdir()
    import time
    (nv / "fhrp.json").write_text(json.dumps({"taken_at": time.time(), "raw": {"hsrp": [border("standby", active={"ip": "172.31.254.1"})], "vrrp": []}}))
    monkeypatch.setenv("NETCLAW_EDGE_DATA", str(tmp_path))
    d = ext_fhrp.collect(rt())
    assert d["available"] and len(d["switch"]) == 4 and len(d["border"]) == 1 and d["switch_error"] is None
    assert not [i for i in ext_fhrp.ISSUES(d) if i["severity"] == "attention" and "group 1" in i["title"]]


def test_collect_failed_read_is_an_error_not_no_groups(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_EDGE_DATA", str(tmp_path))
    d = ext_fhrp.collect(rt(fail=True))
    assert d["switch"] == [] and "RuntimeError" in d["switch_error"] and "not exporting" in d["border_error"]


def test_exporter_writes_fhrp_json(tmp_path):
    import neighbour_export as N
    hs = types.SimpleNamespace(groups_view=lambda: [{"protocol": "hsrp", "group": 1, "state": "standby"}])

    async def none():
        return None, None, None

    async def fh():
        return hs, None
    ex = N.NeighbourExporter(none, tmp_path, get_fhrp=fh)
    assert "fhrp" in asyncio.run(ex.run_once())
    assert json.loads((tmp_path / "fhrp.json").read_text())["raw"]["hsrp"][0]["state"] == "standby"


def test_wrapped_vip_and_reused_groups():
    assert F.parse_vrrp_brief(VRRP)[0]["virtual_ips"] == ["172.31.254.253"]
    rows = F.parse_standby_brief(STANDBY)
    other = dict(border("active"), virtual_ip="172.31.50.3")
    assert all(a["severity"] == "info" for a in F.agreement(rows, [other], "1.1.1.1", "2.2.2.2"))


def test_stale_future_and_invalid_exports_do_not_vote(tmp_path):
    path = tmp_path / "fhrp.json"
    for stamp in (0, 250, "nan", None):
        path.write_text(json.dumps({"taken_at": stamp, "raw": {"hsrp": [border("active")], "vrrp": []}}))
        groups, age, err = ext_fhrp.border_groups({"NETCLAW_NEIGHBOUR_EXPORT_DIR": str(tmp_path)}, now=150)
        assert err and not groups
