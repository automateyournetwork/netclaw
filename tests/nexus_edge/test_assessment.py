"""The parent needs separate evidence for routing, providers and exposure."""

import json
import os
from types import SimpleNamespace

import pytest
from nxos import assessment as a
from nxos.advertise import projection, received

NOW = 200000
DEVICE = "Leaf"
RELEASE = "10.6(2)"


def inputs():
    results = {
        "psirt": {
            "state": "advisories_found",
            "count": 7,
            "truncated": False,
            "advisories": [
                {"severity": k, "title": "private"} for k in ["Critical"] * 5 + ["High", "Medium"]
            ],
        },
        "cve": {"state": "verified", "count": 18, "records": [{"id": "private"}] * 18, "missing": []},
        "netbox": {"state": "absent", "count": 0, "site": "private"},
        "pyats": {
            "state": "review",
            "checks": [{"state": "agrees"}] * 7 + [{"state": "unknown"}, {"state": "review"}],
        },
    }
    members = [
        {"name": k, "member": "private-" + k, "live": True, "scoped": True, "state": "active"}
        for k in results
    ]
    return {
        "available": True,
        "members": {"rows": members},
        "failed": {},
        "reports": {
            k: {
                "at": NOW,
                "stale": False,
                "member": "private-" + k,
                "result": dict(v, device=DEVICE, member=k, at=NOW - 1, version=RELEASE),
            }
            for k, v in results.items()
        },
    }


def card():
    return {
        "at": NOW,
        "current": True,
        "local_revision": "0" * 24,
        "open": 0,
        "uncertain": 0,
        "conditions": [],
        "resolved": [],
    }


def payload(data):
    feeds = {name: {"state": "current", "last": NOW - 2, "detail": "private"} for name in a.FEEDS.values()}
    return a.edge_payload(DEVICE, RELEASE, feeds, data, NOW)


def indexed(edge, system=None, now=NOW, current=True):
    _, checks = a.details(system or {}, edge, dict(card(), current=current), now)
    assert len(checks) == len({x["id"] for x in checks}) == 34
    return {x["id"]: x for x in checks}


def test_healthy_members_and_zero_incidents_do_not_clear_advisories():
    edge = payload(inputs())
    checks = indexed(edge)
    assert "private" not in json.dumps([edge, checks])
    assert len(json.dumps(edge)) < 4096
    for role in a.ROLES:
        assert checks["member-" + role]["status"] == "ok"
        assert checks["result-" + role]["status"] == "warn"
    assert "7 release candidates. 5 Critical, 1 High, 1 Medium" in checks["result-psirt"]["evidence"]
    assert "unconfirmed" in checks["result-psirt"]["evidence"]
    assert "18 NVD" in checks["result-cve"]["evidence"]
    assert "7 of 9" in checks["result-pyats"]["evidence"]
    assert "No exact" in checks["result-netbox"]["evidence"]
    assert "software export" in checks["feed-ipfix"]["evidence"]
    assert "release candidates" in a.headline(card(), list(checks.values()))
    g = a.grade(list(checks.values()))
    parent = projection(dict(card(), assessment=g), NOW)
    assert parent["status"] == "yellow" and parent["open"] == 0 and g["review"] == 4
    assert received(parent, NOW) == parent and received(parent, NOW + 151) is None
    assert not received(dict(parent, status="green"), NOW)


@pytest.mark.parametrize(
    "bad",
    [
        "identity",
        "member",
        "release",
        "device",
        "expired",
        "future",
        "failed",
        "scope",
        "live",
        "duplicate",
    ],
)
def test_mismatched_or_unavailable_member_cannot_attest(bad):
    f = inputs()
    row = f["members"]["rows"][0]
    r = f["reports"]["psirt"]
    if bad == "identity":
        r["member"] = "other"
    elif bad == "member":
        r["result"]["member"] = "cve"
    elif bad == "release":
        r["result"]["version"] = "9.9(9)"
    elif bad == "device":
        r["result"]["device"] = "other"
    elif bad == "expired":
        r["result"]["observed"] = NOW - 86401
    elif bad == "future":
        r["result"]["at"] = NOW + 6
    elif bad == "failed":
        f["failed"]["psirt"] = NOW
    elif bad == "scope":
        row["scoped"] = False
    elif bad == "duplicate":
        f["members"]["rows"].append(row)
    else:
        row["live"] = False
    edge = payload(f)
    assert "psirt" not in edge["reports"]
    assert indexed(edge)["result-psirt"]["status"] == "unknown"


