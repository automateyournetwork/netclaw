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
