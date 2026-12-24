"""Edge live-telemetry maths, ring buffer and sampler (spec 9000). Offline: the switch is a fake callable / httpx MockTransport."""
import json
import math
import random
import threading
import time

import httpx
import pytest

import metrics
from metrics import (COUNTERS, IfaceTracker, RestconfBulk, RingStore, Sampler, counter_delta, interface_rows, parse_speed_bps, parse_uint)

G = 10**9


def stats(**kw):
    base = {k: 0 for k in COUNTERS}
    base.update(kw)
    return base


def iface(name="GigabitEthernet1/0/1", oper="if-oper-state-ready", speed="1000000000", disc="2026-01-01T00:00:00+00:00", **counters):
    st = {k: str(v) for k, v in stats(**counters).items()}      # RESTCONF sends uint64 as strings
    st["discontinuity-time"] = disc
    return {"name": name, "interface-type": "iana-iftype-ethernet-csmacd", "oper-status": oper, "admin-status": "if-state-up", "speed": speed, "statistics": st}


def reply(*ifs):
    return {"Cisco-IOS-XE-interfaces-oper:interface": list(ifs)}


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


# ------------------------------------------------------------------------------------------------ parsing
def test_parsers():
    assert parse_uint("18446744073709551615") == 2**64 - 1 and parse_uint(7) == 7
    assert parse_uint(None) is None and parse_uint("x") is None and parse_uint(-1) is None and parse_uint(True) is None
    assert parse_speed_bps("1000000000") == G and parse_speed_bps("speed-10gb") == 10 * G and parse_speed_bps("speed-100mb") == 100 * 10**6
    assert parse_speed_bps("speed-25gb") == 25 * G and parse_speed_bps("unknown") is None and parse_speed_bps(None) is None


def test_only_ports_are_listed_and_capped():
    raw = reply(iface("Vlan1"), iface("Loopback0"), iface("GigabitEthernet1/0/2"), iface("GigabitEthernet1/0/1"), iface("TenGigabitEthernet1/1/1"))
    assert [r["name"] for r in interface_rows(raw)] == ["GigabitEthernet1/0/1", "GigabitEthernet1/0/2", "TenGigabitEthernet1/1/1"]
    many = reply(*[iface(f"GigabitEthernet1/0/{i}") for i in range(1, 300)])
    assert len(interface_rows(many)) == metrics.MAX_IFACES
    assert interface_rows({"junk": 1}) == [] and interface_rows(None) == []


def test_missing_counters_stay_none_not_zero():
    raw = reply({"name": "GigabitEthernet1/0/1", "oper-status": "if-oper-state-ready", "statistics": {"in-octets": "5"}})
    c = interface_rows(raw)[0]["counters"]
    assert c["in-octets"] == 5 and c["out-octets"] is None and c["in-crc-errors"] is None


# ------------------------------------------------------------------------------------------------ rate maths
def test_delta_plain_wrap_reset_implausible():
    assert counter_delta(100, 250, 64) == (150, "ok")
    assert counter_delta(2**32 - 100, 50, 32) == (150, "wrap")                 # 32-bit wrap
    assert counter_delta(2**64 - 10, 5, 64) == (15, "wrap")                    # 64-bit wrap
    assert counter_delta(5_000_000_000, 10, 64) == (None, "reset")             # clear counters on a 64-bit counter is never a wrap
    assert counter_delta(1000, 10, 32) == (None, "reset")                      # small counter that fell: reset, not a 4-billion spike
    assert counter_delta(2**32 - 100, 10**9, 32, max_delta=1000)[1] != "ok"    # growth beyond the line rate is not believed
    assert counter_delta(2**32 - 100, 50, 32, max_delta=100) == (None, "reset")  # a wrap that implies an impossible rate is a reset
    assert counter_delta(0, 5000, 64, max_delta=1000) == (None, "implausible")


def test_rate_uses_real_elapsed_time_not_nominal():
    tr = IfaceTracker()
    c0 = stats(**{"in-octets": 1000, "out-octets": 0, "in-unicast-pkts": 10})
    assert tr.update(100.0, c0, "d", G, 10) == (None, "baseline")
    c1 = stats(**{"in-octets": 1000 + 12_500_000, "out-octets": 0, "in-unicast-pkts": 10 + 1200})
    r, note = tr.update(112.0, c1, "d", G, 10)       # 12 s elapsed although the nominal interval is 10 s
    assert note == "ok"
    assert r["rx_bps"] == pytest.approx(12_500_000 * 8 / 12)
    assert r["rx_pps"] == pytest.approx(100.0)
    assert r["util_pct"] == pytest.approx(r["rx_bps"] / G * 100)
    assert r["tx_bps"] == 0