def test_provider_cache_is_not_a_new_clean_result():
    f = inputs()
    r = f["reports"]["psirt"]["result"]
    r["observed"] = NOW - 3600
    result = indexed(payload(f))["result-psirt"]
    assert (
        result["status"] == "warn"
        and "Previous result" in result["evidence"]
        and result["ran_ago_s"] == 3600
    )
    r.update(state="none_published", count=0, advisories=[])
    assert indexed(payload(f))["result-psirt"]["status"] == "unknown"
    r["observed"] = NOW
    assert indexed(payload(f))["result-psirt"]["status"] == "ok"
    f["reports"]["psirt"]["stale"] = True
    assert indexed(payload(f))["result-psirt"]["status"] == "unknown"
    for state in ("no references", "partial", "unreachable", "verified"):
        f["reports"]["cve"]["result"].update(state=state, count=0, records=[])
        assert indexed(payload(f))["result-cve"]["status"] != "ok"


@pytest.mark.parametrize("missing", ["truncated", "observed", "advisories"])
def test_no_advisory_pass_requires_complete_coverage_and_source_time(missing):
    f = inputs()
    result = f["reports"]["psirt"]["result"]
    result.update(state="none_published", count=0, advisories=[], observed=NOW)
    result.pop(missing)
    assert indexed(payload(f))["result-psirt"]["status"] == "unknown"


def test_incomplete_list_retains_known_cisco_findings():
    f = inputs()
    result = f["reports"]["psirt"]["result"]
    result.update(truncated=True, count=49)
    check = indexed(payload(f))["result-psirt"]
    assert check["status"] == "warn"
    assert "Partial list includes 5 Critical" in check["evidence"]


def test_gauges_bound_and_independent_of_container_resources():
    t = {"resources": {"cpu": 0, "memory": 92.5}, "environment": {"temperatures": []}}
    s = a.system_sample(t)
    assert s["gauges"] == {"cpu_pct": 0, "mem_pct": 92.5}
    rows = indexed({}, s)
    assert rows["cpu"]["status"] == "ok" and rows["memory"]["status"] == "critical"
    assert rows["temperature"]["status"] == "unknown"
    assert projection(dict(card(), assessment=a.grade(list(rows.values()))), NOW)["status"] == "red"
    t["environment"]["temperatures"] = [{"celsius": 62, "minor": 60, "major": 80}]
    s = a.system_sample(t)
    assert s["gauges"]["temp_c"] == 62 and indexed({}, s)["temperature"]["status"] == "warn"
    t["environment"]["temperatures"][0]["celsius"] = 82
    assert indexed({}, a.system_sample(t))["temperature"]["status"] == "critical"
    for value in (True, 10**600, -1, float("nan"), "90", 100.1):
        t["resources"]["cpu"] = value
        assert "cpu_pct" not in a.system_sample(t)["gauges"]
    for table in ("interface", "environment", "gateways", "ntp", "counters", "resources"):
        a.system_sample({table: ["malformed"]})
    assert all(r["status"] != "ok" for r in indexed(payload(inputs()), s, current=False).values())


def test_no_raw_text_or_forged_clean_results():
    system = {"states": {"temperature": "ok", "cpu": "ok", "copp": "private"}, "gauges": {"cpu_pct": 95}}
    checks = indexed({"feeds": {"log": {"state": "private"}}}, system)
    assert checks["cpu"]["status"] == "critical"
    assert checks["temperature"]["status"] == checks["feed-log"]["status"] == "unknown"
    assert "private" not in json.dumps(checks)
    for name, result in [
        ("psirt", {"state": "none_published", "count": 0, "truncated": True}),
        ("psirt", {"state": "advisories_found", "count": 1, "advisories": [None]}),
        ("cve", {"state": "verified", "count": 1, "records": []}),
        ("pyats", {"state": "review", "checks": [{"state": "agrees"}]}),
        ("netbox", {"state": "matched", "count": 1}),
    ]:
        r = a.report(name, result)
        assert a.assessment(name, dict(r, stale=False, at=NOW), NOW)[0] != "ok"
    g = a.grade(list(checks.values()))
    for change in (
        {"review": 41},
        {"unknown": True},
        {"revision": "x"},
        {"comment": "private"},
        {"total": 0},
    ):
        with pytest.raises(ValueError):
            projection(dict(card(), assessment=dict(g, **change)), NOW)


