import pytest
from policy import role_for_privilege, check_show, is_forbidden, is_protected, writes_allowed, PolicyError, require_write
from audit import Audit, redact


@pytest.mark.parametrize("lvl,role", [(15, "approver"), (14, "read-only"), (1, "read-only"), (0, "refused"), (None, "refused")])
def test_privilege_mapping(lvl, role):
    assert role_for_privilege(lvl) == role


@pytest.mark.parametrize("cmd", ["reload", "reload in 5", "write erase", "erase startup-config", "format flash:", "delete /force flash:x"])
def test_forbidden(cmd):
    assert is_forbidden(cmd)
    with pytest.raises(PolicyError):
        check_show(cmd)


def test_show_allowlist():
    assert check_show("show version | include Version")
    for bad in ["show version; reload", "configure terminal", "show run > flash:x", "show version\nreload"]:
        with pytest.raises(PolicyError):
            check_show(bad)


def test_protected_targets():
    assert is_protected("no iox") and is_protected("app-hosting appid x") and is_protected("aaa new-model")
    assert not is_protected("vlan 999\n name test")


def test_mode_gate_fails_closed():
    assert writes_allowed("lab")
    assert not writes_allowed("production")
    assert not writes_allowed("production", lambda: False)
    assert writes_allowed("production", lambda: True)
    with pytest.raises(PolicyError):
        require_write("approver", "production")
    with pytest.raises(PolicyError):
        require_write("read-only", "lab")


def test_audit_chain_and_hygiene(tmp_path):
    a = Audit(tmp_path)
    a.record("login", "ok", actor="u", password="hunter2", token="x" * 40, session="s")
    a.record("apply", "ok", actor="u", session="s", note="Authorization: Bearer " + "a" * 40)
    text = (tmp_path / "audit.jsonl").read_text()
    assert "hunter2" not in text and "a" * 40 not in text and "x" * 40 not in text
    assert a.verify_chain()
    s = a.summarize("s", commit=False)
    assert s["extra"]["counts"]["login"] == 1
    assert Audit(tmp_path).verify_chain()


def test_redact_nested():
    assert redact({"a": {"api_key": "zzz"}})["a"]["api_key"] == "[redacted]"
