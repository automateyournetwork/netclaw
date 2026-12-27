"""The 'interfaces down that should be up' finding must not fire for ports nobody uses (a lab switch has dozens)."""
import catclaw_health as ch

NOW = 1_800_000_000.0
DOWN = {"oper": "if-oper-state-no-pass", "admin": "if-state-up"}


def build(ifs, hints=None):
    src = {"restconf": {"at": NOW, "interfaces": ifs}}
    if hints:
        src["interface_hints"] = hints
    v = ch.build(src, now=NOW)
    return v, next(c for c in v["checks"] if c["id"] == "interfaces")


def test_sixty_three_unused_ports_are_info_only_and_collapsed():
    ifs = {f"Gi1/0/{i}": dict(DOWN) for i in range(1, 64)}
    ifs["Te1/0/1"] = {"oper": "if-oper-state-ready", "admin": "if-state-up"}
    v, c = build(ifs)
    assert c["status"] == "ok" and v["status"] == "green"
    assert "63 unused ports are down, which is normal" in c["evidence"] and "should be up" not in c["headline"]
    assert "Gi1/0/1" not in c["evidence"]                       # collapsed into one line, not a list of 63


def test_one_unused_port_wording():
    _, c = build({"Gi1/0/1": dict(DOWN)})
    assert "1 unused port is down, which is normal" in c["evidence"]


def test_ports_that_look_in_use_still_warn():
    for extra in ({"description": "to server"}, {"in_octets": "1200"}, {"out_octets": 5}):
        v, c = build({"Gi1/0/1": {**DOWN, **extra}, "Gi1/0/2": dict(DOWN)})
        assert c["status"] == "warn" and v["status"] == "yellow", extra
        assert "Gi1/0/1" in c["evidence"] and "Gi1/0/2" not in c["evidence"].split(";")[0] and "1 unused port is down, which is normal" in c["evidence"]
    for hint in ({"neighbour": True}, {"recent_down": True}):
        v, c = build({"Gi1/0/1": dict(DOWN), "Gi1/0/2": dict(DOWN)}, {"Gi1/0/1": hint})
        assert c["status"] == "warn" and "Gi1/0/1" in c["evidence"], hint


def test_zero_counters_and_empty_description_are_not_in_use():
    _, c = build({"Gi1/0/1": {**DOWN, "description": "  ", "in_octets": "0", "out_octets": 0}})
    assert c["status"] == "ok"


def test_hints_from_cdp_cache_and_events(tmp_path):
    import card_ext, time
    from events import EventStore

    class RT:
        events = EventStore()
    rt = RT()
    card_ext._CACHE["cdp"] = (time.time(), {"neighbors": [{"local": "Gi1/0/3", "device": "sw2"}]})
    try:
        rt.events.add({"received_at": time.time(), "source_feed": "restconf", "severity": 4, "severity_name": "warning", "category": "restconf-poll",
                       "component": "Gi1/0/5", "message": "Interface Gi1/0/5 oper-status if-oper-state-ready -> if-oper-state-no-pass (polled)",
                       "time_uncertain": False, "dedup_hash": "a"})
        rt.events.add({"received_at": time.time(), "source_feed": "restconf", "severity": 5, "severity_name": "notice", "category": "restconf-poll",
                       "component": "Gi1/0/6", "message": "Interface Gi1/0/6 oper-status if-oper-state-no-pass -> if-oper-state-ready (polled)",
                       "time_uncertain": False, "dedup_hash": "b"})
        h = ch.interface_hints(rt, ["Gi1/0/3", "Gi1/0/5", "Gi1/0/6", "Gi1/0/9"])
    finally:
        card_ext._CACHE.pop("cdp", None)
    assert h["Gi1/0/3"].get("neighbour") and h["Gi1/0/5"].get("recent_down")
    assert not h["Gi1/0/6"] and not h["Gi1/0/9"]               # coming UP is not 'went down'; no evidence is no hint
