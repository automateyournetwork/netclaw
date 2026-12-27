"""History / baseline store and the Trends card (spec 9000 gap g2). Switch reads use the real captured output through the fake runtime."""
import os
import sqlite3
import stat

import pytest

from cardfake import FakeRT, fixture
import cardkit
import history as H
import ext_trends


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


T0 = 1_798_200_000 - (1_798_200_000 % 86400)      # a UTC midnight


def mk(tmp_path, clock, **kw):
    return H.History(tmp_path / "history" / "history.db", now=clock, **kw)


def feed(h, clock, metric, start, minutes, fn):
    for i in range(minutes):
        h.record({metric: fn(i)}, ts=start + i * 60)
    clock.t = start + minutes * 60


@pytest.fixture(autouse=True)
def fresh():
    cardkit.RETRY_PAUSE_S = 0
    cardkit.reset_cache()
    H._PREV.clear()
    H._H.clear()
    yield


def test_file_is_private_and_atomic_batch(tmp_path):
    c = Clock(T0)
    h = mk(tmp_path, c)
    assert stat.S_IMODE(os.stat(h.path).st_mode) == 0o600 and stat.S_IMODE(os.stat(h.path.parent).st_mode) == 0o700
    assert h.record({"cpu": 5, "memory": 40, "x": None}) == 2 and h.rows() == 2
    assert h.series("cpu", 3600) == [(T0, 5.0)]


def test_retention_and_hard_row_cap_drop_oldest_first(tmp_path):
    c = Clock(T0 + 10 * 86400)
    h = mk(tmp_path, c, retention_s=7 * 86400, max_rows=100)
    h.record({"cpu": 1}, ts=T0)                                   # 10 days old
    h.record({"cpu": 2}, ts=T0 + 4 * 86400)                       # 6 days old: kept
    h.purge()
    assert [v for _, v in h.series("cpu", 30 * 86400)] == [2.0]
    for i in range(150):
        h.record({"cpu": 10 + i}, ts=c.t - 3000 + i)
    h._last_purge = 0
    h.purge()
    assert h.rows() <= 100
    vals = [v for _, v in h.series("cpu", 30 * 86400)]
    assert vals[-1] == 159.0 and 2.0 not in vals               # newest kept, oldest dropped


def test_corrupt_file_is_set_aside_not_fatal(tmp_path):
    p = tmp_path / "history" / "history.db"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"this is not a sqlite file" * 100)
    h = H.History(p, now=Clock(T0))
    h.record({"cpu": 1})
    assert h.rows() == 1 and p.with_suffix(".corrupt").exists()


def test_learning_then_overall_baseline_and_flags(tmp_path):
    c = Clock(T0)
    h = mk(tmp_path, c)
    feed(h, c, "cpu", T0, 10, lambda i: 6)
    assert h.baseline("cpu")["mode"] == "learning" and h.unusual("cpu") == "learning"
    c.t = T0
    h = mk(tmp_path / "b", c)
    feed(h, c, "cpu", T0, 120, lambda i: 6 + (i % 3))               # 2 h of 6..8 %
    b = h.baseline("cpu")
    assert b["mode"] == "overall" and 6 <= b["median"] <= 8 and b["spread"] >= 0
    assert h.unusual("cpu") == "normal"
    for i in range(5):                                              # now it jumps to 60 %
        h.record({"cpu": 60}, ts=c.t + i * 60)
    c.t += 5 * 60
    assert h.unusual("cpu") == "higher than usual"
    for i in range(6):
        h.record({"cpu": 0}, ts=c.t + (i + 1) * 60)
    c.t += 6 * 60
    assert h.unusual("cpu") == "lower than usual"


def test_a_single_spike_is_not_unusual(tmp_path):
    c = Clock(T0)
    h = mk(tmp_path, c)
    feed(h, c, "cpu", T0, 120, lambda i: 6)
    h.record({"cpu": 90}, ts=c.t)
    c.t += 30
    assert h.unusual("cpu") == "normal"                             # median of the last 5, not the last 1


