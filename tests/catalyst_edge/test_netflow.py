"""Spec 9000 T107: NetFlow v5/v9/IPFIX decoder, bounded flow store, card and staged switch config. Fixtures only: no switch, no network."""
import importlib.util, pathlib, socket, struct, tracemalloc

import card_ext
import ext_netflow
import flowstore
from flowstore import FlowStore


class Clock:
    def __init__(self, t=6000.0):
        self.t = t

    def __call__(self):
        return self.t


def ip(a):
    return socket.inet_aton(a)


def v5(records):
    out = struct.pack("!HHIIIIBBH", 5, len(records), 0, 0, 0, 0, 0, 0, 0)
    for src, dst, pk, by, sp, dp, proto, tos in records:
        out += ip(src) + ip(dst) + ip("0.0.0.0") + struct.pack("!HHIIIIHHBBBBHHBBH", 1, 2, pk, by, 0, 0, sp, dp, 0, 0, proto, tos, 0, 0, 0, 0, 0)
    return out


FIELDS = [(8, 4), (12, 4), (7, 2), (11, 2), (4, 1), (5, 1), (10, 4), (14, 4), (1, 8), (2, 8)]


def rec(src, dst, sp, dp, proto, tos, inif, outif, by, pk):
    return ip(src) + ip(dst) + struct.pack("!HHBBIIQQ", sp, dp, proto, tos, inif, outif, by, pk)


def v9_template(tid=300, domain=1):
    t = struct.pack("!HH", tid, len(FIELDS)) + b"".join(struct.pack("!HH", f, n) for f, n in FIELDS)
    fs = struct.pack("!HH", 0, 4 + len(t)) + t
    return struct.pack("!HHIIII", 9, 1, 0, 0, 0, domain) + fs


def v9_data(rows, tid=300, domain=1):
    body = b"".join(rows)
    body += b"\0" * (-len(body) % 4)
    return struct.pack("!HHIIII", 9, len(rows), 0, 0, 0, domain) + struct.pack("!HH", tid, 4 + len(body)) + body


def ipfix(sets, domain=7):
    body = b"".join(sets)
    return struct.pack("!HHIII", 10, 16 + len(body), 0, 0, domain) + body


def ipfix_template(tid=400, enterprise=False):
    fl = b"".join(struct.pack("!HH", f, n) for f, n in FIELDS)
    n = len(FIELDS)
    if enterprise:
        fl += struct.pack("!HHI", 0x8000 | 99, 2, 9)
        n += 1
    t = struct.pack("!HH", tid, n) + fl
    return struct.pack("!HH", 2, 4 + len(t)) + t


def ipfix_data(rows, tid=400, extra=b""):
    body = b"".join(r + extra for r in rows)
    body += b"\0" * (-len(body) % 4)
    return struct.pack("!HH", tid, 4 + len(body)) + body


def store():
    c = Clock()
    return FlowStore(clock=c), c


def test_v5():
    s, c = store()
    n = s.ingest(v5([("10.1.0.1", "10.2.0.9", 10, 15000, 40000, 443, 6, 184)]), "172.31.254.1")
    assert n == 1
    sm = s.summary()
    assert sm["bytes"] == 15000 and sm["talkers"][0]["key"] == "10.1.0.1"
    assert sm["ports"][0]["key"] == "TCP/443"
    assert sm["dscp"][0]["dscp"] == 46          # tos 184 >> 2


def test_v9_template_then_data_and_unknown_template():
    s, c = store()
    row = rec("10.1.0.1", "10.2.0.9", 5000, 53, 17, 0, 3, 4, 700, 7)
    assert s.ingest(v9_data([row]), "1.1.1.1") == 0           # data before template
    assert s.decoder.unknown_template == 1
    s.ingest(v9_template(), "1.1.1.1")
    assert s.ingest(v9_data([row, row]), "1.1.1.1") == 2
    sm = s.summary()
    assert sm["bytes"] == 1400 and sm["ports"][0]["key"] == "UDP/53"
    assert sm["in_if"][0]["key"] == 3 and sm["out_if"][0]["key"] == 4
    h = s.health()
    assert h["templates"] == 1 and "1.1.1.1" in h["exporters"] and h["exporters"]["1.1.1.1"]["versions"] == [9]


def test_templates_are_per_exporter_and_domain():
    s, c = store()
    s.ingest(v9_template(domain=1), "1.1.1.1")
    row = rec("10.1.0.1", "10.2.0.9", 1, 2, 6, 0, 1, 1, 10, 1)
    assert s.ingest(v9_data([row], domain=2), "1.1.1.1") == 0
    assert s.ingest(v9_data([row], domain=1), "2.2.2.2") == 0
    assert s.ingest(v9_data([row], domain=1), "1.1.1.1") == 1


