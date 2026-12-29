"""FRR installer: four vnics before install, no forbidden commands, refuses to run over an existing app or a dead IOx. No switch."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts" / "catalyst-edge"))
import catalyst_edge_frr as frr


def test_config_has_all_four_vnics_and_profile():
    t = "\n".join(frr.config_lines())
    for v, i in ((3999, 0), (3901, 1), (3902, 2), (3903, 3)):
        assert f"vlan {v} guest-interface {i}" in t
    assert "172.31.254.3" in t and "172.31.1.3" in t and "172.31.3.3" in t and "no " not in t.replace("no shutdown", "")


def test_no_forbidden_commands_and_never_touches_the_border():
    import re
    t = "\n".join(frr.config_lines())
    assert not re.search(r"reload|write erase|format|delete /force|netclaw_edge", t)


class C:
    def __init__(s, out): s.out = out
    def run(s, cmd, wait=3): return s.out


def test_state_and_iox_ok_helpers():
    assert frr.state(C("frr_lab                                  RUNNING\n")) == "RUNNING"
    assert frr.state(C("netclaw_edge  RUNNING\n")) is None
    assert frr.iox_ok(C("The process for the command is not responding or is otherwise unavailable")) is False
    assert frr.iox_ok(C("App id  State\n")) is True
