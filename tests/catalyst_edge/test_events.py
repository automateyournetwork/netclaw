import time
from events import normalize_syslog, EventStore, FeedRegistry


def test_normalize_cisco_line():
    e = normalize_syslog("<189>123: %LINK-3-UPDOWN: Interface GigabitEthernet1/0/5, changed state to down")
    assert e["severity"] == 3 and e["category"] == "link" and e["component"] == "GigabitEthernet1/0/5"
    assert e["time_uncertain"] is True


def test_normalize_plain_pri():
    assert normalize_syslog("<14>hello")["severity"] == 6


class Clock:
    t = 1000.0
    def __call__(self): return self.t


def ev(sev, text="x", at=None):
    return {"received_at": at or time.time(), "severity": sev, "message": text, "component": None}


def test_retention_24h():
    c = Clock(); s = EventStore(clock=c)
    s.add(ev(6, "old", c.t))
    c.t += 86400 + 5
    s.add(ev(6, "new", c.t))
    assert [e["message"] for e in s.search()] == ["new"]


def test_overload_sheds_low_severity_never_critical():
    c = Clock(); s = EventStore(clock=c, rate_limit=10)
    kept_crit = 0
    for i in range(100):
        s.add(ev(7, f"debug{i}", c.t))
        if s.add(ev(2, f"crit{i}", c.t)):
            kept_crit += 1
    assert kept_crit == 100
    st = s.stats()
    assert st["shed_count"] > 0 and st["shed_floor"] is not None


def test_capacity_drops_least_severe_first():
    c = Clock(); s = EventStore(clock=c, capacity=3, rate_limit=10**6)
    for sev in (7, 2, 6):
        s.add(ev(sev, f"s{sev}", c.t))
    s.add(ev(1, "new", c.t))
    msgs = {e["message"] for e in s.search()}
    assert "s2" in msgs and "new" in msgs and "s7" not in msgs
    assert s.stats()["shed_count"] == 1


def test_feed_gap_detection():
    c = Clock(); f = FeedRegistry(clock=c)
    f.register("telemetry", "telemetry", 10); f.seen("telemetry")
    c.t += 15
    assert f.status()["telemetry"]["status"] == "ok"
    c.t += 10
    st = f.status()["telemetry"]
    assert st["status"] == "stalled" and st["gaps"] == 1
    f.seen("telemetry")
    assert f.status()["telemetry"]["status"] == "ok"


def test_trap_parse_linkdown():
    from listeners import parse_trap, trap_event
    # SNMPv2c trap: community "public", snmpTrapOID = linkDown, ifIndex.5 = 5
    def tlv(t, v): return bytes([t, len(v)]) + v
    def oid(s):
        p = [int(x) for x in s.split(".")]; b = bytes([p[0] * 40 + p[1]])
        for n in p[2:]:
            seg = [n & 0x7F]; n >>= 7
            while n: seg.insert(0, (n & 0x7F) | 0x80); n >>= 7
            b += bytes(seg)
        return b
    vb1 = tlv(0x30, tlv(0x06, oid("1.3.6.1.6.3.1.1.4.1.0")) + tlv(0x06, oid("1.3.6.1.6.3.1.1.5.3")))
    vb2 = tlv(0x30, tlv(0x06, oid("1.3.6.1.2.1.2.2.1.1.5")) + tlv(0x02, bytes([5])))
    pdu = tlv(0xA7, tlv(0x02, b"\x01") + tlv(0x02, b"\x00") + tlv(0x02, b"\x00") + tlv(0x30, vb1 + vb2))
    msg = tlv(0x30, tlv(0x02, b"\x01") + tlv(0x04, b"public") + pdu)
    p = parse_trap(msg)
    assert p and p["version"] == 1
    e = trap_event(p, "10.10.20.181")
    assert e["severity"] == 3 and "linkDown" in e["message"] and e["component"] == "ifIndex 5"
    assert parse_trap(b"garbage") is None


