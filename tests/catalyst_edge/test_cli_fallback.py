"""A switch with no NETCONF candidate datastore: a Loopback change falls back to the server-built CLI alternative (spec 9000)."""
import pytest
from change_engine import ChangeEngine
from device import DeviceError
from policy import PolicyError
import cli_change
from conftest import FakeSwitch, session


def nc(t, n, d=None, delete=False):
    return ('<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native"><interface><' + t
            + (' xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0" nc:operation="delete"' if delete else '') + '><name>' + n + '</name>'
            + (f'<description>{d}</description>' if d is not None else '') + '</' + t + '></interface></native></config>')


class NoCandidate(FakeSwitch):
    refuse_lines = False

    def lock(self):
        raise DeviceError("candidate_unavailable", "no candidate", False)

    def apply_cli(self, lines):
        if self.refuse_lines:
            return "% Invalid input detected at '^' marker."
        for l in lines:
            if l.startswith("no interface "):
                n = l[len("no "):]
                if n in self.cfg:
                    i = self.cfg.index(n)
                    j = i + 1
                    while j < len(self.cfg) and self.cfg[j].startswith(" "):
                        j += 1
                    del self.cfg[i:j]
            elif l.startswith("interface "):
                self.cfg.append(l)
            elif l.startswith("description "):
                self.cfg.append(" " + l)
        return ""


def engine(sw, audit, tmp_path):
    return ChangeEngine(lambda: sw, audit, tmp_path / "chg")


def propose(e, s, op, name, desc=None, delete=False):
    d = e.propose(s, op, f"interface Loopback{name}", f"{op} interface Loopback{name}", netconf=nc("Loopback", name, desc, delete),
                  expect_present=[] if delete else [f"interface Loopback{name}"], expect_absent=[f"interface Loopback{name}"] if delete else [])
    e.approve(d["id"], s)
    return d["id"]


def test_create_falls_back_to_cli_and_says_so(audit, tmp_path):
    sw, s = NoCandidate(), session()
    e = engine(sw, audit, tmp_path)
    out = e.apply(propose(e, s, "create", "250", "Added on the switch"), s)
    assert out["state"] == "verified" and "interface Loopback250" in sw.cfg and " description Added on the switch" in sw.cfg
    assert "no confirmed-commit timer" in out["method"]


def test_create_refused_when_interface_exists(audit, tmp_path):
    sw, s = NoCandidate(), session()
    sw.cfg.append("interface Loopback250")
    e = engine(sw, audit, tmp_path)
    out = e.apply(propose(e, s, "create", "250", "x"), s)
    assert out["state"] == "failed" and out["switch_changed"] is False and "already exists" in out["reason"]
    assert sw.cfg.count("interface Loopback250") == 1


def test_switch_refusing_a_line_is_a_failure_and_undone(audit, tmp_path):
    sw, s = NoCandidate(), session()
    sw.refuse_lines = True
    e = engine(sw, audit, tmp_path)
    out = e.apply(propose(e, s, "create", "251", "ok"), s)
    assert out["state"] == "rolled_back" and "refused" in out["reason"] and out["switch_changed"] is False


def test_failed_check_undoes_only_this_interface(audit, tmp_path):
    sw, s = NoCandidate(), session()
    sw.cfg += ["interface Loopback100", " description keep me"]
    e = engine(sw, audit, tmp_path)
    d = e.propose(s, "create", "interface Loopback252", "x", netconf=nc("Loopback", "252", "t"), expect_present=["never there"])
    e.approve(d["id"], s)
    out = e.apply(d["id"], s)
    assert out["state"] == "rolled_back"
    assert "interface Loopback252" not in sw.cfg and "interface Loopback100" in sw.cfg and " description keep me" in sw.cfg
    assert "restore" not in sw.calls          # the targeted undo was enough; the whole-config replace was not used


