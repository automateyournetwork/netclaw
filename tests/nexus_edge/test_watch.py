"""Independent clocks, channels and samples for the on-switch watch."""

from types import SimpleNamespace
import json

import pytest

from nxos.watch import Ledger, Monitor, local_conditions, read_summary


def local(*missing, state="current", at=999):
    return dict(
        state=state,
        finished=at,
        findings=[
            dict(card="underlay", title="Expected ospf missing", detail=name, severity="critical")
            for name in missing
        ],
    )


def report(now, state, sides=("A",), name="ospf"):
    rows = (
        []
        if state == "absent"
        else [dict(id=name, title=name, state=state, left="port 1", right="port 2", affected=list(sides))]
    )
    return dict(
        devices=["A", "B"],
        checks=rows,
        counts={},
        at=now,
        collected=[now - 4, now - 2],
        skew_s=2,
        expires=now + 140,
        skipped=[name] if not rows else [],
    )


def test_entity_stability_partial_and_restart(tmp_path):
    path = tmp_path / "records.json"
    ledger = Ledger("A", path)
    monitor = Monitor(None, SimpleNamespace(view=lambda: s), ledger)
    s = local("Et1", "Et2")
    monitor.sample(1000)
    assert len(ledger.live) == 2
    s = local("Et1", state="partial", at=1010)
    monitor.sample(1011)
    again = Ledger("A", path)
    assert {r["phase"] for r in again.live.values() if r["topic"] == "underlay"} == {"active", "unknown"}
    s = local(at=1030)
    monitor.sample(1032)
    monitor.sample(1035)
    assert {r["phase"] for r in ledger.live.values()} == {"recovering"}
    s = local(state="stale", at=1030)
    monitor.sample(1210)
    assert all(r["phase"] == "unknown" for r in Ledger("A", path).live.values() if r["topic"] == "underlay")
    for tick in (1220, 1230):
        s = local(at=tick)
        monitor.sample(tick + 1)
    assert not ledger.live and len(ledger.history) == 3
    assert not path.stat().st_mode & 0o077
    with pytest.raises(ValueError):
        Ledger("B", path)


def test_entity_changes_state_does_not_duplicate():
    def problem(state):
        item = local("Eth1/1")
        item["findings"][0]["title"] = "OSPF Eth1/1 · " + state
        return local_conditions(item)[0]["key"]

    assert problem("INIT") == problem("EXSTART")


def test_separate_scopes_corroboration_absence_and_replay(tmp_path):
    path = tmp_path / "watch.json"
    journal = Ledger("A", path)
    assert journal.record_pair(report(1000, "fault"), "1")
    assert not journal.live["comparison-ospf"]["corroborated"]
    assert journal.record_pair(report(1100, "fault", ("A", "B")), "2")
    assert journal.live["comparison-ospf"]["corroborated"]
    assert journal.record_pair(report(1200, "aligned"), "3")
    assert not journal.record_pair(dict(report(1300, "aligned"), collected=[1196, 1299]), "4")
    assert journal.live["comparison-ospf"]["clean"] == 1
    for clock, verdict in ((1400, "absent"), (1500, "unknown")):
        journal.record_pair(report(clock, verdict), str(clock))
        assert journal.live["comparison-ospf"]["phase"] == "unknown"
    journal.record_pair(report(1600, "aligned"), "6")
    assert journal.live["comparison-ospf"]["clean"] == 1
    assert journal.view(1750)["active"][0]["stale"]
    journal = Ledger("A", path)
    journal.record_pair(report(1800, "aligned"), "7")
    assert not journal.live and journal.history[0]["phase"] == "resolved"


def test_no_extra_confirmation_from_duplicate_or_invalid_clock(tmp_path):
    path = tmp_path / "journal.json"
    ledger = Ledger("A", path)
    ledger.transition("local", local_conditions(local("p1")), 1000)
    for ts in (900, 1000, float("nan"), float("inf")):
        assert not ledger.transition("local", [], ts)
    assert ledger.live and not ledger.history
    assert ledger.view(900)["active"][0]["stale"]
    ledger.transition("local", [], 1010, False)
    assert Ledger("A", path).live == ledger.live
    assert ledger.view(1010)["active"][0]["phase"] == "unknown"


def test_bound_and_reserve_interactive_capacity(tmp_path):
    path = tmp_path / "journal.json"
    ledger = Ledger("A", path)
    for i in range(24):
        assert ledger.reserve(1000 + 75 * i, True)
    assert not ledger.reserve(1000 + 75 * 24, True)
    assert not ledger.reserve(1020, False)
    for i in range(94):
        assert ledger.reserve(3700 + 900 * i, False)
    assert not Ledger("A", path).reserve(87400 - 2, True)
    assert Ledger("A", path).reserve(87500, True)


def test_summary_contains_classifications_only_and_expires(tmp_path):
    env = dict(NETCLAW_NXOS_DEVICE="A", OPENCLAW_STATE_DIR=str(tmp_path), NETCLAW_NXOS_INCIDENTS="1")
    l = Ledger("A", tmp_path / "nexus-incidents.json")
    l.transition("local", local_conditions(local("private port name")), 1000)
    assert read_summary(env, 1001)["open"] == 1 and "private" not in json.dumps(read_summary(env, 1001))
    assert read_summary(env, 1200) is None and read_summary(env, 980) is None
    assert read_summary(dict(env, NETCLAW_NXOS_DEVICE="B"), 1001) is None
    assert read_summary(dict(env, NETCLAW_NXOS_INCIDENTS="0"), 1001) is None


def test_missing_or_truncated_cards_never_clear_existing():
    s = local("Eth1/2")
    f = SimpleNamespace(view=lambda: s)
    ledger = Ledger("A")
    monitor = Monitor(None, f, ledger)
    monitor.sample(1000)
    original = next(iter(ledger.live))
    for at in (1010, 1020):
        s = local(at=at)
        s["cards"] = [dict(id="underlay", state="disabled")]
        monitor.sample(at)
    for at in (1030, 1040):
        s = local(*(str(i) for i in range(80)), at=at)
        monitor.sample(at)
    assert ledger.live[original]["phase"] == "unknown"
    assert not ledger.history


def test_failed_second_read_does_not_burn_quota():
    ledger = Ledger("A")
    ledger.record_pair(report(1000, "fault"), "task")
    attempts = []

    def call():
        attempts.append(True)
        raise TimeoutError

    p = dict(identity="B", state="federated", channel_state="up", pinned=True)
    broker = SimpleNamespace(
        target="B", request=call, status=lambda: dict(target="B", peers=[p]), members=lambda: dict(rows=[])
    )
    m = Monitor(broker, SimpleNamespace(view=lambda: local(at=t - 1)), ledger)
    for t in range(1010, 1710, 15):
        m.tick(t)
    assert len(attempts) == 1 and ledger.live["comparison-ospf"]["phase"] == "unknown"


def test_only_explicit_no_policy_is_a_control_plane_finding():
    from nxos.fabric import findings

    def watch(data):
        return local_conditions(dict(state="current", findings=findings(data, {}, {})))

    assert watch({}) == watch({"copp": {}}) == watch({"copp": {"policy": "attached"}}) == []
    (row,) = watch({"copp": {"policy": None}})
    assert row["severity"] == "warning" and row["topic"] == "controlplane"
    assert "CPU" in row["next"]