def test_ipfix_with_enterprise_field_and_options_template():
    s, c = store()
    opt = struct.pack("!HH", 3, 16) + struct.pack("!HHH", 500, 2, 1) + struct.pack("!HH", 10, 4) + b"\0\0"
    s.ingest(ipfix([opt, ipfix_template(enterprise=True)]), "3.3.3.3")
    row = rec("192.0.2.1", "192.0.2.2", 1000, 22, 6, 8, 5, 6, 4242, 9)
    assert s.ingest(ipfix([ipfix_data([row], extra=b"\x00\x01")]), "3.3.3.3") == 1
    opt_data = struct.pack("!HH", 500, 8) + b"\0\0\0\0"
    assert s.ingest(ipfix([opt_data]), "3.3.3.3") == 0           # options data is not mistaken for flows, not counted unknown
    assert s.decoder.unknown_template == 0
    assert s.summary()["bytes"] == 4242 and s.summary()["conversations"][0]["key"].startswith("192.0.2.1>192.0.2.2 TCP/22")


def test_garbage_never_raises():
    s, c = store()
    for blob in (b"", b"\x00", b"\x00\x09" + b"\xff" * 30, b"\x00\x0a\x00\xff" + b"\0" * 12, v5([("1.1.1.1", "2.2.2.2", 1, 1, 1, 1, 6, 0)])[:30]):
        s.ingest(blob, "9.9.9.9")
    assert s.decoder.errors >= 1


def test_minute_rollover_prune_keeps_totals_exact():
    s, c = store()
    for i in range(100):
        s.ingest(v5([(f"10.0.{i // 250}.{i % 250 + 1}", "10.9.9.9", 1, 100 + i, 1, 80, 6, 0)]), "e")
    total = sum(100 + i for i in range(100))
    c.t += 120
    s.ingest(v5([("10.7.7.7", "10.9.9.9", 1, 1, 1, 80, 6, 0)]), "e")
    assert len(s.sealed) == 1 and len(s.sealed[0]["talkers"]) == flowstore.KEEP_TALKERS + 1
    sm = s.summary(15)
    assert sm["bytes"] == total + 1
    assert sum(t[1] for t in s.sealed[0]["talkers"]) == total       # "other" keeps the sealed sum exact


def test_open_minute_caps_shed(monkeypatch):
    monkeypatch.setattr(flowstore, "OPEN_TALKERS", 5)
    s, c = store()
    for i in range(20):
        s.ingest(v5([(f"10.0.0.{i + 1}", "10.9.9.9", 1, 10, 1, 80, 6, 0)]), "e")
    assert s.shed[0] > 0 and len(s.open.talkers) <= 6
    assert s.summary()["bytes"] == 200


def test_raw_ring_bounded_and_aged():
    s, c = store()
    for i in range(30):
        s.ingest(v5([("10.0.0.1", "10.9.9.9", 1, 1, 1, 80, 6, 0)]), "e")
    assert len(s.raw) == 30
    c.t += flowstore.RAW_SECONDS + 5
    s.ingest(v5([("10.0.0.1", "10.9.9.9", 1, 1, 1, 80, 6, 0)]), "e")
    assert len(s.raw) == 1


