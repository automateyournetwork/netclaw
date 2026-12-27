"""Offline regressions for the IOx memory budget, sign-in lifetime and protocol reporting."""
import threading
from types import SimpleNamespace

import pytest

import auth
import device
import events
import flowstore
import listeners
import member_delegate as md
import metrics
import protocols
import routing_internal as ri
import viz_app
from test_risk_warm import Env


def test_delegations_release_served_answers_and_bound_cache():
    now = [100]
    d = md.Delegator({}, router=lambda req, timeout: {"ok": True, "text": "VERDICT: pass"}, clock=lambda: now[0])
    for i in range(64):
        assert d.run("pyats", "parse", {"command": f"show vlan id {i + 1}"})["ok"]
    assert not d._jobs and not d._cache
    for i in range(64):
        d.run("netbox", "device", {"name": f"switch-{i}"})
    assert len(d._cache) == md.MAX_CACHE
    now[0] += 901
    d.run("pyats", "health")
    assert len(d._cache) == 1


def test_queue_pressure_preserves_pending_work(monkeypatch):
    monkeypatch.setattr(md, "MAX_RUNNING", 1)
    release = threading.Event()
    calls = []

    def route(req, timeout):
        calls.append(req)
        release.wait(5)
        return {"ok": True, "text": "VERDICT: pass"}

    d = md.Delegator({}, router=route, wait_s=0)
    try:
        assert d.run("netbox", "snapshot")["pending"]
        assert d.run("netbox", "device")["code"] == "member_busy"
    finally:
        release.set()
    d.wait_s = 5
    assert d.run("netbox", "snapshot")["ok"] and len(calls) == 1


def test_bad_shape_finishes_and_untrusted_parameters_stay_out_of_prompts():
    d = md.Delegator({}, router=lambda *args: None)
    assert d.run("netbox", "snapshot")["code"] == "invalid_reply"
    for m, a, b in [("netbox", "snapshot", {"name": "bad name"}), ("cve", "check", {"release": "bad release"}),
                    ("pyats", "parse", {"command": "show version | redirect file"})]:
        assert d.run(m, a, b)["code"] == "bad_request"


def test_unknown_budget_stops_cold_wake():
    env = Env()
    env.w.mem_fn = lambda: (None, None)
    assert env.w.wake("pyats")["error"] == "memory_unknown" and not env.procs


def test_critical_survives_full_event_buffer_and_window_stays_bounded():
    s = events.EventStore(capacity=1, rate_limit=3)
    assert s.add(events.normalize_syslog("<2>critical"))
    for _ in range(100):
        assert not s.add(events.normalize_syslog("<7>debug"))
    assert len(s._window) == 7 and s.search()[0]["severity"] == 2 and s.search(limit=0) == []
    assert events.normalize_syslog("%SYS-9-TEST: bad")["severity"] == 6


def test_idle_flow_retention_and_template_size():
    t = [1000]
    store = flowstore.FlowStore(clock=lambda: t[0])
    store._add({"bytes": 1}, "fixture", t[0])
    t[0] += 301
    assert store.recent_raw() == [] and store.health()["sealed_entries"]
    t[0] += 86400
    assert not store.health()["sealed_entries"] and not store.sealed
    with pytest.raises(ValueError):
        store.decoder._fields(b"", 0, flowstore.MAX_TEMPLATE_FIELDS + 1, True)
    store.decoder.decode(bytes(16), "invalid")
    assert not store.decoder.exporters


def test_full_ring_aligned_after_wrap():
    ring = metrics.RingStore(3)
    for i in range(5):
        ring.push(i, {"if:Gi1:rx_bps": i, "if:Gi2:rx_bps": None if i == 3 else i})
    assert ring.interface_window("rx_bps", 3) == ([3, 4], {"Gi1": [3, 4], "Gi2": [None, 4]})


def test_failed_cef_never_implies_missing_routes():
    rows = "10.0.0.0/24 a\n10.0.1.0/24 b\n"
    for reply in (rows, "% Invalid input", ""):
        v = ri.InternalReader(lambda cmd: reply if cmd == "show ip cef" else "O 10.0.0.0/24 [110/1] via x", cef_limit=1)
        result = v.read_all(["ospf"])["ospf"]
        assert result["fib"] is None and result["errors"]


def test_bgp_admin_idle_and_zero_prefix_peers():
    text = "  192.0.2.1 4 65001 0 0 1 0 0 never Idle (Admin)\r\n192.0.2.2 4 65002 1 1 1 0 0 00:10:30 0\n"
    for rows in (ri.parse_bgp_summary(text)["neighbours"], protocols.parse_bgp(text)):
        assert [x["up"] for x in rows] == [False, True]
        assert rows[0]["state"] == "Idle (Admin)"


def test_cli_limits_reject_partial_read(monkeypatch):
    monkeypatch.setattr(device, "MAX_CLI_BYTES", 3)
    with pytest.raises(device.DeviceError, match="incomplete"):
        device._receive(SimpleNamespace(recv=lambda n: b"test"), bytearray())


def test_stream_hard_expiry_and_passive_reads():
    now = [100]
    sessions = auth.SessionStore(clock=lambda: now[0])
    rt = SimpleNamespace(sessions=sessions)
    token = sessions.create("u", 1, "read", "local")
    rec = sessions.get(token)
    rec["until"] = 120
    now[0] = 110
    assert viz_app.session_alive(rt, token) and rec["last"] == 100
    assert not viz_app.session_alive(rt, token[:-1] + "!")
    now[0] = 120
    assert not viz_app.session_alive(rt, token)
    sessions.create("u", 1, "read", "local")
    now[0] += 901
    sessions.create("u", 1, "read", "local")
    assert len(sessions._sessions) == 1


def test_feed_stops_and_joins_without_touching_network():
    feed = listeners.TelemetryFeed("", "", "", [], events.FeedRegistry())
    feed.stop()
    feed.start()
    feed.join(2)
    assert not feed.is_alive()


def test_tunnel_slow_reader_has_reserved_eof_and_failed_open_releases_slot():
    import asyncio
    import tunnel

    async def run():
        st = tunnel._Stream()
        for _ in range(tunnel.QUEUE_CHUNKS):
            assert st.offer(b"x")
        assert not st.offer(b"too much")
        st.finish()
        assert st.q.qsize() == tunnel.QUEUE_CHUNKS + 1
        for _ in range(tunnel.QUEUE_CHUNKS):
            assert st.q.get_nowait() == b"x"
        assert st.q.get_nowait() is None
        hub = tunnel.TunnelHub("fixture")

        async def fail(data):
            raise ConnectionError

        hub.ws = SimpleNamespace(send_bytes=fail)
        with pytest.raises(ConnectionError):
            await hub.open("fixture.invalid", 443)
        assert not hub.streams
    asyncio.run(run())


def test_event_text_budget_expires_and_releases_bytes():
    now = [100]
    store = events.EventStore(clock=lambda: now[0], payload_budget=4096, retention_s=60)
    for i in range(20):
        assert store.add(events.normalize_syslog(f"<3>{i} " + "x" * 1024, received_at=now[0]))
    assert 0 < store.stats()["payload_bytes"] <= 4096 and store.stats()["stored"] < 4
    assert not store.add(events.normalize_syslog("<3>" + "x" * 8192))
    now[0] += 61
    assert store.search() == [] and store.stats()["payload_bytes"] == 0
