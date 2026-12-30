import json

import pytest
from eos import environment, localize
from eos.parse import parse
from runtime import Runtime


def view(env, bundle, tmp_path):
    (tmp_path / "samples").mkdir(exist_ok=True, mode=0o755)
    (tmp_path / "samples" / "snapshot.json").write_text(json.dumps(bundle))
    return Runtime(env).nexus.view()


def edit(bundle, key, change):
    body = json.loads(bundle["reads"][key])
    change(body)
    return {**bundle, "reads": {**bundle["reads"], key: json.dumps(body)}}


def test_captured_switch_parses_completely(bundle):
    tables, errors, disabled = parse(bundle)
    assert errors == {} and set(disabled) == {"vpc", "pim"}
    assert [r["state"] for r in tables["ospf"]] == ["FULL"]
    assert [r["state"] for r in tables["evpn"]] == ["Established"]
    assert {r["vni"] for r in tables["vni"]} == {"10010", "10020", "50010"}
    assert {r["type"]: r["count"] for r in tables["received"]} == {"2": 1, "3": 2, "5": 2}


def test_healthy_fabric_has_no_findings(env, bundle, tmp_path):
    shown = view(env, bundle, tmp_path)
    assert shown["state"] == "current" and shown["findings"] == []


@pytest.mark.parametrize("bad", ["not json", "[]", '{"vrfs": null}'])
def test_unreadable_protocol_is_an_error_not_an_empty_table(bundle, bad):
    tables, errors, _ = parse({**bundle, "reads": {**bundle["reads"], "ospf": bad}})
    assert errors["ospf"] == "unrecognized" and "ospf" not in tables


def test_lost_ospf_neighbor_is_a_finding(env, bundle, tmp_path):
    def lose(body):
        for vrf in body["vrfs"].values():
            for instance in vrf["instList"].values():
                instance["interfaces"]["Ethernet1"]["neighborCount"] = 0

    shown = view(env, edit(bundle, "spines", lose), tmp_path)
    assert any(f["title"].startswith("No OSPF neighbor on Eth") for f in shown["findings"])


def test_old_sample_is_not_current(env, bundle, tmp_path):
    old = {**bundle, "started": bundle["started"] - 3600, "finished": bundle["finished"] - 3600}
    assert view(env, old, tmp_path)["state"] != "current"


def test_settings_are_namespaced(env):
    shared = environment(env)
    assert shared["NXOS_HOST"] == "192.0.2.1" and shared["NETCLAW_NXOS_DEVICE"] == "leaf-a"
    assert "NXOS_HOST" not in env
    for wrong in ({"NETCLAW_NXOS_DEVICE": "x"}, {"NXOS_HOST": "192.0.2.2"}, {"NETCLAW_EOS_TYPO": "1"}):
        with pytest.raises(ValueError):
            environment({**env, **wrong})


def test_wording():
    assert localize("NexusClaw reads NX-OS over NX-API; vPC") == "AristaClaw reads EOS over eAPI; MLAG"