def test_24h_retention_and_hard_cap_and_memory():
    tracemalloc.start()
    base = tracemalloc.get_traced_memory()[0]
    s, c = store()
    # worst case: every minute full (all kept rows populated); 1500 minutes -> only 1440 kept
    for m in range(1500):
        c.t = 6000.0 + 60 * m
        b = flowstore._Bucket(int(c.t // 60))
        for i in range(60):
            flowstore._add(b.talkers, f"10.{m % 200}.{i}.1", 1000 + i, 2, 2000, s.shed)
            flowstore._add(b.convs, f"10.{m % 200}.{i}.1>10.9.9.9 TCP/{i}", 900 + i, 2, 2000, s.shed)
            flowstore._add(b.ports, f"TCP/{i}", 800 + i, 2, 300, s.shed)
        for d in range(8):
            flowstore._add(b.dscp, d, 10, 1, 64, s.shed)
            flowstore._add(b.inif, d + 1, 10, 1, 64, s.shed)
            flowstore._add(b.outif, d + 1, 10, 1, 64, s.shed)
        b.bytes = b.flows = 1
        s.open = b
        s._seal()
    used = tracemalloc.get_traced_memory()[0] - base
    tracemalloc.stop()
    assert len(s.sealed) == flowstore.RETENTION_MIN
    assert s.sealed_entries <= flowstore.MAX_SEALED_ENTRIES
    assert used < 60 * 1024 * 1024, used


def test_hard_entry_cap_drops_oldest(monkeypatch):
    monkeypatch.setattr(flowstore, "MAX_SEALED_ENTRIES", 200)
    s, c = store()
    for m in range(10):
        c.t = 6000.0 + 60 * m
        for i in range(30):
            s.ingest(v5([(f"10.0.0.{i + 1}", f"10.1.0.{i + 1}", 1, 10, 1, 1000 + i, 6, 0)]), "e")
    c.t += 60
    s.housekeeping()
    assert s.sealed_entries <= 200 and s.shed_minutes > 0


def test_template_and_exporter_caps(monkeypatch):
    monkeypatch.setattr(flowstore, "MAX_EXPORTERS", 2)
    s, c = store()
    for n in ("1", "2", "3"):
        s.ingest(v5([("10.0.0.1", "10.9.9.9", 1, 1, 1, 1, 6, 0)]), n)
    assert len(s.decoder.exporters) == 2 and s.decoder.errors == 1


def test_listener_registration_and_card(tmp_path):
    from runtime import Runtime
    rt = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_FLOW_PORT": "2055"})
    assert "netflow" in rt.feeds.status()
    rt.on_flow(v5([("10.0.0.1", "10.9.9.9", 1, 20_000_000, 1, 443, 6, 0)]), ("172.31.254.1", 5000))
    assert rt.feeds.status()["netflow"]["last_received"]
    d = ext_netflow.collect(rt)
    assert d["available"] and d["summary"]["bytes"] == 20_000_000
    assert any("carries 100%" in i["title"] for i in ext_netflow.ISSUES(d))
    off = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_FLOW_PORT": "0"})
    assert off.flows is None and "netflow" not in off.feeds.status()
    assert ext_netflow.collect(off)["enabled"] is False and ext_netflow.ISSUES(ext_netflow.collect(off)) == []
    assert "netflow" in card_ext.registry() and "netflow" not in card_ext.problems()


def issues(**kw):
    h = {"templates": 1, "options_templates": 0, "exporters": {}, "unknown_template_drops": 0, "decode_errors": 0, "shed_keys": 0,
         "shed_minutes": 0, "shed_templates": 0, "records_total": 5, "last_record_age_s": 1}
    h.update(kw)
    return ext_netflow.ISSUES({"available": True, "enabled": True, "health": h, "summary": ext_netflow._empty(), "gap_min": 5})


def test_issues():
    assert issues() == []
    assert issues(last_record_age_s=900)[0]["title"] == "NetFlow collector gap"
    assert issues(records_total=0, last_record_age_s=None) == []          # exports never started: not a gap
    assert issues(unknown_template_drops=80)
    assert issues(shed_keys=3)[0]["severity"] == "info"


def test_stage_format_and_safety():
    spec = importlib.util.spec_from_file_location("nfstage", pathlib.Path(__file__).resolve().parents[2] / "scripts/catalyst-edge/lab_stages/netflow.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    st = m.STAGE
    assert st["name"] == "netflow" and st["order"] == 30 and st["wait"] == 5 and st["needs"] == []
    cfg = "\n".join(st["config"])
    assert "destination 172.31.254.2" in cfg and "transport udp 2055" in cfg and "export-protocol ipfix" in cfg and "source Vlan3999" in cfg
    assert "AppGigabitEthernet" not in cfg and "interface Vlan3999" not in cfg
    assert not any(w in cfg.lower() for w in ("reload", "erase", "format", "write"))
    assert "no flow exporter NC-EDGE-EXP" in st["rollback"] and len(st["checks"]) >= 3
    for show, rx, why in st["checks"]:
        assert show.startswith("show ") and why


def test_series_per_minute_unknown_before_first_record_zero_after():
    s, c = store()
    assert all(r["flows"] is None for r in s.series(5))            # nothing received yet: every minute is unknown, never zero
    s.ingest(v5([("10.0.0.1", "10.9.9.9", 3, 1000, 1, 443, 6, 0), ("10.0.0.2", "10.9.9.9", 2, 500, 1, 53, 17, 0)]), "e")
    c.t += 120                                                      # two quiet minutes, then more traffic
    s.ingest(v5([("10.0.0.1", "10.9.9.9", 1, 70, 1, 443, 6, 0)]), "e")
    r = s.series(6)
    assert len(r) == 6 and [x["t"] for x in r] == sorted(x["t"] for x in r) and r[-1]["t"] == int(c.t // 60) * 60
    assert r[-1]["flows"] == 1 and r[-1]["bytes"] == 70 and r[-1]["packets"] == 1
    assert r[-3]["flows"] == 2 and r[-3]["bytes"] == 1500
    assert r[-2]["flows"] == 0 and r[-2]["bytes"] == 0              # a real empty minute after exports had started
    assert r[0]["flows"] is None                                    # before the first record: unknown
    assert sum(x["bytes"] or 0 for x in r) == s.summary(15)["bytes"]


def test_series_is_bounded_and_card_returns_it(tmp_path):
    s, c = store()
    s.ingest(v5([("10.0.0.1", "10.9.9.9", 1, 10, 1, 80, 6, 0)]), "e")
    assert len(s.series(100000)) == 120 and len(s.series(0)) == 1
    from runtime import Runtime
    rt = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_FLOW_PORT": "2055"})
    rt.on_flow(v5([("10.0.0.1", "10.9.9.9", 1, 99, 1, 443, 6, 0)]), ("172.31.254.1", 5000))
    d = ext_netflow.collect(rt)
    assert len(d["series"]) == ext_netflow.SERIES_MIN and d["series"][-1]["bytes"] == 99
    off = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_FLOW_PORT": "0"})
    assert ext_netflow.collect(off)["series"] == []
