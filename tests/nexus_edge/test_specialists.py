"""Specialist authority must outlive the request, its cache and the UI read."""

from types import SimpleNamespace

import pytest
from nxos import federation as mod


@pytest.fixture
def client(monkeypatch, env):
    clock = [900]
    rows = {r: dict(member="lab/" + r, name=r, state="active", scoped=True, live=True) for r in mod.ROLES}
    reports = {
        r: dict(
            task="task-123456789",
            member=row["member"],
            at=clock[0],
            result=dict(
                member=r,
                device="LEAF-A",
                version="10.x",
                at=clock[0],
                state="absent",
                count=0,
                records=[],
                missing=[],
                advisories=[],
                checks=[],
            ),
        )
        for r, row in rows.items()
    }
    calls = []
    state = dict(state="current", finished=900, tables=dict(host="LEAF-A", version=dict(version="10.x")))
    fabric = SimpleNamespace(view=lambda: state)
    f = mod.Federation(dict(env, NETCLAW_NXOS_FEDERATION="1"))
    behavior = SimpleNamespace(removed=False, fail=False)

    def rpc(req="status"):
        if req == "members":
            return dict(enabled=True, rows=list(rows.values()))
        if req == "incidents":
            return dict(enabled=False)
        if req == "status":
            return dict(available=True, identity="test", peers=[], target="peer")
        calls.append(req)
        name = req.split("/")[1]
        if behavior.fail:
            raise TimeoutError
        if behavior.removed:
            rows[name]["scoped"] = False
        return reports[name]

    monkeypatch.setattr(mod, "request", rpc)
    monkeypatch.setattr(mod, "time", SimpleNamespace(time=lambda: clock[0], monotonic=lambda: clock[0]))
    return SimpleNamespace(**locals())


def test_recent_task_does_not_renew_old_provider_observation(client):
    c = client
    c.reports["psirt"]["result"]["observed"] = c.clock[0] - 360
    c.f.run("psirt", c.fabric)
    status = c.f.view()
    assert status["reports"]["psirt"]["stale"]
    assert "current" in mod.member_answer({"federation": status}, "psirt")
    repeated = c.f.run("psirt", c.fabric)
    assert repeated["stale"] and repeated["cached"] and len(c.calls) == 1


@pytest.mark.parametrize("name", mod.ROLES)
@pytest.mark.parametrize(
    "revocation", [{"scoped": False}, {"live": False}, {"state": "retired"}, {"member": "wrong"}]
)
def test_revocation_removes_cached_evidence(client, name, revocation):
    c = client
    assert c.f.run(name, c.fabric)["result"]["member"] == name
    assert c.f.run(name, c.fabric)["cached"]
    assert c.calls == ["check/" + name]
    assert not c.f.view()["reports"][name]["stale"]
    c.rows[name].update(revocation)
    with pytest.raises(ValueError):
        c.f.run(name, c.fabric)
    assert name not in c.f.view()["reports"]
    assert "authenticated" in mod.member_answer(dict(federation=c.f.view()), name)


@pytest.mark.parametrize("name", mod.ROLES)
def test_withdrawal_during_read_fails(client, name):
    client.behavior.removed = True
    with pytest.raises(ValueError):
        client.f.run(name, client.fabric)
    assert not client.f.view()["reports"]


@pytest.mark.parametrize(
    "conflict",
    [
        dict(member="netbox"),
        dict(version="wrong"),
        dict(at=700),
        dict(at=907),
        dict(device="B"),
        dict(at=float("nan")),
    ],
)
def test_mismatch_stale_and_future_results(client, conflict):
    client.reports["pyats"]["result"].update(conflict)
    with pytest.raises(ValueError):
        client.f.run("pyats", client.fabric)
    assert not client.f.view()["reports"]


def test_failure_and_clock_reversal(client):
    c = client
    c.f.run("netbox", c.fabric)
    c.clock[0] = 890
    assert c.f.view()["reports"]["netbox"]["stale"]
    c.clock[0] = 950
    c.behavior.fail = True
    with pytest.raises(TimeoutError):
        c.f.run("netbox", c.fabric)
    before = c.f.view()["reports"]["netbox"]
    assert before["stale"] and before["failed"] == 950
    assert "authenticated" in mod.member_answer(dict(federation=c.f.view()), "netbox")


def test_agent_diagnostic_limits(client):
    c = client
    for name in mod.ROLES:
        c.f.run(name, c.fabric)
    s = dict(federation=c.f.view())
    assert "No exact" in mod.member_answer(s, "netbox")
    assert "same sample" in mod.member_answer(s, "genie")
    assert "before assessing exposure" in mod.member_answer(s, "psirt")
    assert "Applicability" in mod.member_answer(s, "cve")
    j = dict(
        enabled=True,
        available=True,
        device="Leaf",
        active=[],
        history=[],
        delivery=dict(parent=dict(state="pending"), peer=dict(state="acknowledged", version=22)),
    )
    s["federation"]["incidents"] = j
    out = mod.member_answer(s, "did the parent get the alert")
    assert (
        "Parent delivery · pending" in out
        and "Peer delivery · acknowledged" in out
        and "human action" in out
    )
