"""Spec 9000: gNMI and Federation cards, their read-only routes, and the client-side dashboard layout controls."""
import json
import re
import urllib.error

from test_chat import setup
from test_edge_app import login


def signed(tmp_path):
    c, rt, gw = setup(tmp_path)
    login(c, "admin")
    return c, rt


def body(c):
    return c.get("/edge", headers={"host": "example.test"}).text


def test_routes_require_sign_in(tmp_path):
    c, rt, gw = setup(tmp_path)
    assert c.get("/edge/api/gnmi").status_code == 401
    assert c.get("/edge/api/federation").status_code == 401


def test_gnmi_without_a_feed_is_honest_and_200(tmp_path):
    c, rt = signed(tmp_path)
    rt.telemetry = None
    r = c.get("/edge/api/gnmi")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["reason"] and d["paths"]


def test_gnmi_reports_feed_facts(tmp_path):
    import time
    c, rt = signed(tmp_path)

    class T:
        latest = {"rfc7951:/x/interfaces/interface[name=Gi1/0/1]/statistics": {"value": 1, "at": time.time() - 5},
                  "interface[name=Gi1/0/2]/statistics": {"value": 2, "at": time.time() - 9},
                  "cpu": {"value": 3, "at": time.time() - 7}}
        last_error = None
        paths = ["a", "b"]
        interval = 10
    rt.telemetry = T()
    d = c.get("/edge/api/gnmi").json()
    assert d["available"] and d["interfaces_streaming"] == 2 and d["paths_with_data"] == 3
    assert d["paths"] == ["a", "b"] and d["age_s"] is not None and d["reason"] is None


def test_gnmi_feed_with_no_samples_says_why(tmp_path):
    c, rt = signed(tmp_path)

    class T:
        latest = {}
        last_error = "RuntimeError: boom"
        paths = ["a"]
        interval = 10
    rt.telemetry = T()
    d = c.get("/edge/api/gnmi").json()
    assert d["available"] and d["interfaces_streaming"] == 0 and "boom" in d["reason"] and d["last_update"] is None


def test_federation_without_a_daemon_is_200_available_false(tmp_path):
    c, rt = signed(tmp_path)
    r = c.get("/edge/api/federation")
    assert r.status_code == 200
    d = r.json()
    assert d["available"] is False and d["reason"] and d["peers"] == []


def test_federation_uses_the_snapshot(tmp_path, monkeypatch):
    import fed_status
    snap = {"available": True, "identity": "me", "cert_mode": "acme", "error": None,
            "peers": [{"identity": "p1", "display_name": "Peer", "state": "active", "channel_state": "down", "last_cause": "timeout",
                       "trust_model": "pinned", "verify_state": "ok", "granted": ["skill-a"], "in_flight_tasks": 0}]}
    monkeypatch.setattr(fed_status, "federation_snapshot", lambda env=None, get=None: snap)
    c, rt = signed(tmp_path)
    d = c.get("/edge/api/federation").json()
    assert d["identity"] == "me" and d["peers"][0]["last_cause"] == "timeout"


def test_federation_snapshot_failure_does_not_break_the_page(tmp_path, monkeypatch):
    import fed_status

    def boom(env=None, get=None):
        raise ValueError("x")
    monkeypatch.setattr(fed_status, "federation_snapshot", boom)
    c, rt = signed(tmp_path)
    r = c.get("/edge/api/federation")
    assert r.status_code == 200 and r.json()["available"] is False


def test_page_has_the_new_cards_and_buttons(tmp_path):
    c, rt = signed(tmp_path)
    t = body(c)
    for frag in ['id=gnmicard', 'id=fedcard', 'id=gnmirun', 'id=fedrun', 'class=ondemand id=gnmirun', 'class=ondemand id=fedrun',
                 "/edge/api/gnmi", "/edge/api/federation", "memberCall", "lockOthers"]:
        assert frag in t, frag
    # existing wiring untouched
    for frag in ["id=psirtrun", "id=cverun", "id=nbrun", "id=testrun", "id=secrun", "href=/chat/canvas", "href=/edge/viz"]:
        assert frag in t, frag


def test_new_anchors_do_not_reuse_the_stripped_hud_class(tmp_path):
    c, rt = signed(tmp_path)
    t = body(c)
    toolbar = t.split("id=ltool")[1].split("<main>")[0]
    assert "gohud" not in toolbar and "<a " not in toolbar


def test_layout_script_and_controls_present(tmp_path):
    c, rt = signed(tmp_path)
    t = body(c)
    for frag in ["nc.edge.layout.v1", "id=lk", "id=dy", "id=lreset", "function moveCard", "function dropOn", "function cycleSize", "function layApply",
                 "function layoutTick", "dragstart", "dragover", "drop", "data-mv", "updatedAt", "SPANS=['c4','c6','c8','c12']", "localStorage"]:
        assert frag in t, frag
    assert "try{const x=JSON.parse(localStorage" in t and "try{localStorage.setItem" in t     # a missing localStorage never breaks the page
    assert "LAY={locked:true" in t                                                         # locked by default: looks as today
    assert "canManual=()=>!LAY.locked&&!LAY.dynamic" in t                                  # dynamic and lock disable manual changes