def test_telemetry_client_sends_no_qos_marking_and_records_errors(monkeypatch):
    """IOS XE rejects any QoS marking in a subscription; a failure must be visible, not swallowed."""
    import sys, types
    from listeners import TelemetryFeed
    from events import FeedRegistry
    seen = {}

    class Fake:
        def __init__(self, **kw): seen.update(kw)
    fake = types.ModuleType("pygnmi.client"); fake.gNMIclient = Fake
    monkeypatch.setitem(sys.modules, "pygnmi", types.ModuleType("pygnmi"))
    monkeypatch.setitem(sys.modules, "pygnmi.client", fake)
    feed = TelemetryFeed("h", "u", "p", ["/x"], FeedRegistry())
    feed._client()
    assert seen["no_qos_marking"] is True and seen["skip_verify"] is True
    assert feed.last_error is None


def test_restconf_poller_reads_state_and_emits_events_on_change():
    from listeners import RestconfPoller
    from events import FeedRegistry, EventStore
    state = {"oper": "if-oper-state-ready"}

    class Resp:
        def __init__(s, j): s.j = j
        def raise_for_status(s): pass
        def json(s): return s.j

    class Http:
        def get(self, url):
            if "cpu-oper" in url: return Resp({"Cisco-IOS-XE-process-cpu-oper:cpu-utilization": {"five-seconds": 3, "one-minute": 2, "five-minutes": 1}})
            if "memory-oper" in url: return Resp({"Cisco-IOS-XE-memory-oper:memory-statistic": [{"name": "Processor", "total-memory": "1000", "used-memory": "250"}]})
            if "environment" in url: return Resp({"Cisco-IOS-XE-environment-oper:environment-sensor": [{"name": "Inlet", "current-reading": 60, "sensor-units": "celsius", "state": "Critical"}]})
            return Resp({"Cisco-IOS-XE-interfaces-oper:interface": [{"name": "Gi1/0/1", "oper-status": state["oper"], "admin-status": "if-state-up"}]})

    reg, ev = FeedRegistry(), EventStore()
    p = RestconfPoller("https://x/restconf", "u", "p", reg, ev, client=Http())
    p.poll_once(Http()); state["oper"] = "if-oper-state-no-pass"; p.poll_once(Http())
    assert p.latest["cpu"]["five-seconds"] == 3 and p.latest["memory"]["used_pct"] == 25.0
    msgs = [e["message"] for e in ev.search(limit=20)]
    assert any("Gi1/0/1 oper-status if-oper-state-ready -> if-oper-state-no-pass" in m for m in msgs)
    assert any("Temperature sensor Inlet" in m for m in msgs)
    assert reg.status()["restconf"]["status"] == "ok"


def test_cve_verdict_is_clear(monkeypatch):
    import members, httpx

    def fake(kev, nvd_items):
        class R:
            def __init__(s, code, js): s.status_code, s._j = code, js
            def json(s): return s._j
        class C:
            def __enter__(s): return s
            def __exit__(s, *a): return False
            def get(s, url, params=None):
                return R(200, {"vulnerabilities": nvd_items}) if "nvd" in url else R(200, {"vulnerabilities": kev})
        return lambda env, timeout=40: C()
    kev = [{"cveID": "CVE-X", "vendorProject": "Cisco", "product": "IOS XE", "vulnerabilityName": "n", "dateAdded": "2024-01-01"}]
    monkeypatch.setattr(members, "_client", fake(kev, []))
    r = members.cve_check({}, "26.02.01")
    assert r["status"] == "healthy" and "26.02.01" in r["verdict"] and r["release"].endswith("(NVD: 26.2.1)")
    item = {"cve": {"id": "CVE-X", "descriptions": [{"lang": "en", "value": "d"}], "metrics": {}}}
    monkeypatch.setattr(members, "_client", fake(kev, [item]))
    assert members.cve_check({}, "26.02.01")["status"] == "attention"