def test_cli_text_is_derived_and_covered_by_the_approval_hash(audit, tmp_path):
    sw, s = NoCandidate(), session()
    e = engine(sw, audit, tmp_path)
    a = e.propose(s, "create", "interface Loopback260", "x", netconf=nc("Loopback", "260", "one"))
    b = e.propose(s, "create", "interface Loopback260", "x", netconf=nc("Loopback", "260", "two"))
    assert a["change_hash"] != b["change_hash"]
    assert e._p[a["id"]]["cli_alt"] == ["interface Loopback260", "description one"]


@pytest.mark.parametrize("desc", ["a\nno interface Loopback100", "a\rb", "a?b", 'a"b', "a!b", "x" * 201, "a\x1bb", "a\\b"])
def test_injection_attempts_get_no_cli(desc):
    assert cli_change.derive("create", "interface Loopback200", nc("Loopback", "200", desc.replace("&", "&amp;"))) is None


def test_other_types_and_odd_numbers_get_no_cli():
    assert cli_change.derive("create", "interface GigabitEthernet1/0/1", nc("GigabitEthernet", "1/0/1", "x")) is None
    assert cli_change.derive("create", "interface Loopback9999999999999", nc("Loopback", "9999999999999", "x")) is None
    assert cli_change.derive("create", "interface Loopback200", nc("Loopback", "200", "x") + "<!DOCTYPE x>") is None


def test_lock_error_names_the_real_cause():
    from device import SshNetconfTransport

    class M:
        def lock(self, ds):
            raise RuntimeError("operation-not-supported: candidate")

    t = SshNetconfTransport("h", "u", "p")
    t._nc = M()
    with pytest.raises(DeviceError) as ei:
        t.lock()
    assert ei.value.code == "candidate_unavailable"

    class N:
        def lock(self, ds):
            raise RuntimeError("lock-denied: held by session 7")
    t._nc = N()
    with pytest.raises(DeviceError) as ei:
        t.lock()
    assert ei.value.code == "locked"


def test_enabling_the_candidate_datastore_is_an_ordinary_proposal(audit, tmp_path):
    sw, s = FakeSwitch(), session()
    e = engine(sw, audit, tmp_path)
    p = e.propose(s, "update", "netconf-yang feature candidate-datastore", "enable it",
                  cli=["netconf-yang feature candidate-datastore"], expect_present=["netconf-yang feature candidate-datastore"])
    assert p["state"] == "proposed"                      # nothing runs until a privilege-15 user approves AND applies
    assert not any("candidate" in c for c in sw.calls)
    assert p["protected"] is True                         # NETCONF settings are protected: ordinary approval is refused
    with pytest.raises(PolicyError):
        e.approve(p["id"], s)
    e.approve(p["id"], s, elevated=True)
    assert e.apply(p["id"], s)["state"] == "verified" and "netconf-yang feature candidate-datastore" in sw.cfg


def test_page_and_api_offer_the_datastore_indicator():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"
    page, app = (root / "hud_page.py").read_text(), (root / "edge_app_main.py").read_text()
    assert "candidate datastore: not enabled" in page and "dsprop" in page
    assert 'action == "datastore"' in app and 'action == "datastore_propose"' in app


def test_changes_survive_a_restart_and_a_half_applied_one_is_not_called_successful(audit, tmp_path):
    sw, s = FakeSwitch(), session()
    e = engine(sw, audit, tmp_path)
    d = e.propose(s, "create", "vlan 777", "+ vlan 777", cli=["vlan 777"], expect_present=["vlan 777"])
    e.approve(d["id"], s)
    assert e.apply(d["id"], s)["state"] == "verified"
    e2 = engine(sw, audit, tmp_path)                       # a new process over the same store
    v = e2._view(e2._get(d["id"]))
    assert v["state"] == "verified" and v["approver"] == "developer" and v["snapshot"]
    e2.rollback(d["id"], s)                                # still rollback-able: the snapshot name was kept
    assert e2._get(d["id"])["state"] == "rolled_back"
    # a change that was mid-apply when the app died
    e2._p[d["id"]]["state"] = "applied"
    e2._save()
    e3 = engine(sw, audit, tmp_path)
    again = e3._view(e3._get(d["id"]))
    assert again["state"] == "failed" and again["switch_changed"] is None and "restarted" in again["reason"]


