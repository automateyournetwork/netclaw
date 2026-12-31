"""AEtest health and parser agreement are independent evidence."""

import importlib.util
import json
from pathlib import Path

import pytest
from nxos import assessment, directory, federation
from nxos.answer import delegated_answer

SOURCE = Path(__file__).resolve().parents[2] / "deploy/catalyst-edge/nexus/verify_genie.py"
spec = importlib.util.spec_from_file_location("nexus_genie", SOURCE)
genie = importlib.util.module_from_spec(spec)
spec.loader.exec_module(genie)
NOW = 200000


def test_sections_and_parser_keys_match_the_existing_member_scope():
    assert set(genie.SECTIONS) == set(assessment.AETEST)
    assert set(genie.COMMANDS) == assessment.PARSER_KEYS


@pytest.mark.parametrize(
    ("signal", "row", "expected"),
    [
        ("ospf", {"state": "FULL/ -", "total_neighbors": 1, "neighbor_router_id": "test"}, True),
        ("ospf", {"state": "EXSTART", "total_neighbors": 1, "neighbor_router_id": "test"}, False),
        ("ospf", {"state": "FULL", "total_neighbors": 2, "neighbor_router_id": "test"}, None),
        ("isis", {"state": "UP", "neighbor_snpa": {}}, True),
        ("isis", {"state": "Down", "neighbor_snpa": {}}, False),
        ("evpn", {"state": "established", "configuredpeers": 1, "remoteas": 64520}, True),
        ("evpn", {"state": "idle", "configuredpeers": 1, "remoteas": 64520}, False),
        ("evpn", {"state": "established", "configuredpeers": 2, "remoteas": 64520}, None),
        ("nve", {"peer_state": "unknown"}, None),
        ("nve", {"a": {"peer_state": "up"}, "b": {"peer_state": "down"}}, False),
        ("vni", {"vni_state": "up"}, True),
        ("vni", {"vni_state": "down"}, False),
        ("vni", {}, None),
    ],
)
def test_observed_health(signal, row, expected):
    assert genie.health(signal, {signal: row}) is expected


@pytest.mark.parametrize(
    ("idle", "used", "cpu", "memory"),
    [(10.0, 90, True, True), (3.55, 91, False, False), (True, -1, None, None), (101, 101, None, None)],
)
def test_resource_boundaries(idle, used, cpu, memory):
    tables = {
        "resources": {
            "cpu_state": {"cpu_state_idle": idle},
            "memory_usage": {"memory_usage_used_kb": used, "memory_usage_total_kb": 100},
        }
    }
    assert genie.health("cpu", tables) is cpu
    assert genie.health("memory", tables) is memory


def result():
    return {
        "state": "agrees",
        "member": "pyats",
        "device": "Leaf",
        "version": "10.6(2)",
        "at": NOW,
        "checks": [
            {"key": key, "state": "agrees", "edge": 2, "genie": 2} for key in sorted(assessment.PARSER_KEYS)
        ],
        "aetest": {section: "passed" for section in genie.SECTIONS},
    }


def assessment_of(data, now=NOW):
    row = {**assessment.report("pyats", data), "at": NOW, "stale": False}
    return assessment.assessment("pyats", row, now)


def test_matching_parser_counts_cannot_clear_a_failed_or_missing_aetest():
    data = result()
    assert assessment_of(data)[0] == "ok"
    assert assessment_of(data, NOW + 151)[0] == "unknown"
    data["aetest"]["cpu"] = "failed"
    status, text = assessment_of(data)
    assert status == "warn" and "9 of 9" in text and "6 passed, 1 failed" in text
    data["aetest"]["cpu"] = "unknown"
    assert assessment_of(data)[0] == "unknown"
    data.pop("aetest")
    assert assessment_of(data)[0] == "unknown"


def test_passing_aetest_cannot_clear_disagreement():
    data = result()
    data["state"] = "review"
    data["checks"][1].update(edge=3, state="review")
    state, text = assessment_of(data)
    assert state == "warn" and "8 of 9" in text and "7 passed" in text
    assert len(text) <= 160


@pytest.mark.parametrize("defect", ["extra", "missing", "invalid", "duplicate", "unmeasured", "wrong"])
def test_incomplete_or_malformed_data_never_passes(defect):
    data = result()
    if defect == "extra":
        data["aetest"]["private"] = "passed"
    elif defect == "missing":
        data["aetest"].pop("nve")
    elif defect == "invalid":
        data["aetest"]["vni"] = "private"
    elif defect == "duplicate":
        data["checks"][1] = data["checks"][0]
    elif defect == "unmeasured":
        data["checks"][1]["genie"] = None
    else:
        data["checks"][1]["edge"] = 42
    assert assessment_of(data)[0] != "ok"
    assert "private" not in json.dumps(assessment.report("pyats", data))
    if defect in ("extra", "missing", "invalid"):
        assert not directory.specialist("pyats", "Leaf", json.dumps(data), NOW)["aetest"]


def test_answers_and_peer_projection_include_only_scoped_sections():
    data = result()
    data["aetest"].update(cpu="failed", vni="unknown")
    data["note"] = "private"
    data["checks"][0]["extra"] = "private"
    saved = {"pyats": {"member": "leaf/pyats", "result": data}}
    local = federation.member_answer({"federation": {"reports": saved}}, "aetest")
    peer = directory.specialist("pyats", "Leaf", json.dumps(data), NOW)
    assert "private" not in json.dumps(peer)
    jobs = [{"state": "completed", "code": "pyats", "result": peer}]
    remote = delegated_answer({"enabled": True, "rows": [], "jobs": jobs}, "remote aetest")
    for text in (local, remote):
        assert "AEtest · 5 of 7 passed" in text
        assert "Failed · CPU" in text and "Unknown · VNIs" in text and "private" not in text
