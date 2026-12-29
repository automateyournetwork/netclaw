"""Routing-lab applier: stage order, gating (a failed check never saves), rejected config stops, no forbidden commands. Fake CLI, no switch."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "catalyst-edge"))
import catalyst_edge_routing_lab as lab


class FakeCli:
    def __init__(self, shows=None, reject=False):
        self.shows, self.ran, self.cfg, self.reject = shows or {}, [], [], reject

    def config(self, lines, wait=1.5):
        self.cfg.append(list(lines))
        return "% Invalid input detected" if self.reject else "ok"

    def run(self, cmd, wait=3):
        self.ran.append(cmd)
        return self.shows.get(cmd, "")


def test_order_and_no_forbidden_commands():
    assert lab.ORDER == ["lldp", "bgp", "ospf", "isis"]
    for lines, _, _ in lab.STAGES.values():
        assert not any(l.split()[0] in ("reload", "erase", "format") or "delete /force" in l or l.startswith("write erase") for l in lines)


def test_trunk_only_adds():
    lines = lab.STAGES["trunk"][0]
    assert "switchport trunk allowed vlan add 3901-3903" in lines and not any("allowed vlan 3" in l and " add " not in l for l in lines)


def test_passing_stage_saves():
    c = FakeCli({"show ip ospf neighbor": "10.255.100.1 1 FULL/BDR 00:00:39 172.31.254.3 Vlan3999"})
    assert lab.run_stage(c, "ospf", sleep=lambda s: None, say=lambda m: None) is True and "write memory" in c.ran


def test_failing_check_never_saves():
    c = FakeCli({"show ip ospf neighbor": "no neighbours"})
    assert lab.run_stage(c, "ospf", sleep=lambda s: None, say=lambda m: None) is False and "write memory" not in c.ran


def test_rejected_config_stops_before_checks():
    c = FakeCli(reject=True)
    assert lab.run_stage(c, "bgp", sleep=lambda s: None, say=lambda m: None) is False and c.ran == []


def test_bgp_check_needs_established_with_frr():
    row = "172.31.254.3    4        65100      15      16        7    0    0 00:10:22        1"
    assert lab.check(FakeCli({"show ip bgp summary": row}), lab.STAGES["bgp"][1])[0][1] is True
    idle = "172.31.254.3    4        65100       0       0        1    0    0 never    Active"
    assert lab.check(FakeCli({"show ip bgp summary": idle}), lab.STAGES["bgp"][1])[0][1] is False


def test_dry_run_prints_everything(capsys):
    assert lab.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert all(f"== {n}" in out for n in lab.ORDER)


def test_lldp_check_rejects_not_enabled():
    chk = lab.STAGES["lldp"][1]
    assert lab.check(FakeCli({"show lldp": "% LLDP is not enabled"}), chk)[0][1] is False
    assert lab.check(FakeCli({"show lldp": "Ap1/0/1:\n    Tx state: IDLE"}), chk)[0][1] is True


def test_config_only_applies_and_saves_without_running_checks_and_stops_on_rejection():
    cli = FakeCli()
    assert lab.run_stage_config_only(cli, "bgp", say=lambda *_: None) is True
    assert cli.cfg and "write memory" in cli.ran and not any(c.startswith("show ") for c in cli.ran)      # no checks, saved
    bad = FakeCli(reject=True)
    assert lab.run_stage_config_only(bad, "ospf", say=lambda *_: None) is False
    assert "write memory" not in bad.ran                                                                      # a rejection never saves