def test_hourly_baseline_after_a_day_catches_what_overall_would_miss(tmp_path):
    c = Clock(T0)
    h = mk(tmp_path, c)
    # 3 days: busy (80) during UTC hours 9-10, quiet (10) otherwise
    for i in range(3 * 24 * 60):
        t = T0 + i * 60
        h.record({"if:Gi1/0/1:in_bps": 80e6 if 9 <= (t // 3600) % 24 < 11 else 10e6}, ts=t)
    c.t = T0 + 3 * 86400 + 3 * 3600 + 60 * 40                        # 03:40 UTC on day 4: quiet hour
    h.record({"if:Gi1/0/1:in_bps": 80e6}, ts=c.t - 60)
    for k in range(4):
        h.record({"if:Gi1/0/1:in_bps": 80e6}, ts=c.t - 60 * (k + 2))
    b = h.baseline("if:Gi1/0/1:in_bps")
    assert b["mode"] == "hourly" and b["hour"] == 3 and b["median"] == 10e6
    assert h.unusual("if:Gi1/0/1:in_bps") == "higher than usual"
    c.t = T0 + 3 * 86400 + 9 * 3600 + 3600 // 2                      # 09:30: the same 80 Mbit/s is normal for this hour
    for k in range(5):
        h.record({"if:Gi1/0/1:in_bps": 80e6}, ts=c.t - 60 * (k + 1))
    assert h.baseline("if:Gi1/0/1:in_bps")["mode"] == "hourly" and h.unusual("if:Gi1/0/1:in_bps") == "normal"


def test_sample_reads_the_switch_and_derives_rates_from_counter_deltas(tmp_path):
    c = Clock(T0)
    rt = FakeRT(env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    h = mk(tmp_path, c)
    m1 = H.sample(rt, h, now=c)
    assert m1["cpu"] == 4.0 and m1["memory"] == 51.0 and m1["temperature"] == 29.0 and not any(k.endswith("_bps") for k in m1)   # first pass: no rate yet
    base = fixture("show_interfaces_counters")
    more = base.replace("2914386", str(2914386 + 7_500_000), 1)          # Gi1/0/1 received 7.5 MB more
    c.t += 60
    m2 = H.sample(FakeRT({"show interfaces counters": more}), h, now=c)
    assert m2["if:Gi1/0/1:in_bps"] == pytest.approx(8 * 7_500_000 / 60) and m2["if:Gi1/0/1:out_bps"] == 0.0
    assert len([k for k in m2 if k.endswith(":in_bps")]) <= H.TOP_IFACES
    assert h.series("temperature", 3600)[0][1] == 29.0


def test_counter_reset_gives_no_rate_not_a_negative_one(tmp_path):
    c = Clock(T0)
    h = mk(tmp_path, c)
    H.sample(FakeRT(), h, now=c)
    c.t += 60
    lower = fixture("show_interfaces_counters").replace("139002665", "5", 1)
    m = H.sample(FakeRT({"show interfaces counters": lower}), h, now=c)
    assert "if:Ap1/0/1:in_bps" not in m and "if:Ap1/0/1:out_bps" not in m


def test_unreachable_switch_records_nothing_and_never_raises(tmp_path):
    c = Clock(T0)
    h = mk(tmp_path, c)
    rt = FakeRT({k: RuntimeError("down") for k in ("show processes cpu | include CPU utilization", "show platform resources", "show environment temperature",
                                                   "show interfaces counters", "show interfaces counters errors")})
    assert H.sample(rt, h, now=c) == {} and h.rows() == 0


def test_start_is_idempotent_and_daemon(tmp_path):
    rt = FakeRT(env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    t = H.start(rt, interval=3600)
    assert t.daemon and H.start(rt) is t
    t.stop()


def test_trends_card_learning_then_flags_and_findings(tmp_path):
    rt = FakeRT(env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    d = ext_trends.collect(rt)
    assert d["available"] and all(m["flag"] == "learning" for m in d["metrics"]) and any("still learning" in f["text"] for f in d["findings"])
    import time
    h = H.get(rt)
    now = int(time.time())
    for i in range(120):
        h.record({"cpu": 6.0, "memory": 50.0, "temperature": 29.0, "if:Gi1/0/1:in_bps": 1e6}, ts=now - (120 - i) * 60 - 1800)
    for i in range(6):
        h.record({"cpu": 70.0, "memory": 50.0, "temperature": 29.0, "if:Gi1/0/1:in_bps": 1e6}, ts=now - (6 - i) * 20)
    d = ext_trends.collect(rt)
    cpu = [m for m in d["metrics"] if m["metric"] == "cpu"][0]
    assert cpu["flag"] == "higher than usual" and cpu["usual"] == 6.0 and len(cpu["points"]) <= ext_trends.POINTS and cpu["why"]
    assert any(f["severity"] == "warning" and "CPU" in f["text"] for f in d["findings"])
    assert [m for m in d["metrics"] if m["metric"] == "memory"][0]["flag"] == "normal" and d["explain"]
    import findings
    assert any("CPU" in x["text"] for x in findings.all_findings(rt, ids=("trends",)))
