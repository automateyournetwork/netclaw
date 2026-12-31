"""Counter absence, v9/IPFIX interoperability, private capture and clock boundaries."""

import base64
import ipaddress
import json
import struct
import time

import pytest
from nxos import fabric_export as ex
from nxos.operations import decode
from nxos.traffic import Traffic


def test_local_log_never_includes_commands_or_user_messages():
    from nxos.collector import minimize

    raw = """2026 Dec 30 01:02:03 switch %COPP-2-COPP_NO_POLICY: private
2026 Dec 30 01:02:04 switch %VSHD-5-VSHD_SYSLOG_CMD_EXEC: private
2026 Dec 30 01:02:05 switch %LOCAL0-2-SYSTEM_MSG: private
private continuation
2026 Dec 30 01:02:06 switch %VSHD-5-VSHD_SYSLOG_CONFIG_I: private"""
    filtered = minimize("local_log", raw)
    assert "private" not in filtered and "switch" not in filtered
    rows = decode("local_log", filtered)
    assert [r["event"] for r in rows] == ["VSHD_SYSLOG_CONFIG_I", "COPP_NO_POLICY"]
    assert rows[1]["severity"] == 2
    with pytest.raises(ValueError):
        decode("local_log", raw)


def test_scope_projects_only_authorized_observations_and_limits_chat(tmp_path):
    from nxos.answer import answer, context
    from nxos.traffic import project

    m = make_window(tmp_path)
    source = Traffic(tmp_path, "leaf", lambda: 1002).view()
    for privileged in (False, True):
        for viz in (False, True):
            v = project(source, operator=privileged, visual=viz)
            assert v["count"] == 2 and len(v["ports"]) == 2
            assert ("headers" in v) == ("records" in v) == (privileged and not viz)
            assert ("talkers" in v["summary"]) == privileged
            assert m["ports"][0]["pcap"] not in json.dumps(v)
            assert m["ports"][0]["wire"] not in json.dumps(v)
            if not privileged:
                assert "192.0.2." not in json.dumps(v)
    s = dict(
        tables={},
        findings=[],
        cards=[],
        state="current",
        finished=1001,
        age=1,
        traffic=source,
        errors={},
        disabled=[],
    )
    a = answer(s, "Explain NetFlow / IPFIX and packet capture")
    assert "IPFIX" in a and "NetFlow v9" in a and "42-byte" in a and "192.0.2" not in a
    assert "192.0.2." not in context(s, "netflow records")
    assert "unknown" in answer(s, "queue drops?")
    assert "No current" in answer(dict(s, traffic={"state": "stale"}), "show flows")


def test_flow_api_requires_signed_in_identity_and_role(env, tmp_path):
    from edge_app_main import build_app
    from runtime import Runtime
    from starlette.testclient import TestClient

    env["NETCLAW_NXOS_DEVICE"] = "leaf"
    rt = Runtime(env)
    saved = rt.nexus.view
    rt.nexus.view = lambda: dict(saved(), state="current", tables={"host": "leaf"})
    app = build_app(rt)
    c = TestClient(app, base_url="https://example.test")
    path = "/edge/api/nexus"
    assert c.get(path).status_code == 401
    rt.nexus.path.parent.mkdir(exist_ok=True)
    make_window(rt.nexus.path.parent / "traffic", int(time.time()) - 2)
    for role, level in (("viewer", 1), ("approver", 15)):
        c.cookies.clear()
        c.cookies.set(rt.nexus_cookie, rt.sessions.create(role, level, role, "client"))
        snap = c.get(path).json()
        assert snap["traffic"]["state"] == "current"
        for source in ("IPFIX", "NetFlow v9"):
            feed = snap["feeds"][source]
            assert feed["state"] == "current" and feed["last"] == snap["traffic"]["finished"]
            assert "On-box software" in feed["detail"] and "192.0.2" not in feed["detail"]
        assert ("headers" in snap["traffic"]) == (role == "approver")
        assert "headers" not in c.get("/edge/viz/api/snapshot").json()["traffic"]
        assert "records" not in rt.nexus_snapshot()["traffic"]
    rt.nexus.view = lambda: dict(saved(), state="current", tables={"host": "other"})
    assert c.get(path).json()["traffic"] == {"state": "unavailable"}