def test_no_promotion_of_quiet_flows_or_aged_operator_reads():
    edge = payload(inputs())
    edge["feeds"]["traps"].update(state="quiet")
    edge["feeds"]["netconf"].update(state="verified", last=NOW - 160)
    edge["feeds"]["netflow"].update(state="quiet")
    rows = indexed(edge)
    assert rows["feed-traps"]["status"] == rows["feed-netflow"]["status"] == "unknown"
    assert rows["feed-netconf"]["status"] == "warn"
    assert rows["feed-netconf"]["ran_ago_s"] == 160
    assert a.grade(list(rows.values())) != a.grade(list(indexed(payload(inputs())).values()))


def test_missing_or_untrusted_handoff_never_used(tmp_path, monkeypatch):
    env = {"NETCLAW_NXOS_HUD_DETAIL": "1", "NETCLAW_NXOS_DEVICE": DEVICE}
    monkeypatch.setattr(a, "Path", lambda s: tmp_path)
    f = tmp_path / "health.json"
    f.write_text(json.dumps(payload(inputs())))
    assert a.read_edge(env, RELEASE, NOW) == {}
    with pytest.raises(ValueError):
        a.write_edge(tmp_path, payload(inputs()))
    assert a.read_edge({}, RELEASE, NOW) == {}
    # Simulate the expected Linux UID/GID and modes on the test runner.
    actual = os.fstat

    def expected(fd):
        return SimpleNamespace(st_uid=10001, st_gid=10002, st_mode=0o100640, st_size=actual(fd).st_size)

    monkeypatch.setattr(os, "fstat", expected)
    monkeypatch.setattr(
        type(tmp_path), "lstat", lambda p: SimpleNamespace(st_uid=10001, st_gid=10002, st_mode=0o42750)
    )
    assert a.read_edge(env, RELEASE, NOW) == payload(inputs())
    assert a.read_edge(env, "other", NOW) == a.read_edge(env, RELEASE, NOW + 46) == {}
    assert a.read_edge(dict(env, NETCLAW_NXOS_DEVICE="other"), RELEASE, NOW) == {}
    f.write_text("{}" * 2100)
    assert a.read_edge(env, RELEASE, NOW) == {}
    f.rename(tmp_path / "saved")
    f.symlink_to(tmp_path / "saved")
    assert a.read_edge(env, RELEASE, NOW) == {}


def test_local_coverage_matches_parent_with_different_receipt_and_provider_clocks():
    f = inputs()
    f["reports"]["psirt"]["result"]["observed"] = NOW - 7200
    f["reports"]["cve"]["result"]["observed"] = NOW - 86401
    f["reports"]["netbox"]["result"]["version"] = "other"
    f["members"]["rows"][-1]["scoped"] = False
    s = {
        "state": "current",
        "tables": {"host": DEVICE, "version": {"name": DEVICE, "version": RELEASE}},
        "federation": f,
    }
    expected = indexed(payload(f))
    rows = a.local_results(s, DEVICE, NOW)
    assert [r["role"] for r in rows] == list(a.ROLES)
    assert "private" not in json.dumps(rows)
    for row in rows:
        check = expected["result-" + row["role"]]
        assert (row["status"], row["detail"]) == (check["status"], check["evidence"])
    assert rows[0]["status"] == "warn" and rows[0]["observed_at"] == NOW - 7200
    assert "Previous result" in rows[0]["detail"]
    assert all(r["status"] == "unknown" and r["observed_at"] is None for r in rows[1:])
    for device, state in [(DEVICE, "stale"), ("other", "current")]:
        assert all(r["status"] == "unknown" for r in a.local_results(dict(s, state=state), device, NOW))


def test_netbox_observed_is_an_interface_count_not_a_clock():
    from nxos.federation import result_recent

    f = inputs()
    record = f["reports"]["netbox"]
    record["result"].update(state="matched", count=1, observed=7, documented=7, missing=[])
    assert result_recent(record, NOW)
    row = indexed(payload(f))["result-netbox"]
    assert row["status"] == "ok" and row["observed_at"] == NOW - 1
    record["result"].update(state="drift", missing=["private"])
    row = indexed(payload(f))["result-netbox"]
    assert row["status"] == "warn" and "differ" in row["evidence"]


