import pytest
from eos.device import Switch
from eos.resources import lines, plan, target


def ask(switch, kind, key, operation="create", value="text"):
    return plan(switch.show, dict(kind=kind, key=key, operation=operation, value=value))


@pytest.mark.parametrize(
    "kind,key,operation,value,cli,rollback",
    [
        ("loopback", "88", "create", "Review", ["interface Loopback88", "description Review"], ["no interface Loopback88"]),
        ("vlan", "227", "create", "APPS", ["vlan 227", "name APPS"], ["no vlan 227"]),
        ("vlan", "30", "delete", None, ["no vlan 30"], ["vlan 30", "name spare"]),
        ("vni", "30", "create", "10030", ["interface Vxlan1", "vxlan vlan 30 vni 10030"], ["interface Vxlan1", "no vxlan vlan 30 vni"]),
        ("ospf-cost", "Ethernet1", "create", "40", ["interface Ethernet1", "ip ospf cost 40"], ["interface Ethernet1", "no ip ospf cost"]),
    ],
)
def test_plan_and_its_undo(switch, kind, key, operation, value, cli, rollback):
    made = ask(switch, kind, key, operation, value)
    assert made["cli"] == cli and made["rollback"] == rollback


def test_unused_vrf_can_be_deleted(switch):
    switch.vrfs.append("LAB")  # EOS also prints `no ip routing vrf LAB`
    assert ask(switch, "vrf", "LAB", "delete", None)["cli"] == ["no vrf instance LAB"]


@pytest.mark.parametrize(
    "code,kind,key,operation,value",
    [
        ("dependency", "vlan", "10", "delete", None),
        ("dependency", "vrf", "TENANT", "delete", None),
        ("dependency", "vni", "10", "delete", None),
        ("conflict", "vni", "30", "create", "10010"),
        ("conflict", "vni", "30", "create", "50010"),
        ("conflict", "vlan", "10", "create", "again"),
        ("missing", "vni", "99", "create", "10099"),
        ("missing", "ospf-cost", "Ethernet2", "create", "40"),
        ("target", "vrf", "MGMT", "delete", None),
        ("target", "description", "Management1", "create", "x"),
    ],
)
def test_refusals(switch, rejects, code, kind, key, operation, value):
    rejects(code, ask, switch, kind, key, operation, value)


@pytest.mark.parametrize("value", ["x\nreload", "x\rwrite erase", "x ; bash", "\x1b[2J"])
def test_text_cannot_carry_another_command(switch, value):
    with pytest.raises(Exception) as caught:
        ask(switch, "loopback", "88", "create", value)
    assert getattr(caught.value, "code", None)


@pytest.mark.parametrize("key", ["Ethernet1\nshutdown", "Vxlan1", "Ethernet1/2/3/4", "Loopback1/1", "１"])
def test_interface_names(rejects, key):
    rejects("target", target, "description", key)


def test_non_canonical_key_is_refused(rejects):
    rejects("target", lines, "description", "eth1", "x")


class Session(Switch):
    def __init__(self, fail=False):
        self.cfg, self.sent, self.fail = {}, [], fail


def test_change_is_one_session_and_aborts_on_failure(monkeypatch):
    from nxos.management import NoData

    def run(cfg, commands, text=False):
        box.sent.append(commands)
        if box.fail and commands[-1] == "commit":
            raise NoData
        return [{}] * len(commands)

    monkeypatch.setattr("eos.device.run", run)
    box = Session()
    assert box.configure(["vlan 227", "name APPS"]) is True
    assert box.sent[0][0].startswith("configure session edge-") and box.sent[0][-1] == "commit"
    box = Session(fail=True)
    assert box.configure(["vlan 227"]) is False
    assert box.sent[-1] == [box.sent[0][0] + " abort"]


def test_guards_leave_the_vni_list_out(monkeypatch, bundle):
    import json

    from eos.collector import COMMANDS

    keys = {v: k for k, v in COMMANDS.items()}
    monkeypatch.setattr("eos.device.run", lambda cfg, c, text=False: [json.loads(bundle["reads"][keys[c[0]]])])
    held = Session().guards(["ospf", "evpn", "vni"])
    assert set(held) == {"ospf", "evpn"} and all(held.values())
