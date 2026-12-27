"""Packet capture (T100): caps, mandatory filter, approval gate, rollback cleanup, pcaps stay in the data dir, no partial files."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"))
import pytest
import capture, mcp_bridge, ext_pcap
from capture import CaptureManager
from change_engine import ChangeEngine
from policy import PolicyError, check_capture_cli
from conftest import FakeSwitch

SESS = {"id": "s1", "user": "ops", "role": "approver", "privilege": 15}
GOOD = {"interface": "GigabitEthernet1/0/5", "src": "10.1.1.5", "duration": 5, "packets": 100, "buffer_mb": 5}


class CapSwitch(FakeSwitch):
    def __init__(self, cpu=5, export_ok=True):
        super().__init__(); self.cpu, self.export_ok, self.files, self.points, self.running = cpu, export_ok, set(), set(), set()

    def run(self, c):
        self.calls.append(c)
        if "show processes cpu" in c:
            return f"CPU utilization for five seconds: {self.cpu}%/0%; one minute: {self.cpu}%; five minutes: {self.cpu}%"
        if c.startswith("show monitor capture"):
            n = c.split()[-1]
            return f"Capture {n}\nStatus : {'Active' if n in self.running else 'Inactive'}"
        if c.startswith("dir "):
            f = c.split(":", 1)[1]
            return f"-rw- 1000 {f}" if f in self.files else "%Error opening flash: (No such file)"
        if c.startswith("monitor capture") and " buffer " in c:
            self.points.add(c.split()[2])
        if c.endswith(" flash:" + c.split(":")[-1]) and " export " in c and self.export_ok:
            self.files.add(c.split(":", 1)[1])
        if c.startswith("no monitor capture"):
            self.points.discard(c.split()[3]); 
        if c.startswith("delete flash:") or c.startswith("delete /force flash:"):
            self.files.discard(c.split(":", 1)[1])
        return ""


class Fetcher:
    def __init__(self, data=b"\xd4\xc3\xb2\xa1" + b"x" * 100, fail=False): self.data, self.fail, self.n = data, fail, 0
    def fetch(self, remote, out, max_bytes):
        out.write(self.data[:10])
        if self.fail:
            raise OSError("transfer broke")
        out.write(self.data[10:]); return len(self.data)


def build(tmp_path, sw, fetcher=None, env=None):
    from audit import Audit
    eng = ChangeEngine(lambda: sw, Audit(tmp_path / "audit"), tmp_path / "changes", mode="lab", state_check=None)
    eng.capture = CaptureManager(tmp_path, env=env or {}, fetcher=fetcher or Fetcher(), sleep=lambda s: None)
    return eng


def run(eng, params=GOOD):
    p = eng.propose_capture(SESS, params)
    eng.approve(p["id"], SESS)
    return eng.apply(p["id"], SESS)


def test_happy_path_pulls_and_cleans_switch(tmp_path):
    sw = CapSwitch(); eng = build(tmp_path, sw)
    out = run(eng)
    assert out["state"] == "verified"
    st = eng.capture.status()
    assert [f["name"] for f in st["pcaps"]] == [out["evidence"]["name"]]
    assert not sw.files and not sw.points
    assert oct((tmp_path / "pcap").stat().st_mode & 0o777) == "0o700"
    assert oct((tmp_path / "pcap" / st["pcaps"][0]["name"]).stat().st_mode & 0o777) == "0o600"
    assert not list((tmp_path / "pcap").glob("*.part"))


@pytest.mark.parametrize("bad", [{"src": "", "dst": ""}, {"src": "any", "dst": "0.0.0.0/0"}, {"src": "10.0.0.0/4"},
                                 {"duration": 61}, {"packets": 10001}, {"buffer_mb": 21}, {"interface": "Gi1/0/1; reload"},
                                 {"interface": "AppGigabitEthernet1/0/1"}, {"interface": "GigabitEthernet0/0"}, {"protocol": "tcp"}])
def test_validation_refuses(tmp_path, bad):
    params = {**GOOD, **bad}
    if bad.get("protocol") == "tcp":
        params.pop("src")
    eng = build(tmp_path, CapSwitch())
    with pytest.raises(PolicyError):
        eng.propose_capture(SESS, params)
    assert not eng._p


def test_own_interface_only_with_explicit_flag(tmp_path):
    eng = build(tmp_path, CapSwitch())
    assert eng.propose_capture(SESS, {**GOOD, "interface": "AppGigabitEthernet1/0/1", "allow_own_interface": True})["state"] == "proposed"


def test_env_can_only_tighten_caps(tmp_path):
    assert capture.caps({"NETCLAW_PCAP_DURATION_MAX": "10"})["duration_max"] == 10
    assert capture.caps({"NETCLAW_PCAP_DURATION_MAX": "9999"})["duration_max"] == 60
    assert capture.caps({"NETCLAW_PCAP_KEEP_MAX": "99"})["keep_max"] == 3


def test_cpu_gate_refuses_before_any_capture(tmp_path):
    sw = CapSwitch(cpu=90); eng = build(tmp_path, sw)
    p = eng.propose_capture(SESS, GOOD); eng.approve(p["id"], SESS)
    with pytest.raises(PolicyError) as e:
        eng.apply(p["id"], SESS)
    assert e.value.code == "cpu_high"
    assert not any(c.startswith("monitor capture") for c in sw.calls)


def test_store_cap_of_three(tmp_path):
    eng = build(tmp_path, CapSwitch())
    for _ in range(3):
        assert run(eng)["state"] == "verified"
    with pytest.raises(PolicyError) as e:
        eng.propose_capture(SESS, GOOD)
    assert e.value.code == "store_full"


def test_peer_cannot_approve_or_apply():
    import server
    names = {n for n in dir(mcp_bridge) if n.startswith("capture_")}
    assert names == {"capture_propose", "capture_status", "capture_analyze"}
    assert not [n for n in dir(server) if n.startswith(("capture_", "change_")) and any(w in n for w in ("approve", "apply", "rollback"))]


def test_peer_proposal_stays_proposed(tmp_path):
    class RT: pass
    rt = RT(); rt.engine = build(tmp_path, CapSwitch())
    out = mcp_bridge.capture_propose(rt, GOOD)
    assert out["state"] == "proposed"
    with pytest.raises(PolicyError):      # an unapproved proposal cannot be applied, even by an approver
        rt.engine.apply(out["id"], SESS)


def test_empty_filter_via_bridge_refused(tmp_path):
    class RT: pass
    rt = RT(); rt.engine = build(tmp_path, CapSwitch())
    with pytest.raises(PolicyError):
        mcp_bridge.capture_propose(rt, {"interface": "GigabitEthernet1/0/5"})


def test_transfer_failure_rolls_back_and_leaves_no_partial_file(tmp_path):
    sw = CapSwitch(); eng = build(tmp_path, sw, Fetcher(fail=True))
    out = run(eng)
    assert out["state"] == "rolled_back"
    assert not list((tmp_path / "pcap").iterdir())
    assert not sw.files and not sw.points


def test_export_failure_rolls_back_capture_point(tmp_path):
    sw = CapSwitch(export_ok=False); eng = build(tmp_path, sw)
    out = run(eng)
    assert out["state"] == "rolled_back" and "does not exist" in out["evidence"]["reason"]
    assert not sw.points and not list((tmp_path / "pcap").iterdir())


def test_still_running_fails_verify(tmp_path):
    class Stuck(CapSwitch):
        def run(self, c):
            if c.startswith("show monitor capture"):
                return "Status : Active"
            return super().run(c)
    sw = Stuck(); eng = build(tmp_path, sw)
    t = [0.0]
    eng.capture.clock = lambda: t[0]; eng.capture.sleep = lambda s: t.__setitem__(0, t[0] + 20)
    assert run(eng)["state"] == "rolled_back"


def test_policy_only_allows_epc_lines():
    ok = capture.build_cli("0123abcd", capture.validate(GOOD, {}))
    assert check_capture_cli(ok)
    for bad in (["reload"], ["monitor capture nc0123abcd start", "interface Gi1/0/1"], ["monitor capture nc0123abcd export flash:../../x.pcap"]):
        with pytest.raises(PolicyError):
            check_capture_cli(bad)


def test_rollback_endpoint_cleans_up(tmp_path):
    sw = CapSwitch(); eng = build(tmp_path, sw)
    out = run(eng)
    assert eng.rollback(out["id"], SESS)["state"] == "rolled_back"
    assert not list((tmp_path / "pcap").iterdir())


def test_store_rejects_traversal_and_oversize(tmp_path):
    s = capture.PcapStore(tmp_path)
    for bad in ("../x.pcap", "/etc/passwd", "nc-1.pcap"):
        with pytest.raises(PolicyError):
            s.path(bad)
    def big(f, mx):
        f.write(b"x" * 10); return 10
    s.ingest("nc-0123abcd.pcap", big)
    with pytest.raises(PolicyError):
        s.ingest("nc-0123abce.pcap", lambda f, mx: 0)
    assert [i["name"] for i in s.list()] == ["nc-0123abcd.pcap"]


def test_sftp_fetcher_streams_and_caps():
    import io
    class F(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): pass
    class Sftp:
        def __init__(self, data): self.data = data
        def open(self, p, m): return F(self.data)
    class Cli:
        def __init__(self, data): self.d = data; self.closed = False
        def open_sftp(self): return Sftp(self.d)
        def close(self): self.closed = True
    out = io.BytesIO()
    cli = Cli(b"a" * 1000)
    assert capture.SftpFetcher(lambda: cli).fetch("x.pcap", out, 5000) == 1000 and cli.closed
    with pytest.raises(PolicyError):
        capture.SftpFetcher(lambda: Cli(b"a" * 1000)).fetch("x.pcap", io.BytesIO(), 100)


TSHARK = {
    "io,phs": "eth frames:10 bytes:1000\n  ip frames:10 bytes:900\n    tcp frames:8 bytes:700\n",
    "conv,ip": "10.1.1.5 <-> 10.2.2.2 8 800 bytes 2 200 bytes 10 1000 bytes 0.0 1.0\n",
}


def fake_tshark(path, args):
    if "-qz" in args:
        return TSHARK[args[1]]
    if "frame.number" in args and "-Y" not in args:
        return "1\n2\n3\n"
    flt = args[1] if "-Y" in args else ""
    if "retransmission" in flt: return "2\n"
    if "reset" in flt: return "1\n3\n"
    if "dns" in flt: return "bad.example\t3\nbad.example\t3\n"
    if "tls" in flt: return "40\n"
    if "ip" == flt: return "46\n46\n0\n"
    return ""


def test_analyze_is_bounded_and_has_no_payload(tmp_path):
    a = capture.analyze(tmp_path / "x.pcap", run=fake_tshark)
    assert a["packets"] == 3 and a["tcp"] == {"retransmissions": 1, "resets": 2, "zero_window": 0}
    assert a["protocol_hierarchy"][2] == {"proto": "tcp", "depth": 2, "frames": 8, "bytes": 700}
    assert a["top_conversations"][0]["frames"] == 10
    assert a["dns_failures"][0] == {"query": "bad.example", "rcode": "3", "count": 2}
    assert a["dscp"][0]["dscp"] == "46" and a["tls_alerts"][0]["alert"] == "40"
    assert "payload" not in str(a).lower()


def test_analyze_file_uses_injected_analyzer(tmp_path):
    eng = build(tmp_path, CapSwitch()); out = run(eng)
    eng.capture.analyzer = lambda p: {"ok": True, "path_seen": Path(p).name}
    assert eng.capture.analyze_file(out["evidence"]["name"])["file"] == out["evidence"]["name"]
    with pytest.raises(PolicyError):
        eng.capture.analyze_file("../../etc/passwd")


def test_card_issues_and_collect(tmp_path):
    sw = CapSwitch(); eng = build(tmp_path, sw)
    for _ in range(3):
        run(eng)
    class Dev:
        t = sw
    class RT:
        engine = eng
        def device(self): return Dev()
    d = ext_pcap.collect(RT())
    assert d["available"] and d["usage"]["count"] == 3
    assert any("near its cap" in i["title"] for i in ext_pcap.ISSUES(d))
    sw.run = lambda c: "Status Information for Capture ncdeadbeef\nStatus : Active"
    d2 = ext_pcap.collect(RT())
    assert "ncdeadbeef" in d2["running"] and any("still running" in i["title"] for i in ext_pcap.ISSUES(d2))
    assert ext_pcap.ISSUES({"available": False}) == []


def test_empty_buffer_is_a_result_not_a_failure_and_nothing_is_exported(tmp_path):
    class Empty(CapSwitch):
        def run(self, c):
            if c.startswith("show monitor capture") and "buffer brief" in c:
                return "Capture buffer is empty"
            if c.startswith("show monitor capture"):
                return "Status : Inactive\nNumber of packets captured : 0"
            return super().run(c)
    sw = Empty(); eng = build(tmp_path, sw)
    out = run(eng)
    assert out["state"] == "verified" and "Nothing matched the filter in" in out["evidence"]["result"] and out["evidence"]["packets_in_buffer"] == 0
    assert not any(" export " in c for c in sw.calls) and not sw.points and not sw.files


def test_export_uses_the_location_form_of_ios_xe_26_and_the_legacy_form_on_request(monkeypatch):
    ok = capture.build_cli("0123abcd", capture.validate(GOOD, {}))
    assert ok[-1] == "monitor capture nc0123abcd export location flash:nc-0123abcd.pcap" and check_capture_cli(ok)
    monkeypatch.setenv("NETCLAW_EDGE_EPC_EXPORT_FORM", "legacy")
    old = capture.build_cli("0123abcd", capture.validate(GOOD, {}))
    assert old[-1] == "monitor capture nc0123abcd export flash:nc-0123abcd.pcap" and check_capture_cli(old)


def test_rejection_keeps_the_caret_line_and_the_buffer_count_survives_a_rollback(tmp_path):
    class Rej(CapSwitch):
        def run(self, c):
            if " export " in c:
                return c + "\n    ^\n% Invalid input detected at '^' marker.\ncat9300#"
            if c.startswith("show monitor capture") and "buffer brief" in c:
                return "  1  0.000 10.0.0.1 -> 224.0.0.5 OSPF 82 Hello Packet\n  2  9.998 10.0.0.1 -> 224.0.0.5 OSPF 82 Hello Packet"
            return super().run(c)
    eng = build(tmp_path, Rej())
    out = run(eng)
    assert out["state"] == "rolled_back" and "^" in out["evidence"]["reason"] and "Invalid input" in out["evidence"]["reason"]
    assert out["evidence"]["packets_in_buffer"] == 2


BRIEF = ("  1   0.000000 172.31.254.2 -> 224.0.0.5   OSPF 82 Hello Packet\n  2  10.001000 172.31.254.2 -> 224.0.0.5   OSPF 82 Hello Packet\n"
         "  3  20.002000 172.31.254.2 -> 224.0.0.5   OSPF 82 Hello Packet\n  4  21.000000 172.31.254.3 -> 224.0.0.5   OSPF 78 Hello Packet\n")


def test_option_a_reads_the_capture_on_the_switch_and_stores_nothing_on_the_border(tmp_path):
    class A(CapSwitch):
        def run(self, c):
            if c.startswith("show monitor capture file"):
                return "Starting the packet display\n" + BRIEF
            return super().run(c)
    sw = A(); eng = build(tmp_path, sw)
    eng.capmgr().mode = "switch"
    out = run(eng)
    ev = out["evidence"]
    assert out["state"] == "verified" and ev["read_on_switch"] and ev["packets"] == 4
    assert "172.31.254.2 sent 3 packets to 224.0.0.5 (3 Hello packets, about every 10 s)" in ev["summary"] and "about every 10 s" in ev["summary"]
    assert "172.31.254.3 -> 224.0.0.5" in ev["decoded_by_switch"] and "No capture file is stored on the Border" in ev["note"]
    assert ev["capture_point_gone"] is True and ev["file_gone"] is True and "gone from the switch" in ev["cleanup"]
    assert not any(" -> " in "" for _ in [0]) and not list((tmp_path / "pcap").iterdir())
    assert any(c.startswith("delete /force flash:nc-") for c in sw.calls) and not sw.files and not sw.points
    assert eng.capmgr().results()[-1]["summary"] == ev["summary"]


def test_cleanup_that_leaves_a_file_is_reported_not_hidden(tmp_path):
    class Stubborn(CapSwitch):
        def run(self, c):
            if c.startswith("delete"):
                return ""
            if c.startswith("show monitor capture file"):
                return BRIEF
            return super().run(c)
    eng = build(tmp_path, Stubborn()); eng.capmgr().mode = "switch"
    ev = run(eng)["evidence"]
    assert ev["file_gone"] is False and ev["cleanup"].startswith("LEFT ON THE SWITCH")


def test_only_the_capture_files_own_exact_name_may_be_force_deleted():
    from policy import is_forbidden
    assert not is_forbidden("delete /force flash:nc-0123abcd.pcap")
    for bad in ("delete /force flash:startup-config", "delete /force flash:nc-0123abcd.pcap extra", "delete /force flash:nc-xyz.pcap",
                "delete /force flash:../nc-0123abcd.pcap", "delete /force flash:nc-0123abcd.pcap\ndelete /force flash:other",
                "delete /force flash:*", "erase flash:"):
        assert is_forbidden(bad), bad


def test_netflow_roles_come_from_what_the_border_knows():
    import ext_netflow

    class RT:
        env = {"C9K_HOST": "10.10.20.181"}
    sm = {"conversations": [{"key": "172.31.254.3>224.0.0.5 OSPF"}, {"key": "8.8.8.8>1.1.1.1 UDP/53"}]}
    r = ext_netflow._roles(RT(), sm)
    assert r["10.10.20.181"] == "the switch"
    assert r["172.31.254.3"] == "routing neighbour"
    assert "8.8.8.8" not in r
