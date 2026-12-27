import pytest
from change_engine import ChangeEngine
from device import DeviceError
from policy import PolicyError
from conftest import session


def engine(switch, audit, tmp_path, **kw):
    return ChangeEngine(lambda: switch, audit, tmp_path / "chg", **kw)


def full(e, s, **kw):
    p = e.propose(s, "create", "vlan 999", "+ vlan 999", **kw)
    e.approve(p["id"], s)
    return p["id"]


def test_create_verify_delete_cycle_cli(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, cli=["vlan 999"], expect_present=["vlan 999"])
    assert e.apply(pid, s)["state"] == "verified" and "vlan 999" in switch.cfg
    p2 = e.propose(s, "delete", "vlan 999", "- vlan 999", cli=["no vlan 999"], expect_absent=["vlan 999"])
    e.approve(p2["id"], s)
    assert e.apply(p2["id"], s)["state"] == "verified" and "vlan 999" not in switch.cfg


def test_netconf_confirmed_commit_success(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, netconf="<vlan>999</vlan>", expect_present=["<vlan>999</vlan>"])
    assert e.apply(pid, s)["state"] == "verified"
    assert switch._confirmed_pending is False


def test_bad_change_rolls_back_cli(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, cli=["vlan 999"], expect_present=["vlan 777"])   # verification will fail
    out = e.apply(pid, s)
    assert out["state"] == "rolled_back" and switch.cfg == ["hostname cat9300"]
    assert any(r for r in open(audit.path) if "rolled_back" in r)


def test_bad_change_rolls_back_netconf(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, netconf="<x/>", expect_present=["nope"])
    assert e.apply(pid, s)["state"] == "rolled_back" and "<x/>" not in switch.cfg


def test_management_loss_restores(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, cli=["interface Gi0/0"], expect_present=["x"])
    switch.drop_after_apply = True
    out = e.apply(pid, s)       # verification loses the device -> treated as failure
    assert out["state"] == "rolled_back"
    assert switch.cfg == ["hostname cat9300"]


def test_requires_approval_and_roles(switch, audit, tmp_path):
    e = engine(switch, audit, tmp_path)
    p = e.propose(session(), "create", "vlan 5", "+", cli=["vlan 5"])
    with pytest.raises(PolicyError):
        e.apply(p["id"], session())                      # not approved
    with pytest.raises(PolicyError):
        e.propose(session("read-only"), "create", "vlan 5", "+", cli=["vlan 5"])
    with pytest.raises(PolicyError):
        e.propose(session("refused"), "create", "vlan 5", "+", cli=["vlan 5"])


def test_protected_needs_elevated(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    p = e.propose(s, "update", "app-hosting", "+", cli=["app-hosting appid x"])
    assert p["protected"]
    with pytest.raises(PolicyError) as ex:
        e.approve(p["id"], s)
    assert ex.value.code == "elevated_required"
    assert e.approve(p["id"], s, elevated=True)["state"] == "approved"


def test_forbidden_and_production_refused(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    with pytest.raises(PolicyError):
        e.propose(s, "update", "x", "+", cli=["reload"])
    with pytest.raises(PolicyError) as ex:
        engine(switch, audit, tmp_path, mode="production").propose(s, "create", "v", "+", cli=["vlan 1"])
    assert ex.value.code == "mode"


def test_lock_held_by_other_refuses_a_netconf_change(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, netconf="<vlan>9</vlan>", expect_present=["<vlan>9</vlan>"])
    switch.locked_by_other = True
    with pytest.raises(DeviceError):
        e.apply(pid, s)
    assert "<vlan>9</vlan>" not in switch.cfg


def test_cli_change_does_not_need_the_netconf_lock(switch, audit, tmp_path):
    """A switch without the candidate datastore refuses the NETCONF lock; a CLI-only change must still go through (snapshot, apply, verify)."""
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, cli=["vlan 9"], expect_present=["vlan 9"])
    switch.locked_by_other = True
    out = e.apply(pid, s)
    assert out["state"] == "verified" and "vlan 9" in switch.cfg


def test_unexpected_state_refused(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path, state_check=lambda t: "IOx is disabled"), session()
    pid = full(e, s, cli=["vlan 9"])
    with pytest.raises(PolicyError) as ex:
        e.apply(pid, s)
    assert ex.value.code == "unexpected_state" and switch.cfg == ["hostname cat9300"]


def test_audit_completeness(switch, audit, tmp_path):
    e, s = engine(switch, audit, tmp_path), session()
    pid = full(e, s, cli=["vlan 999"], expect_present=["vlan 999"])
    e.apply(pid, s)
    actions = [__import__("json").loads(l)["action"] for l in open(audit.path)]
    assert actions[:4] == ["propose", "approve", "snapshot", "apply"]
    assert audit.verify_chain()