def test_counter_reset_drops_one_sample_then_recovers():
    tr = IfaceTracker()
    tr.update(0, stats(**{"in-octets": 9_000_000_000}), "d", G, 10)
    r, note = tr.update(10, stats(**{"in-octets": 100}), "d", G, 10)      # clear counters
    assert r is None and "reset" in note
    r, note = tr.update(20, stats(**{"in-octets": 100 + 1_250_000}), "d", G, 10)
    assert note == "ok" and r["rx_bps"] == pytest.approx(1_000_000)


def test_discontinuity_time_change_rebaselines():
    tr = IfaceTracker()
    tr.update(0, stats(**{"in-octets": 5}), "boot-1", G, 10)
    r, note = tr.update(10, stats(**{"in-octets": 5 + 10**6}), "boot-2", G, 10)    # reload: counters may even have grown past the old value
    assert r is None and "discontinuity" in note
    assert tr.update(20, stats(**{"in-octets": 5 + 2 * 10**6}), "boot-2", G, 10)[1] == "ok"


def test_missed_samples_are_gaps_not_averaged_rates():
    tr = IfaceTracker()
    tr.update(0, stats(**{"in-octets": 0}), "d", G, 10)
    r, note = tr.update(500, stats(**{"in-octets": 10**9}), "d", G, 10)           # 50 intervals later
    assert r is None and "gap" in note
    assert tr.update(510, stats(**{"in-octets": 10**9 + 125_000}), "d", G, 10)[1] == "ok"


def test_readings_too_close_keep_the_older_baseline():
    tr = IfaceTracker()
    tr.update(0, stats(**{"in-octets": 0}), "d", G, 10)
    r, note = tr.update(0.5, stats(**{"in-octets": 100}), "d", G, 10)
    assert r is None and "close" in note
    r, note = tr.update(10, stats(**{"in-octets": 1_250_000}), "d", G, 10)       # still measured from t=0
    assert note == "ok" and r["rx_bps"] == pytest.approx(1_000_000)


def test_32bit_error_counter_wrap_and_speed_ceiling():
    tr = IfaceTracker()
    tr.update(0, stats(**{"in-errors": 2**32 - 20}), "d", G, 10)
    r, _ = tr.update(10, stats(**{"in-errors": 30}), "d", G, 10)
    assert r["err_ps"] == pytest.approx(5.0)
    tr = IfaceTracker()                                                          # octets cannot grow faster than the link allows
    tr.update(0, stats(**{"in-octets": 0}), "d", G, 10)
    r, note = tr.update(10, stats(**{"in-octets": 10**12}), "d", G, 10)
    assert r is None and "reset" in note


