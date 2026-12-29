import sqlite3
from contextlib import closing

import pytest
from nxos.changes import Changes, Switch, TTL
from nxos import management
from nxos.resources import lines, plan, observe, target, digest
from policy import PolicyError

REQUEST = {"kind": "loopback", "key": "88", "password": "one-time-password"}


def propose(changes, user, op="create", new="Review"):
    return changes.handle("propose", user, dict(REQUEST, operation=op, value=new))


def ref(row):
    return dict(id=row["id"], hash=row["change_hash"])


def confirm(row):
    return dict(**ref(row), confirm=row["target"])


def signed(row):
    return dict(**confirm(row), password=REQUEST["password"])


def ready(changes, user):
    row = propose(changes, user)
    return changes.handle("approve", user, confirm(row))


def test_full_crud_session_separation_no_password_on_disk(changes, operator, leaf, tmp_path):
    for op, before, after in [
        ("create", None, "Stage one"),
        ("update", "Stage one", "Stage two"),
        ("delete", "Stage two", None),
    ]:
        assert changes.handle("read", operator, REQUEST)["value"] == before
        row = propose(changes, operator, op, after)
        assert row["state"] == "proposed" and row["before"] == before and row["after"] == after
        assert row["rollback_hash"] == digest(row["rollback"])
        assert leaf.current == before
        with pytest.raises(PolicyError, match="approver"):
            changes.handle("apply", operator, signed(row))
        approved = changes.handle("approve", operator, confirm(row))
        assert approved["state"] == "approved" and leaf.current == before
        done = changes.handle("apply", operator, signed(approved))
        assert done["state"] == "verified" and done["verified_digest"]
        assert changes.handle("read", operator, REQUEST)["value"] == after
        with pytest.raises(PolicyError):
            changes.handle("apply", operator, signed(approved))
    assert leaf.calls == [
        ["interface loopback88", "description Stage one"],
        ["interface loopback88", "description Stage two"],
        ["no interface loopback88"],
    ]
    assert len(changes.view(operator)["items"]) == 3
    assert changes.rt.audit.verify_chain()
    assert (changes.path.stat().st_mode & 0o777) == 0o600
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert REQUEST["password"].encode() not in path.read_bytes()


@pytest.mark.parametrize(
    "variant",
    [
        "wrong_hash",
        "confirmation",
        "extra",
        "approver",
        "drift",
        "down",
        "expired",
        "device",
        "role",
        "no_pass",
        "stale",
    ],
)
def test_apply_refuses_drift_replay_and_privilege_loss(variant, changes, operator, leaf):
    row = ready(changes, operator)
    data = signed(row)
    if variant == "wrong_hash":
        data["hash"] = "wrong"
    if variant == "confirmation":
        data["confirm"] = "loopback 99"
    if variant == "extra":
        data["command"] = "show version"
    if variant == "approver":
        operator["user"] = "other"
    if variant == "drift":
        leaf.current = "Someone else"
    if variant == "down":
        leaf.up = False
    if variant == "expired":
        leaf.t += TTL + 1
    if variant == "device":
        changes.env["NXOS_HOST"] = "192.0.2.5"
    if variant == "role":
        operator["role"] = "read-only"
    if variant == "no_pass":
        data["password"] = ""
    if variant == "stale":
        leaf.sample["state"] = "stale"
    with pytest.raises(PolicyError):
        changes.handle("apply", operator, data)
    assert not leaf.calls
    if variant == "expired":
        assert changes.view(operator)["items"][0]["state"] == "expired"
    if variant == "role":
        assert not changes.view(operator)["items"]