def test_software_feed_absence_is_not_a_zero_measurement():
    from nxos.traffic import flow_feeds

    assert not flow_feeds(dict(state="off"))
    assert flow_feeds(dict(state="stale", finished=1))["Fabric observation"]["state"] == "stale"
    data = dict(
        state="partial",
        finished=3,
        ports=[
            dict(format="IPFIX", state="rejected"),
            dict(format="NetFlow v9", state="quiet"),
        ],
    )
    assert flow_feeds(data)["IPFIX"]["state"] == "partial"
    assert flow_feeds(data)["NetFlow v9"]["state"] == "quiet"


def test_batch_sign_in_never_uses_unbound_role(monkeypatch, env):
    from nxos import access, management

    results = [
        dict(input="show hostname", body="LEAF-A\n", code="200"),
        dict(input=" show user-account operator", body="user: operator\n roles: network-admin\n", code="200"),
    ]
    calls = []

    def rpc(cfg, service, path, body, headers):
        assert body["ins_api"]["input"] == "show hostname ; show user-account operator"
        calls.append(cfg["username"])
        return {"ins_api": {"outputs": {"output": results}}}

    monkeypatch.setattr(management, "https", rpc)
    check = access.checker(env)
    assert check("operator", "secret-value") == 15
    assert calls == ["operator"]
    results[1]["input"] = "show user-account other"
    assert check("operator", "secret-value") == 1
    results[1]["input"] = "show user-account operator"
    results[1]["code"] = "403"
    assert check("operator", "secret-value") == 1
    results[0]["body"] = "other switch"
    assert check("operator", "secret-value") is None
    results.reverse()
    assert check("operator", "secret-value") is None


def test_queue_policy_preserves_zero_shares_and_slot_only_is_unmeasured():
    data = """Service-policy (queuing) output: default-out-policy
    policy statistics status: disabled (current status: disabled)
    Class-map (queuing): high (match-any)
      priority level 1
    Class-map (queuing): scavenger (match-any)
      bandwidth remaining percent 0
    Class-map (queuing): standard (match-any)
      bandwidth remaining percent 100
    """
    classes = decode("queuing", data)
    assert [c["remaining"] for c in classes] == [None, 0, 100]
    assert classes[0]["priority"] == 1
    assert classes[0]["statistics"] == "disabled"
    assert decode("queue_ports", "Ethernet1/3\n" + data) == [
        {"interface": "Eth1/3", "policy": "default-out-policy", "direction": "output"}
    ]
    assert decode("queue_counts", "slot 1\n=======\n\nslot 27\n=======") == []
    for k in ("queue_counts", "queue_ports", "queuing"):
        with pytest.raises(ValueError):
            decode(k, "permission error")
    with pytest.raises(ValueError):
        decode("queuing", data.replace("percent 0", "percent 101"))


def frame(protocol=17, ip="192.0.2.4", frag=0):
    eth = bytes(12) + b"\x08\x00"
    src, dst = ipaddress.ip_address(ip), ipaddress.ip_address("192.0.2.10")
    header = struct.pack("!BBHHHBBH4s4s", 69, 184, 76, 42, frag, 64, protocol, 0, src.packed, dst.packed)
    return eth + header + struct.pack("!4H", 1234, 4789, 56, 0)


def capture(*frames, at=1000):
    head = struct.pack("<IHHIIII", 0xA1B23C4D, 2, 4, 0, 0, 42, 1)
    return head + b"".join(
        struct.pack("<IIII", at, i * 1000, len(pkt), 90) + pkt for i, pkt in enumerate(frames)
    )