def test_never_negative_never_a_spike_property():
    rnd = random.Random(7)
    for _ in range(300):
        tr, t, v = IfaceTracker(), 0.0, rnd.choice([0, 10**6, 2**32 - 5, 2**63])
        speed = rnd.choice([None, G, 10 * G])
        for _ in range(30):
            t += rnd.choice([0.1, 3, 10, 10, 11.5, 40, 200])
            v = rnd.choice([v + rnd.randint(0, 10**7), v + rnd.randint(0, 10**12), rnd.randint(0, 2**64 - 1), 0, v])
            r, _ = tr.update(t, stats(**{"in-octets": v, "out-octets": v // 2, "in-errors": v % 2**32}), rnd.choice(["a", "a", "a", "b"]), speed, 10)
            if r is None:
                continue
            for k, x in r.items():
                assert x is None or (x >= 0 and math.isfinite(x)), (k, x)
            if speed and r["rx_bps"] is not None:
                assert r["rx_bps"] <= speed * 1.5 + 1                     # never above 1.5 x line rate


def test_util_capped_at_100():
    assert metrics.derive({"in-octets": 10**9}, G)["util_pct"] == 100.0       # 8 Gbit/s on a 1G link cannot be shown as 800 %
    assert metrics.derive({"in-octets": 1}, None)["util_pct"] is None


# ------------------------------------------------------------------------------------------------ ring buffer
def test_ring_wraps_and_keeps_order():
    r = RingStore(5)
    for i in range(12):
        r.push(100.0 + i, {"a": float(i)})
    t, v = r.window("a")
    assert t == [107.0, 108.0, 109.0, 110.0, 111.0] and v == [7.0, 8.0, 9.0, 10.0, 11.0]
    assert r.window("a", since=110)[1] == [10.0, 11.0] and r.window("nope") == ([], [])


def test_ring_nan_becomes_none_and_missing_keys_are_gaps():
    r = RingStore(4)
    r.push(1, {"a": 1.0, "b": 2.0})
    r.push(2, {"a": None})
    r.push(3, {"a": float("nan"), "b": float("inf")})
    assert r.window("a")[1] == [1.0, None, None] and r.window("b")[1] == [2.0, None, None]


def test_ring_series_cap_and_pruning():
    r = RingStore(4, max_series=3)
    r.push(1, {f"k{i}": 1.0 for i in range(10)})
    assert len(r.series) == 3 and r.dropped_series == 7
    r2 = RingStore(3)
    r2.push(0, {"gone": 1.0})
    for i in range(5):
        r2.push(i + 1, {"here": 1.0})
    assert "gone" not in r2.series and "here" in r2.series


def test_memory_budget_under_8mb_worst_case():
    worst = Sampler(lambda: {}, interval_s=5)               # 1 h at the minimum interval, every series slot used
    assert worst.store.capacity <= metrics.MAX_POINTS
    assert worst.store.byte_budget() < 4 * 1024 * 1024
    for i in range(worst.store.max_series + 50):
        worst.store.series[f"k{i}"] = None if False else __import__("array").array("f", [0.0]) * worst.store.capacity if i < worst.store.max_series else None
    real = sum(a.itemsize * len(a) for a in worst.store.series.values() if a is not None) + worst.store.t.itemsize * len(worst.store.t)
    assert real == worst.store.byte_budget() < 8 * 1024 * 1024
    default = Sampler(lambda: {})
    assert default.store.capacity == math.ceil(3600 / 10) + 2


def test_interval_is_clamped_5_to_60():
    assert Sampler(lambda: {}, interval_s=1).interval == 5 and Sampler(lambda: {}, interval_s=999).interval == 60


# ------------------------------------------------------------------------------------------------ sampler
def make_sampler(fetch, **kw):
    mono, wall = Clock(500.0), Clock(1_700_000_000.0)
    s = Sampler(fetch, mono=mono, wall=wall, **kw)
    return s, mono, wall


def test_sample_rates_and_history_end_to_end():
    state = {"n": 0}

    def fetch():
        state["n"] += 1
        return reply(iface("GigabitEthernet1/0/1", **{"in-octets": 1000 + state["n"] * 1_250_000, "in-unicast-pkts": state["n"] * 1000}),
                     iface("GigabitEthernet1/0/2", oper="if-oper-state-no-pass"))
    s, mono, wall = make_sampler(fetch)
    s1 = s.sample_once()
    assert s1["source"]["interfaces"] == "restconf" and s1["interfaces"][0]["rates"]["rx_bps"] is None and s1["interfaces"][0]["note"] == "baseline"
    mono.t += 10
    wall.t += 10
    s2 = s.sample_once()
    p1 = s2["interfaces"][0]
    assert p1["rates"]["rx_bps"] == pytest.approx(1_000_000) and p1["up"] and not s2["interfaces"][1]["up"]
    assert p1["counters"]["in-octets"] == 1000 + 2 * 1_250_000
    h = s.history("rx_bps", "GigabitEthernet1/0/1")
    assert h["exists"] and h["v"] == [None, 1_000_000.0] and h["unit"] == "bit/s"
    assert s.history_all("rx_bps")["series"]["GigabitEthernet1/0/1"] == [None, 1_000_000.0]
    assert s.requests == 2 == state["n"]                    # exactly ONE bulk request per sample


def test_failed_read_is_no_data_with_a_reason_and_never_a_rate_across_the_hole():
    ok = {"v": True, "n": 0}

    def fetch():
        if not ok["v"]:
            raise httpx.ConnectError("refused")
        ok["n"] += 1
        return reply(iface(**{"in-octets": ok["n"] * 10**6}))
    s, mono, wall = make_sampler(fetch)
    s.sample_once()
    mono.t += 10
    wall.t += 10
    ok["v"] = False
    bad = s.sample_once()
    assert not bad["status"]["ok"] and "RESTCONF read failed" in bad["status"]["error"] and bad["interfaces"] == []
    ok["v"] = True
    mono.t += 10
    wall.t += 10
    after = s.sample_once()
    assert after["interfaces"][0]["rates"]["rx_bps"] is None and after["interfaces"][0]["note"] == "baseline"


def test_vitals_are_reused_not_repolled_and_stale_means_no_data():
    wall_now = 1_700_000_000.0
    latest = {"at": wall_now - 5, "cpu": {"five-seconds": 3, "one-minute": 4, "five-minutes": 5}, "memory": {"used_pct": 41.5},
              "temperature": [{"name": "Inlet", "reading": 31, "state": "Normal"}, {"name": "Hot", "reading": 47, "state": "Normal"}]}
    s, mono, wall = make_sampler(lambda: reply(iface()), vitals=lambda: latest)
    v = s.sample_once()["vitals"]
    assert v["cpu"]["five-minutes"] == 5 and v["memory"]["used_pct"] == 41.5 and v["temperature"]["max"] == 47 and v["reason"] is None
    latest["at"] = wall_now - 600
    v = s.sample_once()["vitals"]
    assert v["cpu"] == {} and v["temperature"]["max"] is None and "old" in v["reason"]
    assert s.history("cpu_5m")["v"] == [5.0, None]
    s2, *_ = make_sampler(lambda: reply(iface()), vitals=lambda: {})
    assert "no RESTCONF poll" in s2.sample_once()["vitals"]["reason"]


def test_event_rates_by_severity():
    calls = []

    def events(since, until):
        calls.append((since, until))
        return {"crit": 0, "err": 5, "warn": 0, "notice": 10, "info": 0}
    s, mono, wall = make_sampler(lambda: reply(iface()), events=events)
    assert s.sample_once()["events"]["rate"] is None            # first sample has no window: no rate, with a reason
    wall.t += 10
    ev = s.sample_once()["events"]
    assert ev["rate"]["err"] == 0.5 and ev["rate"]["notice"] == 1.0 and calls == [(1_700_000_000.0, 1_700_000_010.0)]
    assert s.history("ev_err")["v"] == [None, 0.5]


def test_telemetry_feed_preferred_and_switch_not_touched():
    n = {"fetch": 0}

    def fetch():
        n["fetch"] += 1
        return reply(iface())
    feed = {"rows": [{"name": "GigabitEthernet1/0/1", "kind": "", "oper": "x", "up": True, "admin": "", "speed_bps": None, "t": 100.0, "disc": None,
                      "counters": {k: (0 if k != "in-octets" else 0) for k in COUNTERS}}], "note": "gnmi live"}
    s, mono, wall = make_sampler(fetch, telemetry=lambda: feed)
    a = s.sample_once()
    feed["rows"][0] = {**feed["rows"][0], "t": 110.0, "counters": {**feed["rows"][0]["counters"], "in-octets": 1_250_000}}
    b = s.sample_once()
    assert a["source"]["interfaces"] == "gnmi" == b["source"]["interfaces"] and n["fetch"] == 0 and s.requests == 0
    assert b["interfaces"][0]["rates"]["rx_bps"] == pytest.approx(1_000_000) and b["source"]["telemetry"] == "gnmi live"
    feed.clear()                                                # feed goes away: back to RESTCONF, trackers re-baselined (different clocks)
    c = s.sample_once()
    assert c["source"]["interfaces"] == "restconf" and n["fetch"] == 1 and c["interfaces"][0]["rates"]["rx_bps"] is None


def test_unwatched_sampler_never_polls_and_idles_out():
    n = {"c": 0}

    def fetch():
        n["c"] += 1
        return reply(iface())
    s = Sampler(fetch, interval_s=5, idle_after_s=0.4, min_interval_s=0.05)
    s.interval = 0.05                                            # fast clock for the test only (the public clamp is 5..60 s)
    time.sleep(0.3)
    assert n["c"] == 0 and not s.running() and not s.watched()  # nobody ever looked: not one request to the switch
    s.touch()
    time.sleep(0.25)
    assert n["c"] >= 2 and s.running()
    time.sleep(0.9)                                              # nobody for > idle_after_s
    assert not s.running() and not s.watched()
    seen = n["c"]
    time.sleep(0.3)
    assert n["c"] == seen                                        # stopped polling
    s.touch()                                                    # a viewer comes back: it restarts
    time.sleep(0.2)
    assert n["c"] > seen
    s.stop()


def test_open_stream_keeps_it_watched_and_close_starts_the_idle_clock():
    s = Sampler(lambda: reply(iface()), idle_after_s=0.2, min_interval_s=0.05, interval_s=5)
    s.interval = 0.05
    s.stream_opened()
    time.sleep(0.5)
    assert s.watched() and s.running()
    s.stream_closed()
    time.sleep(0.6)
    assert not s.watched()
    s.stop()


def test_sampler_survives_a_source_that_raises():
    s, *_ = make_sampler(lambda: reply(iface()), box=lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        s.sample_once()                                          # sample_once itself reports; the thread loop turns it into last_error
    s2 = Sampler(lambda: reply(iface()), box=lambda: (_ for _ in ()).throw(RuntimeError("boom")), interval_s=5, min_interval_s=0.05, idle_after_s=1)
    s2.interval = 0.05
    s2.touch()
    time.sleep(0.3)
    assert s2.errors >= 2 and "RuntimeError" in s2.last_error and s2.running()
    s2.stop()


def test_subscribers_get_each_sample_and_bad_ones_do_not_break_it():
    got = []
    s, *_ = make_sampler(lambda: reply(iface()))
    s.subscribers += [lambda x: (_ for _ in ()).throw(RuntimeError()), got.append]
    s.sample_once()
    assert len(got) == 1 and got[0]["seq"] == 1


# ------------------------------------------------------------------------------------------------ RESTCONF client
def test_bulk_client_one_request_per_sample_and_fields_fallback_once():
    seen = []

    def handler(req: httpx.Request):
        seen.append(str(req.url))
        if "fields=" in str(req.url):
            return httpx.Response(400, json={"error": "bad fields"})
        return httpx.Response(200, json=reply(iface()))
    b = RestconfBulk("https://sw/restconf", ("u", "p"), client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert b()["Cisco-IOS-XE-interfaces-oper:interface"]
    assert len(seen) == 2 and "fields=" in seen[0] and "fields=" not in seen[1] and b.fields_note
    seen.clear()
    b()
    b()
    assert len(seen) == 2 and all("fields=" not in u for u in seen)          # remembered: one request per sample from now on
    assert seen[0].startswith("https://sw/restconf/data/Cisco-IOS-XE-interfaces-oper:interfaces/interface")


def test_bulk_client_with_fields_is_exactly_one_request_and_http_errors_raise():
    seen = []
    b = RestconfBulk("https://sw/restconf", ("u", "p"), client=httpx.Client(transport=httpx.MockTransport(
        lambda r: (seen.append(r), httpx.Response(200, json=reply(iface())))[1])))
    b()
    assert len(seen) == 1 and seen[0].method == "GET" and seen[0].url.params["fields"] == metrics.RC_FIELDS
    bad = RestconfBulk("https://sw/restconf", ("u", "p"), client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401))))
    with pytest.raises(httpx.HTTPStatusError):
        bad()


# ------------------------------------------------------------------------------------------------ box memory
def test_box_memory_cgroup_v2_v1_meminfo_and_none(tmp_path):
    cg = tmp_path / "sys/fs/cgroup"
    cg.mkdir(parents=True)
    (cg / "memory.current").write_text(str(512 * 1048576))
    (cg / "memory.max").write_text(str(1792 * 1048576))
    b = metrics.read_box_memory(root=tmp_path)
    assert b["used_mb"] == 512.0 and b["limit_mb"] == 1792.0 and b["source"] == "cgroup v2"
    (cg / "memory.max").write_text("max")
    assert metrics.read_box_memory(root=tmp_path)["limit_mb"] is None
    empty = tmp_path / "e"
    (empty / "proc").mkdir(parents=True)
    (empty / "proc/meminfo").write_text("MemTotal:  2048000 kB\nMemAvailable:  1024000 kB\n")
    m = metrics.read_box_memory(root=empty)
    assert m["used_mb"] == 1000.0 and "meminfo" in m["source"]
    none = metrics.read_box_memory(root=tmp_path / "nothing")
    assert none["used_mb"] is None and none["reason"]