@pytest.mark.parametrize(
    "fault,outcome",
    [("drop", "unknown"), ("bad-ack", "unknown"), ("no-op", "unchanged"), ("regression", "rolled_back")],
)
def test_reconciliation_and_guarded_rollback(changes, operator, leaf, fault, outcome):
    row = ready(changes, operator)
    leaf.fault = fault
    assert changes.handle("apply", operator, signed(row))["state"] == outcome
    if outcome == "unknown":
        for action in ("propose", "apply", "approve"):
            with pytest.raises(PolicyError, match="uncertain"):
                changes.handle(action, operator, signed(row))
        assert changes.view(operator)["uncertain"]
        leaf.up = False
        with pytest.raises(PolicyError):
            changes.handle("reconcile", operator, signed(row))
        leaf.up = True
        result = changes.handle("reconcile", operator, signed(row))
        assert result["state"] == "observed_requested" and "unknown" in result["reason"]
        with pytest.raises(PolicyError):
            changes.handle("apply", operator, signed(row))
        assert len(leaf.calls) == 1
    elif outcome == "rolled_back":
        assert leaf.calls[-1] == row["rollback"] and leaf.current is None


def test_withdrawal_unknown_on_restart_and_scope_change(changes, operator, leaf):
    row = propose(changes, operator)
    assert changes.handle("cancel", operator, ref(row))["state"] == "cancelled"
    with pytest.raises(PolicyError):
        changes.handle("approve", operator, confirm(row))
    row = ready(changes, operator)
    with closing(sqlite3.connect(changes.path)) as db:
        previous = next(x for x in changes._all(db) if x["id"] == row["id"])
        previous["state"] = "applying"
        changes._save(db, previous)
    restarted = Changes(changes.rt, leaf.factory)
    assert restarted.view(operator)["uncertain"]
    assert restarted.handle("reconcile", operator, signed(row))["state"] == "observed_original"
    assert not leaf.calls


def test_production_independent_reviewer_and_signed_hook(runtime, leaf, operator):
    runtime.env["NETCLAW_EDGE_MODE"] = "production"
    controls = Changes(runtime, leaf.factory)
    with pytest.raises(PolicyError):
        propose(controls, operator)

    class Hook:
        configured = True
        allow = False

        def __call__(self):
            return self.configured

        def check(self, row, user, h):
            assert h == row["change_hash"] and row["approver"] == user["user"] == "reviewer"
            if not self.allow:
                raise PolicyError("denied", "CR not approved")
            return {"cr_id": "test-change"}

    runtime.cr_hook = Hook()
    row = propose(controls, operator)
    with pytest.raises(PolicyError, match="different"):
        controls.handle("approve", operator, confirm(row))
    other = dict(operator, user="reviewer")
    controls.handle("approve", other, confirm(row))
    with pytest.raises(PolicyError, match="CR not approved"):
        controls.handle("apply", other, signed(row))
    assert not leaf.calls
    runtime.cr_hook.allow = True
    assert controls.handle("apply", other, signed(row))["cr_id"] == "test-change"


@pytest.mark.parametrize("key", ["NETCLAW_EDGE_MODE", "NETCLAW_NXOS_CHANGE_DEVICE", "NXOS_HOST"])
def test_no_implicit_enrollment(runtime, leaf, operator, key):
    runtime.env.pop(key)
    gate = Changes(runtime, leaf.factory)
    assert not gate.view(operator)["enabled"]
    with pytest.raises(PolicyError):
        propose(gate, operator)
    assert not leaf.calls and not leaf.candidates


def test_in_use_and_dependent_interfaces(changes, operator, leaf):
    leaf.current = "Busy"
    leaf.extra = "  ip address 192.0.2.2/32\n"
    with pytest.raises(PolicyError, match="addressing"):
        propose(changes, operator, "delete", None)
    assert not leaf.calls


@pytest.mark.parametrize(
    "kind,k,v",
    [
        ("loopback", "0", "ok"),
        ("loopback", "-1", "ok"),
        ("loopback", "001", "ok"),
        ("loopback", "34", "bad\ncommand"),
        ("loopback", "12", "bad ; other"),
        ("vlan", "1", "OK"),
        ("vlan", "10", "bad name"),
        ("vlan", "10", "a|b"),
        ("description", "mgmt0", "ok"),
        ("description", "Ethernet1/1\n", "ok"),
        ("description", "lo0", "ok"),
        ("vrf", "MANAGEMENT", "abc"),
        ("vrf", "default", "a"),
        ("vrf", "blue", "a?"),
        ("vni", "12", "16777216"),
        ("ospf-cost", "Eth1/1", "65536"),
        ("isis-metric", "Ethernet1/1", "0"),
        ("cli", "run", "arbitrary"),
    ],
)
def test_validation(kind, k, v):
    with pytest.raises(PolicyError):
        lines(kind, target(kind, k), v)