def test_changes_from_before_persistence_come_back_from_the_audit_log_read_only(audit, tmp_path):
    s = session()
    audit.record("propose", "ok", actor="developer", target="interface Loopback200", session="s", proposal_id="chg-old1", operation="create", protected=False)
    audit.record("approve", "ok", actor="developer", approver="developer", target="interface Loopback200", session="s", proposal_id="chg-old1")
    audit.record("apply", "ok", actor="developer", approver="developer", target="interface Loopback200", session="s", proposal_id="chg-old1")
    e = engine(FakeSwitch(), audit, tmp_path)
    v = e._view(e._get("chg-old1"))
    assert v["state"] == "verified" and v["approver"] == "developer" and "audit log" in v["restored"]
    with pytest.raises(PolicyError) as ei:
        e.rollback("chg-old1", s)
    assert ei.value.code == "restored_read_only"


def test_audit_survives_a_torn_write_and_verifies_across_a_glued_line(tmp_path, monkeypatch):
    import audit as au
    a = au.Audit(tmp_path / "a")
    a.record("one", "ok")
    real = au.os.write
    state = {"n": 0}

    def torn(fd, data):
        state["n"] += 1
        if state["n"] == 1:
            real(fd, bytes(data)[:40])          # part of the line reaches the file, then the write fails
            raise OSError("disk error")
        return real(fd, data)
    monkeypatch.setattr(au.os, "write", torn)
    with pytest.raises(OSError):
        a.record("two", "ok")
    monkeypatch.setattr(au.os, "write", real)
    a.record("three", "ok")                      # must start on a fresh line, not be glued to the fragment
    raw = a.path.read_bytes().split(b"\n")
    assert sum(1 for l in raw if l.strip()) == 3 and a.verify_chain() is True
    # a file that already has the OLD damage (fragment glued to a whole record) still verifies and a new Auditor starts
    lines = a.path.read_bytes().split(b"\n")
    glued = lines[1] + lines[2]
    a.path.write_bytes(lines[0] + b"\n" + glued + b"\n")
    b = au.Audit(tmp_path / "a")
    assert b.verify_chain() is True
    b.record("four", "ok")
    assert b.verify_chain() is True


def test_rollback_is_truthful_checks_the_switch_and_names_later_changes(audit, tmp_path):
    sw, s = FakeSwitch(), session()
    e = engine(sw, audit, tmp_path)
    a = e.propose(s, "create", "vlan 777", "+ vlan 777", cli=["vlan 777"], expect_present=["vlan 777"]); e.approve(a["id"], s); e.apply(a["id"], s)
    b = e.propose(s, "create", "vlan 888", "+ vlan 888", cli=["vlan 888"], expect_present=["vlan 888"]); e.approve(b["id"], s); e.apply(b["id"], s)
    with pytest.raises(PolicyError) as ei:
        e.rollback(a["id"], s)                       # b was applied later: the whole-snapshot restore would silently undo it
    assert ei.value.code == "later_changes" and b["id"] in str(ei.value) and "ALSO undo" in str(ei.value)
    v = e.rollback(b["id"], s)                       # the newest has nothing after it
    assert v["state"] == "rolled_back" and v["rolled_back_by"] and v["rollback_check"]["ok"] in (True, None) and v["switch_changed"] in (True, None)
    v = e.rollback(a["id"], s, acknowledge=True)
    assert v["state"] == "rolled_back" and "rollback_check" in v
    with pytest.raises(PolicyError) as ei:
        e.rollback(a["id"], s)                       # already rolled back: not "applied"
    assert ei.value.code == "not_applied"
