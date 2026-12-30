"""Synthetic observations only. Device captures never belong in this tree."""

import pytest
from nxos.peer import observation
from nxos.parse import group
from nxos.insights import compare, MAX_AGE, MAX_SKEW
from nxos.answer import local_turn
from .evidence import ping


def sample(name, **tables):
    return observation(dict(state="current", finished=500, tables=dict(host=name, **tables)))


def verdict(left, right, code):
    results = compare(left, right, ["West", "East"], now=500)
    return next(x for x in results["checks"] if x["id"] == code)


@pytest.mark.parametrize("delta", [-MAX_AGE - 1, 6, -MAX_SKEW - 1, float("nan"), float("inf")])
def test_peer_sample_age_and_skew(delta):
    with pytest.raises(ValueError):
        compare(sample("West"), dict(sample("East"), at=500 + delta), ["West", "East"], now=500)


def test_device_binding_mgmt_exclusion_and_peer_shape():
    with pytest.raises(ValueError):
        compare(sample("West"), sample("West"), ["West", "East"], now=500)
    t = sample(
        "West",
        links=[dict(interface="mgmt0", state="connected")],
        vpc=dict(
            domain="4",
            peer="peer adjacency formed ok",
            role="primary",
            keepalive="alive",
            consistency="success",
            private="redact",
        ),
        secrets={"key": "redact"},
    )["tables"]
    assert "redact" not in repr(t) and not t["links"]
    assert t["vpc"]["peer"] == "peer adjacency formed ok"


@pytest.mark.parametrize("proto,one,two", [("hsrp", "Active", "Standby"), ("vrrp", "Master", "Backup")])
def test_election_matches_vip_vlan_vrf_protocol_and_role(proto, one, two):
    def build(side, state, **change):
        row = dict(
            interface="Vlan400",
            group=8,
            priority=110,
            state=state,
            vrf="orange",
            addresses=["local", "unknown", "192.0.2.1"],
            vip="192.0.2.1",
        )
        row.update(change)
        return sample(side, **{proto: [row]})

    a = build("West", one)
    b = build("East", two)
    assert verdict(a, b, proto)["state"] == "aligned"
    assert verdict(a, build("East", one), proto)["state"] == "fault"
    for change in (dict(vip="192.0.2.4"), dict(interface="Vlan401"), dict(vrf="purple")):
        assert verdict(a, build("East", two, **change), proto)["state"] != "aligned"
    for v in (None, "unknown", "invalid", "0.0.0.0"):
        assert verdict(a, build("East", two, vip=v), proto)["state"] == "unknown"
    b["tables"][proto] *= 2
    assert verdict(a, b, proto)["state"] == "unknown"


def test_group_parser_is_protocol_specific():
    a = group("Vlan400 8 110 P Active local 192.0.2.3 192.0.2.1", "hsrp")[0]
    b = group("Vlan400 8 IPv4 90 1 Y Backup 192.0.2.1", "vrrp")[0]
    assert a["vip"] == b["vip"] == "192.0.2.1"
    assert a["priority"] == 110 and b["priority"] == 90 and a["group"] == b["group"] == 8
    with pytest.raises(ValueError):
        group("Vlan400 unrecognized output", "hsrp")


def test_lookup_does_not_cross_tenants_or_infer_delivery():
    rows = [
        dict(
            vrf=vrf,
            ip="192.0.2.1",
            port="Eth1/" + str(i),
            mac=f"0000.0000.000{i}",
            location="local",
            vlan=str(i),
            vni=str(200 + i),
            l3vni="9000",
            hop="Local",
        )
        for i, vrf in enumerate(["blue", "green"], 1)
    ]
    data = dict(state="current", age=11, errors={}, findings=[], tables=dict(host="West", l2=rows))

    def ask(q):
        return local_turn(data, q, [])

    first = ask("Where is 192.0.2.1?")
    assert "VRF" in first and "Eth1" not in first and "blue" in first and "green" in first
    answer = ask("Did HTTP from 192.0.2.1 reach 192.0.2.42 in VRF blue?")
    assert "Eth1/1" in answer and "Eth1/2" not in answer
    assert "192.0.2.42" in answer and "HTTP" in answer and "unverified" in answer.lower()


def test_builder_rejects_success_from_another_address():
    text = "64 bytes from 192.0.2.6: seq=1 ttl=64\n1 packets transmitted, 1 packets received,"
    assert ping(text, "192.0.2.5", 1)[0] is None
    assert ping(text, "192.0.2.6", 1)[0] is True
    assert ping("Success rate is 100 percent (2/2)", "192.0.2.6", 2)[0] is None


def test_ranked_fabric_questions_are_grounded_in_current_evidence():
    from nxos.insights import RULES
    from nxos.guidance import GUIDE
    from .questions import FABRIC_QUESTIONS

    rules = [rule for rule in RULES if not rule.optional]
    assert set(FABRIC_QUESTIONS) == {r.code for r in rules}
    checks = [
        dict(
            id=r.code,
            title=r.name,
            state="aligned",
            left="west-evidence-" + r.code,
            right="east-evidence-" + r.code,
            next=r.next_step,
        )
        for r in rules
    ]
    cmp = dict(
        checks=checks, counts={"aligned": len(checks)}, skew_s=9, devices=["West", "East"], next="Next"
    )
    s = dict(state="current", age=23, tables={"host": "West"}, findings=[], federation=dict(comparison=cmp))
    for rule in rules:
        q = FABRIC_QUESTIONS[rule.code]
        result = local_turn(s, q, [])
        assert all(
            x in result
            for x in [
                rule.name,
                rule.next_step,
                "west-evidence-" + rule.code,
                "east-evidence-" + rule.code,
                GUIDE[rule.code][1],
            ]
        ), rule.code
    cmp.update(stale=True)
    assert "west-evidence" not in local_turn(s, "Compare both switches for BGP", [])


def test_grading_requires_the_correct_installation_and_explicit_limits():
    from .questions import grade_reply, UNVERIFIED
    from nxos.paths import limits

    msg = limits("Can my client reach an HTTP service?")
    assert "ICMP" not in msg and "listener" in msg
    reply = dict(installationId="a", source="nxos", fromGateway=False, confirmed=True, response=msg)
    assert not grade_reply(reply, "a", ["listener"], UNVERIFIED["http"])
    assert grade_reply(reply, "a", ["nonexistent"])
    assert grade_reply(reply, "a", ["listener"], UNVERIFIED["df"])
    with pytest.raises(ValueError):
        grade_reply(reply, "b", ["listener"])
    with pytest.raises(ValueError):
        grade_reply(dict(reply, fromGateway=True), "a", ["listener"])
    with pytest.raises(ValueError):
        grade_reply(reply, "a", [])