INTERFACES = """interface mgmt0
  vrf member management
interface Ethernet1/1
  description server
  ip router ospf A area 0.0.0.0
  ip ospf cost 10
interface Ethernet1/2
  ip router isis CORE
  isis metric 50
interface Ethernet1/10
  description ignore
"""
VLAN = "VLAN Name Status Ports\n1 default active Eth1/1\n21 One active\n22 Two active Eth1/2\n"
BASE = {
    "show running-config interface": INTERFACES,
    "show vlan brief": VLAN,
    "show running-config vlan": "vlan 1,21,22\nvlan 21\n  name One\n  vn-segment 10021\nvlan 22\n  name Two\n",
    "show running-config interface nve1": "interface nve1\n  member vni 10022\n",
    "show vrf": "VRF-Name VRF-ID State Reason\ndefault 1 Up --\nTENANT 4 Up --\n",
    "show running-config vrf TENANT": "vrf context TENANT\n  description Orange\n",
}


@pytest.mark.parametrize(
    "kind,key,before,after,cmd,undo",
    [
        ("description", "Eth1/1", "server", "storage", "description storage", "description server"),
        ("ospf-cost", "Ethernet1/1", "10", "40", "ip ospf cost 40", "ip ospf cost 10"),
        ("isis-metric", "Eth1/2", "50", "88", "isis metric 88", "isis metric 50"),
        ("vlan", "21", "One", "Blue", "name Blue", "name One"),
        ("vni", "21", "10021", "10023", "vn-segment 10023", "vn-segment 10021"),
        ("vrf", "TENANT", "Orange", "Research", "description Research", "description Orange"),
    ],
)
def test_typed_previews(kind, key, before, after, cmd, undo):
    row = plan(BASE.__getitem__, dict(kind=kind, key=key, operation="update", value=after))
    assert row["before"] == before and row["after"] == after
    assert row["cli"][-1] == cmd and row["rollback"][-1] == undo


def test_reject_missing_incomplete_or_in_use():
    for text in ("", "Permission denied\ninterface mgmt0", "interface Ethernet1/1"):
        with pytest.raises(PolicyError):
            observe(lambda _: text, "loopback", "1")
    for kind, key in [("vlan", "21"), ("vlan", "22"), ("vni", "21"), ("vrf", "TENANT")]:
        base = dict(BASE)
        base["show running-config vrf TENANT"] += "  vni 60000\n"
        base["show running-config interface nve1"] = "interface nve1\n  member vni 10021\n"
        with pytest.raises(PolicyError, match="dependent|dependencies"):
            plan(base.__getitem__, dict(kind=kind, key=key, operation="delete", value=None))


def test_fixed_operator_api(monkeypatch, env):
    seen = []

    def probe(cfg):
        seen.append(cfg["username"])

    def read(cfg, cmd):
        assert cmd == "show user-account operator"
        return "user: operator\n roles: network-admin\n"

    def write(cfg, svc, path, body, headers):
        assert cfg["username"] == "operator" and path == "/ins" and svc == "nxapi"
        assert body["ins_api"]["input"] == "interface loopback88 ; description Trial"
        return {"ins_api": {"outputs": {"output": [{"code": "200"}, {"code": "200"}]}}}

    monkeypatch.setattr(management, "nxapi", probe)
    monkeypatch.setattr(management, "show", read)
    monkeypatch.setattr(management, "https", write)
    switch = Switch(env, "operator", "pass")
    assert switch.configure(["interface loopback88", "description Trial"]) and seen == ["operator"]
    monkeypatch.setattr(management, "show", lambda *_: "user: operator\n roles: network-operator\n")
    with pytest.raises(PolicyError):
        Switch(env, "operator", "pass")