def make_window(folder, at=1000):
    cfg = ex.Scope(["1/1", "1/2"], ["192.0.2.0/24"])
    o = ex.Exporter(cfg)
    raw = capture(frame(), frame(), at=at)
    outcome = o.encode("leaf", at - 2, at + 1, {"1/1": raw, "1/2": raw})
    folder.mkdir(exist_ok=True)
    (folder / "latest.json").write_text(json.dumps(outcome))
    return outcome


def test_software_export_separates_ports_and_decodes_through_real_flowstore(tmp_path):
    m = make_window(tmp_path)
    assert {v["version"] for v in m["ports"]} == {9, 10}
    t = Traffic(tmp_path, "leaf", lambda: 1002)
    snap = t.view()
    assert snap["state"] == "current"
    assert snap["summary"]["packets"] == 4 and snap["summary"]["bytes"] == 304
    assert snap["summary"]["flows"] == 2
    assert snap["summary"]["dscp"][0]["dscp"] == 46
    assert len(snap["ports"]) == 2 and len(snap["records"]) == 2
    assert snap["records"][0]["dport"] == 4789
    assert t.view()["summary"] == snap["summary"]
    assert "pcap" not in json.dumps(snap).lower()
    assert Traffic(tmp_path, "other", lambda: 1002).view()["state"] == "unavailable"
    assert Traffic(tmp_path, "leaf", lambda: 500).view()["state"] == "unavailable"
    assert Traffic(tmp_path, "leaf", lambda: 1800).view()["state"] == "stale"
    assert Traffic(tmp_path, "leaf", lambda: 1800).packet("1/1") is None
    assert t.packet("../1") is None
    assert t.packet("1/1") == capture(frame(), frame())


def test_scoped_capture_drops_management_fragments_and_excess_bytes(tmp_path):
    for ports, nets in (
        (["mgmt0"], ["192.0.2.0/24"]),
        (["1/1", "1/1"], ["192.0.2.0/24"]),
        (["1/1"], ["0.0.0.0/0"]),
        (["1/1"], []),
    ):
        with pytest.raises(ValueError):
            ex.Scope(ports, nets)
    o = ex.Exporter(ex.Scope(["1/1"], ["192.0.2.0/24"]))
    for f in [frame(ip="198.51.100.7"), frame(frag=1), frame() + b"extra", frame()[:-2], frame(protocol=3)]:
        m = o.encode("leaf", 998, 1001, {"1/1": capture(f)})
        assert not any(v.get("pcap") or v.get("wire") for v in m["ports"])
    raw = capture(frame())[:-3]
    assert not o.encode("leaf", 998, 1001, {"1/1": raw})["ports"][0].get("wire")


def test_corruption_cannot_claim_receipt_or_deliver_a_capture(tmp_path):
    for key in ("wire", "pcap"):
        m = make_window(tmp_path)
        m["ports"][0][key] = base64.b64encode(b"broken").decode()
        (tmp_path / "latest.json").write_text(json.dumps(m))
        t = Traffic(tmp_path, "leaf", lambda: 1002)
        assert t.view()["state"] == "unavailable" and t.packet("1/1") is None
    (tmp_path / "latest.json").rename(tmp_path / "bad")
    (tmp_path / "latest.json").symlink_to(tmp_path / "bad")
    assert Traffic(tmp_path, "leaf", lambda: 1002).view()["state"] == "unavailable"


def test_dedup_history_and_timeout(tmp_path):
    make_window(tmp_path)
    now = [1001]
    t = Traffic(tmp_path, "leaf", lambda: now[0])
    assert len(t.view()["history"]) == 1
    assert len(t.view()["history"]) == 1
    now[0] += 63
    make_window(tmp_path, 1063)
    assert len(t.view()["history"]) == 2
    assert t.view()["summary"]["flows"] == 4
    now[0] += 200
    assert t.view()["state"] == "stale" and t.packet("1/1") is None
    now[0] += 1000
    assert not t.view().get("records")
