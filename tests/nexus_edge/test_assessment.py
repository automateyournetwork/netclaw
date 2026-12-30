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
