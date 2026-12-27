"""protocol-mcp neighbour exporter (spec 9000): files match what neighbour_view.py reads; failures isolated; off by default. Offline."""
import asyncio
import importlib.util
import os
import pathlib
import stat
import neighbour_view as nv

_P = pathlib.Path(__file__).resolve().parents[2] / "mcp-servers" / "protocol-mcp" / "neighbour_export.py"
_spec = importlib.util.spec_from_file_location("neighbour_export_under_test", _P)
ne = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ne)   # protocol-mcp module, loaded by path: catalyst-edge never imports it at runtime

NOW = 1_000_000.0


class Ospf:
    def get_neighbors(self): return [{"neighbor_id": "2.2.2.2", "state": "Full", "address": "10.0.0.2", "interface": "Gi1/0/1",
                                       "state_age": 120, "dead_timer_remaining": 33}]
    def summary(self): return {"router_id": "4.4.4.4", "loopbacks": ["4.4.4.4"]}
    def get_routes(self): return [{"prefix": "10.1.0.0/24"}]
    def get_interfaces(self): return [{"name": "Gi1/0/1", "dead_interval": 40}]


class Isis:
    def adjacencies(self): return [{"system_id": "0000.0000.0002", "state": "UP", "ipv4": ["10.0.0.2"], "hostname": "r2",
                                     "uptime": 50, "hold_remaining": 20}]
    def routes(self): return [{"prefix": "10.2.0.0/24"}]
    def summary(self): return {"system_id": "0000.0000.0004"}


class EigrpSpeaker:
    def neighbor_table(self): return [{"address": "10.0.0.3", "state": "up", "uptime_seconds": 9, "hold_remaining": 11}]
    def route_table(self): return [{"prefix": "10.3.0.0/24"}]


class Eigrp:
    speaker = EigrpSpeaker()
    def summary(self): return {"asn": 100, "router_id": "4.4.4.4", "originated": ["4.4.4.4/32"]}


def _getter(*sp):
    async def g(): return sp
    return g


def test_files_match_what_neighbour_view_reads(tmp_path):
    d = tmp_path / "neighbour-view"
    ex = ne.NeighbourExporter(_getter(Ospf(), Isis(), Eigrp()), d, clock=lambda: NOW)
    assert asyncio.run(ex.run_once()) == ["ospf", "isis", "eigrp"]
    src = nv.NeighbourSource(env={"NETCLAW_EDGE_DATA": str(tmp_path)}, clock=lambda: NOW + 5)
    o, i, e = (src.read(p) for p in ("ospf", "isis", "eigrp"))
    assert o["available"] and o["router_id"] == "4.4.4.4" and o["neighbours"][0]["up"] and o["neighbours"][0]["hold_total_s"] == 40
    assert o["routes"]["prefixes"] == ["10.1.0.0/24"]
    assert i["available"] and i["neighbours"][0]["name"] == "r2" and i["neighbours"][0]["up"]
    assert e["available"] and e["as"] == 100 and e["neighbours"][0]["up"] and e["routes"]["count"] == 1
    for p in ("ospf", "isis", "eigrp"):
        f = d / f"{p}.json"
        assert stat.S_IMODE(f.stat().st_mode) == 0o600
    assert not list(d.glob(".*.tmp"))


def test_snapshot_parity_with_neighbour_view():
    want = nv.snapshot_from_speakers(Ospf(), Isis(), Eigrp())
    got = {"ospf": ne.snapshot_one("ospf", Ospf()), "isis": ne.snapshot_one("isis", Isis()), "eigrp": ne.snapshot_one("eigrp", Eigrp())}
    assert got == want


def test_unconfigured_speakers_write_nothing(tmp_path):
    ex = ne.NeighbourExporter(_getter(None, None, None), tmp_path / "nv")
    assert asyncio.run(ex.run_once()) == [] and not (tmp_path / "nv").exists()


def test_one_failing_speaker_does_not_stop_the_others(tmp_path):
    class Bad(Ospf):
        def get_routes(self): raise RuntimeError("boom")
    ex = ne.NeighbourExporter(_getter(Bad(), Isis(), None), tmp_path / "nv", clock=lambda: NOW)
    assert asyncio.run(ex.run_once()) == ["isis"]
    assert "ospf" in ex.last_errors and not (tmp_path / "nv" / "ospf.json").exists()


def test_speaker_lookup_failure_and_write_failure_are_isolated(tmp_path):
    async def boom(): raise RuntimeError("no speakers")
    assert asyncio.run(ne.NeighbourExporter(boom, tmp_path / "x").run_once()) == []
    blocker = tmp_path / "file"
    blocker.write_text("x")                      # the export "directory" is a file: every write fails
    ex = ne.NeighbourExporter(_getter(Ospf(), Isis(), Eigrp()), blocker / "nv")
    assert asyncio.run(ex.run_once()) == [] and set(ex.last_errors) == {"ospf", "isis", "eigrp"}


def test_failed_write_keeps_previous_file_and_leaves_no_temp(tmp_path, monkeypatch):
    d = tmp_path / "nv"
    ne.write_snapshot_file(d, "ospf", {"a": 1}, now=1)
    monkeypatch.setattr(ne.json, "dump", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    try:
        ne.write_snapshot_file(d, "ospf", {"a": 2}, now=2)
    except ValueError:
        pass
    assert '"a": 1' in (d / "ospf.json").read_text() and not list(d.glob(".*.tmp"))


def test_disabled_by_default_and_needs_a_directory(tmp_path, monkeypatch):
    monkeypatch.setattr(ne, "DEFAULT_DIR", str(tmp_path / "absent"))
    g = _getter(None, None, None)
    assert ne.maybe_build(g, {}) is None
    assert ne.maybe_build(g, {"NETCLAW_NEIGHBOUR_EXPORT": "0", "NETCLAW_NEIGHBOUR_EXPORT_DIR": str(tmp_path)}) is None
    assert ne.maybe_build(g, {"NETCLAW_NEIGHBOUR_EXPORT": "1"}) is None          # default dir does not exist
    (tmp_path / "absent").mkdir()
    assert ne.maybe_build(g, {"NETCLAW_NEIGHBOUR_EXPORT": "1"}).directory == tmp_path / "absent"
    x = ne.maybe_build(g, {"NETCLAW_NEIGHBOUR_EXPORT": "1", "NETCLAW_NEIGHBOUR_EXPORT_DIR": str(tmp_path / "e"),
                           "NETCLAW_NEIGHBOUR_EXPORT_INTERVAL": "30"})
    assert x.directory == tmp_path / "e" and x.interval == 30
    assert ne.export_interval({"NETCLAW_NEIGHBOUR_EXPORT_INTERVAL": "junk"}) == 15.0 and ne.export_interval({}) == 15.0


def test_background_task_runs_and_stops(tmp_path):
    async def go():
        ex = ne.NeighbourExporter(_getter(Ospf(), None, None), tmp_path / "nv", interval=1)
        ex.start()
        for _ in range(50):
            if (tmp_path / "nv" / "ospf.json").exists():
                break
            await asyncio.sleep(0.05)
        t = ex._task
        await ex.stop()
        return t, (tmp_path / "nv" / "ospf.json").exists()
    t, ok = asyncio.run(go())
    assert ok and t.done()
