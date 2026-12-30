"""Regression checks for the distinct failure signals during switch recovery."""

import importlib.util
from pathlib import Path
from types import SimpleNamespace
import time
import uuid

import pytest

from nxos.answer import answer, card
from nxos.fabric import cards, findings
from nxos.operations import decode
from nxos.parse import ospf
from nxos.peer import observation
from nxos.watch import Ledger, Monitor, local_conditions


def test_intended_path_with_no_neighbor_and_an_unreadable_neighbor_table():
    brief = ospf(
        """OSPF Process ID FABRIC VRF default
Total number of interfaces: 5
Lo0 1 0.0.0.0 1 LOOPBACK 0 up
Eth1/3 2 0.0.0.0 40 P2P 0 up
Eth1/4 3 0.0.0.0 40 P2P 1 up
Eth1/5 4 0.0.0.0 40 P2P 0 up
Eth1/6 5 0.0.0.0 40 P2P 0 down
""",
        True,
    )
    errors = {"ospf": "unrecognized"}
    tables = {"spines": brief, "portmtu": {}}
    wanted = {"ospf": ["Lo0", "Eth1/3", "Eth1/4", "Eth1/6"]}
    s = dict(
        tables=tables,
        findings=findings(tables, errors, wanted),
        errors=errors,
        cards=cards(tables, errors, []),
        state="partial",
        age=8,
    )
    c = card(s, "underlay")
    assert c["state"] == "partial" and "ospf" in c["errors"]
    assert [i["title"] for i in c["findings"]] == ["No OSPF neighbor on Eth1/3"]
    assert "0 neighbors" in c["findings"][0]["detail"]
    assert "No OSPF neighbor on Eth1/3" in answer(s, "Check OSPF")
    assert {i["topic"] for i in local_conditions(s)} == {"collector", "underlay"}
    assert "ospf" not in tables
    for t, e, intent in (
        (tables, errors, {}),
        ({}, errors, wanted),
        (tables, {**errors, "spines": "timeout"}, wanted),
        ({"spines": [brief[1], dict(brief[1], process="OTHER", neighbors=1)]}, errors, wanted),
    ):
        assert not any(i["card"] == "underlay" for i in findings(t, e, intent))


def test_neighbor_rows_take_precedence_and_missing_path_is_reported_once():
    brief = dict(interface="Eth1/3", type="P2P", state="up", neighbors=0)
    adj = dict(interface="Eth1/3", state="FULL", mtu=9000)
    for rows, n in (([adj], 0), ([dict(adj, state="INIT")], 1), ([], 1)):
        f = findings({"spines": [brief], "ospf": rows}, {}, {"ospf": ["Eth1/3"]})
        assert len(f) == n


def test_polled_ntp_peer_is_visible_but_not_selected():
    rows = decode(
        "ntp",
        "Total peers : 2\n=192.0.2.5   0.0.0.0   8 16 377 0.007management\n"
        "*192.0.2.6   0.0.0.0   8 16 377 0.008management\n",
    )
    assert rows == [dict(peer="192.0.2.5", selected=False), dict(peer="192.0.2.6", selected=True)]
    assert decode("ntp", "=192.0.2.5 0.0.0.0 16 16 0 0.000management\n") == rows[:1]
    assert decode("ntp", "Total peers : 0\n") == []
    with pytest.raises(ValueError):
        decode("ntp", "")
    with pytest.raises(ValueError):
        decode("ntp", "peer data unavailable")


@pytest.fixture
def broker(monkeypatch):
    root = Path(__file__).resolve().parents[2] / "deploy" / "catalyst-edge" / "nexus"
    monkeypatch.syspath_prepend(str(root))
    spec = importlib.util.spec_from_file_location("nexus_report", root / "report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.Broker.__new__(mod.Broker)


def view(name, at, cpu=5):
    return dict(
        state="current",
        finished=at,
        tables=dict(host=name, resources=dict(cpu=cpu, memory=40)),
    )


def test_live_dashboard_comparison_updates_existing_ledger_once(broker):
    now = time.time()
    source = SimpleNamespace(view=lambda: sample)
    ledger = Ledger("A")
    broker.target = "peer"
    broker.device = "B"
    broker.monitor = Monitor(broker, source, ledger)

    def read():
        return dict(peer=broker.target, observation=other, request_id=task, cached=cached)

    broker.request = read
    sample = view("A", now - 80)
    other = observation(view("B", now - 79, 97))
    task, cached = str(uuid.uuid4()), False
    assert broker.operator_observation() == read()
    alert = ledger.live["comparison-capacity"]
    assert alert["clean"] == 0
    sample, other = view("A", now - 44), observation(view("B", now - 43))
    task, cached = str(uuid.uuid4()), True
    broker.operator_observation()
    assert alert["clean"] == 0
    cached = False
    broker.operator_observation()
    assert alert["clean"] == 1
    broker.operator_observation()  # same receipt
    task = str(uuid.uuid4())
    broker.operator_observation()  # different receipt, same underlying samples
    assert ledger.live["comparison-capacity"]["clean"] == 1
    sample = view("A", now - 5)
    other = observation(view("B", now - 3))
    sample["state"] = "partial"
    broker.operator_observation()
    assert ledger.live["comparison-capacity"]["clean"] == 1
    sample["state"] = "current"
    other["state"] = "partial"
    broker.operator_observation()
    assert ledger.live["comparison-capacity"]["clean"] == 1
    other["state"] = "current"
    broker.operator_observation()
    assert "comparison-capacity" not in ledger.live
    assert ledger.quota == []
    assert ledger.last_pair["task"] == task
    broker.monitor = None
    assert broker.operator_observation() == read()


@pytest.mark.parametrize("defect", ["peer", "device", "clock", "request"])
def test_operator_comparison_rejects_unverified_observation(broker, defect):
    now = time.time()
    broker.target, broker.device = "peer", "B"
    broker.monitor = Monitor(broker, SimpleNamespace(view=lambda: view("A", now)), Ledger("A"))
    broker.request = lambda: dict(
        peer="other" if defect == "peer" else broker.target,
        request_id="invalid" if defect == "request" else str(uuid.uuid4()),
        observation=observation(view("C" if defect == "device" else "B", now - 500 if defect == "clock" else now)),
        cached=False,
    )
    with pytest.raises(ValueError):
        broker.operator_observation()
    assert not broker.monitor.ledger.last_pair