def test_signed_in_overview_viz_and_chat_explain_connected_members_with_findings(env, monkeypatch):
    import time
    from copy import deepcopy

    from edge_app_main import build_app
    from nxos.federation import Federation
    from runtime import Runtime
    from starlette.testclient import TestClient

    now = int(time.time())
    f = inputs()
    f.update(enabled=True, peers=[])
    f["members"]["enabled"] = True
    for r in f["members"]["rows"]:
        r["heartbeat_age_s"] = 7
    for receipt in f["reports"].values():
        receipt["at"] = now
        receipt["result"].update(at=now - 7200)
        if receipt["result"]["member"] in ("psirt", "cve"):
            receipt["result"].update(at=now, observed=now - 7200)
    monkeypatch.setattr(Federation, "view", lambda self: deepcopy(f))
    monkeypatch.setattr(Federation, "run", lambda *args: pytest.fail("unexpected task"))
    rt = Runtime(dict(env, NETCLAW_NXOS_DEVICE=DEVICE))
    c = TestClient(build_app(rt), base_url="https://leaf.test")
    sample = rt.nexus.view()
    sample.update(state="current", age=2, finished=now - 2, findings=[])
    sample["tables"] = {"host": DEVICE, "version": {"name": DEVICE, "version": RELEASE}}
    monkeypatch.setattr(rt.nexus, "view", lambda: deepcopy(sample))
    api, viz = "/edge/api/nexus", "/edge/viz/api/snapshot"
    assert c.get(api).status_code == c.get(viz).status_code == 401
    c.cookies.set(rt.nexus_cookie, rt.sessions.create("viewer", 1, "viewer", "client"))
    snapshot, visual = c.get(api).json(), c.get(viz).json()
    results = snapshot["specialists"]
    assert len(results) == 4 and results == visual["specialists"]
    assert all(x["live"] and x["heartbeat_age_s"] == 7 for x in visual["risk_status"])
    assert all(x["status"] == "warn" and x["observed_at"] == now - 7200 for x in results)
    assert "private" not in json.dumps(visual)
    question = "Are we really green? What about the CVEs and PSIRT?"
    for text in (
        rt.nexus_turn(snapshot, question, []),
        rt.nexus_turn(snapshot, "Overall health?", []),
        c.get("/edge/api/posture").json()["header"],
        rt.nexus_context(snapshot, question),
    ):
        for piece in (
            "7 release candidates",
            "5 Critical",
            "18 NVD",
            "No exact",
            "7 of 9",
            "Previous result",
        ):
            assert piece in text
        assert "private" not in text
    reply = rt.nexus_turn(snapshot, question, [])
    assert "overlap" in reply and "applicability unconfirmed" in reply
    assert "No commands were sent" in rt.nexus_turn(snapshot, "Apply the PSIRT fix", [])
    f["members"]["rows"][0].update(live=False, scoped=False)
    revoked = c.get(viz).json()
    assert revoked["specialists"][0]["status"] == "unknown"
    assert revoked["risk_status"][0]["heartbeat_age_s"] is None
    assert "7 release candidates" not in rt.nexus_turn(c.get(api).json(), question, [])


def test_peer_incident_counts_cannot_clear_security_in_chat(monkeypatch):
    import time

    from nxos.answer import answer

    monkeypatch.setattr(time, "time", lambda: NOW)
    peer = {
        "open": 0,
        "uncertain": 0,
        "status": "green",
        "at": NOW - 10,
        "expires": NOW + 140,
        "current": True,
        "conditions": [],
        "local_revision": "private-revision",
    }
    journal = {
        "enabled": True,
        "available": True,
        "device": DEVICE,
        "remote": peer,
        "active": [],
        "history": [],
    }
    sample = {
        "state": "current",
        "age": 10,
        "findings": [],
        "tables": {"host": DEVICE},
        "specialists": [
            {
                "role": "psirt",
                "name": "Cisco PSIRT",
                "status": "warn",
                "detail": "7 release candidates.",
                "observed_at": NOW - 60,
            }
        ],
        "federation": {"device": "Partner", "incidents": journal},
    }
    for question in ("Are both leaves green?", "What did the peer incident watch see?"):
        result = answer(sample, question)
        assert "Peer incident report" in result and "0 open" in result and "UTC" in result
        assert "excludes specialist findings" in result
        assert "private-revision" not in result and "green" not in result.lower()
    assert "7 release candidates" in answer(sample, "Are both leaves green?")
    peer.update(current=False)
    assert "incomplete" in answer(sample, "peer incidents")
    peer.update(current=True, status="red", open=2, uncertain=1)
    result = answer(sample, "peer incidents")
    assert "critical" in result and "2 open" in result and "1 uncertain" in result
    for at, expiry in ((NOW - 151, NOW + 10), (NOW + 6, NOW + 150), (NOW - 30, NOW - 1)):
        peer.update(at=at, expires=expiry)
        assert "2 open" not in answer(sample, "peer incidents")
    journal["remote"] = None
    assert "No current peer incident report" in answer(sample, "Are both leaves green?")
    assert "No commands were sent" in answer(sample, "Apply a fix for the peer incidents")
