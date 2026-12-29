"""FRR role apps: each role runs ONLY its protocol + BGP, no VRFs, own prefixes, distinct ASNs/addresses. No device."""
import sys, pathlib, importlib.util
ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "catalyst-edge"))
spec = importlib.util.spec_from_file_location("gen_config", ROOT / "deploy/frr-lab/gen_config.py")
gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
import catalyst_edge_frr as frr


def test_each_role_enables_only_its_protocol_plus_bgp():
    for role, d in (("ospf", "ospfd"), ("isis", "isisd")):
        on = {l.split("=")[0] for l in gen.daemons(role).splitlines() if l.endswith("=yes")}
        assert {"bgpd", d} <= on
        assert not ({"ospfd", "isisd"} - {d}) & on          # none of the other two protocols


def test_configs_have_no_vrf_distinct_asn_and_own_prefix():
    asns, nets = set(), set()
    for role in gen.ROLES:
        c = gen.frr_conf(role, "172.31.254.3")
        assert "vrf" not in c.lower() and "redistribute" not in c
        assert "neighbor 172.31.254.1 remote-as 65020" in c and "neighbor 172.31.254.2 remote-as 65010" in c
        asns.add(gen.ROLES[role]["asn"]); nets.add(gen.ROLES[role]["bgp_net"])
    assert len(asns) == 2 and len(nets) == 2
    assert "router ospf" in gen.frr_conf("ospf", "x") and "router eigrp" not in gen.frr_conf("ospf", "x")
    assert "eigrp" not in "".join(gen.ROLES) and "eigrp" not in gen.frr_conf("ospf", "x").lower() and "router isis LAB" in gen.frr_conf("isis", "x")
    assert "router isis LAB" in gen.frr_conf("isis", "x") and "router ospf" not in gen.frr_conf("isis", "x")


def test_role_install_lines_are_vlan_3999_only_with_env_and_unique_addresses():
    assert len(set(frr.ROLE_IPS.values())) == 2
    for role, ip in frr.ROLE_IPS.items():
        frr.APPID = f"frr_{role}"
        t = "\n".join(frr.config_lines([(0, 3999, ip)], role))
        assert t.count("guest-interface") == 1 and "vlan 3999 guest-interface 0" in t and "3901" not in t
        assert f'FRR_ROLE={role}' in t and f"FRR_IP={ip}" in t and "frr_lab" not in t
    frr.APPID = "frr_lab"


def test_entry_script_has_no_vrf_and_installs_generator():
    e = (ROOT / "deploy/frr-lab/entry.sh").read_text()
    assert "type vrf" not in e and "gen_config.py" in e and "vlan id" not in e
    assert "gen_config.py" in (ROOT / "deploy/frr-lab/Dockerfile").read_text()


def test_vrrp_is_optional_and_enables_vrrpd_with_a_v3_group():
    assert "vrrpd=no" in gen.daemons("ospf") and "vrrp" not in gen.frr_conf("ospf", "x")
    v = gen.parse_vrrp("2:172.31.254.4:90:preempt")
    assert v == {"vrid": 2, "vip": "172.31.254.4", "priority": 90, "preempt": True, "legacy": False}
    assert "vrrpd=yes" in gen.daemons("ospf", v) and 'vrrpd_options="' in gen.daemons("ospf", v)
    c = gen.frr_conf("ospf", "172.31.254.3", v)
    for line in (" vrrp 2 version 3", " vrrp 2 priority 90", " vrrp 2 ip 172.31.254.4", " vrrp 2 preempt"):
        assert line in c
    assert " no vrrp 2 preempt" in gen.frr_conf("ospf", "x", gen.parse_vrrp("2:172.31.254.4"))


def test_vrrp_bad_values_are_refused_and_install_line_carries_it():
    import pytest
    for bad in ("0:1.2.3.4", "2:1.2.3.4:255", "2:nope", "x:1.2.3.4"):
        with pytest.raises(ValueError):
            gen.parse_vrrp(bad)
    frr.APPID = "frr_ospf"
    assert "-e FRR_VRRP=2:172.31.254.4:90" in "\n".join(frr.config_lines([(0, 3999, "172.31.254.3")], "ospf", "2:172.31.254.4:90"))
    assert "FRR_VRRP" not in "\n".join(frr.config_lines([(0, 3999, "172.31.254.3")], "ospf"))
    frr.APPID = "frr_lab"


def test_vrrp_legacy_token_turns_off_the_pseudo_header_checksum():
    assert "checksum-with-ipv4-pseudoheader" not in gen.frr_conf("ospf", "x", gen.parse_vrrp("2:172.31.254.4:90"))
    c = gen.frr_conf("ospf", "x", gen.parse_vrrp("2:172.31.254.4:90:legacy"))
    assert " no vrrp 2 checksum-with-ipv4-pseudoheader" in c


def test_rejects_malformed_vrrp_before_ios_render():
    import pytest
    for bad in ("1", "1:999.0.0.1", "1:10.0.0.1:50:unknown", "1:10.0.0.1:50\n", "1:10.0.0.1:50:preempt:preempt"):
        with pytest.raises(ValueError):
            frr.config_lines(role="ospf", vrrp=bad)
