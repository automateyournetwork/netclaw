import sys, types
from pathlib import Path
import importlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
rb = importlib.import_module("catalyst_edge_rebuild")


def test_phase_order_is_safe():
    p = rb.PHASES
    # PKI for HTTPS happens before anything is installed; the real-certificate (gnmi) step is after the app is healthy and before risk
    assert p.index("pki") < p.index("install") < p.index("health") < p.index("gnmi") < p.index("verify")
    assert p[0] == "preflight" and set(rb.FN) == set(p)


def test_gate_stops_with_a_message():
    rb.gate(True, "fine")
    try:
        rb.gate(False, "nope")
    except rb.Gate as g:
        assert "nope" in str(g)
    else:
        raise AssertionError("gate did not stop")


def test_preflight_refuses_a_c9200(monkeypatch):
    class FakeCli:
        def __init__(self, env): pass
        def run(self, cmd, wait=3):
            return "PID: C9200-24P , VID: V03" if "inventory" in cmd else ""
        def close(self): pass
    monkeypatch.setattr(rb.ce, "Cli", FakeCli)
    try:
        rb.p_preflight({}, None)
    except rb.Gate as g:
        assert "9300" in str(g)
    else:
        raise AssertionError("a C9200 must be refused")


def test_fresh_ssh_reports_failure_without_secrets(monkeypatch):
    def boom(env): raise EOFError()
    monkeypatch.setattr(rb.ce, "Cli", boom)
    monkeypatch.setattr(rb.time, "sleep", lambda s: None)
    try:
        rb.fresh_ssh({"C9K_PASSWORD": "hunter2"}, tries=2, wait=0)
    except rb.Gate as g:
        assert "fresh connection" in str(g) and "hunter2" not in str(g)
    else:
        raise AssertionError("expected a gate failure")


def test_drive_answers_prompts_until_the_prompt_returns():
    sent = []
    class C:
        def run(self, cmd, wait=3):
            sent.append(cmd)
            return {"crypto pki enroll X": "% Include the router serial number in the subject name? [yes/no]:",
                    "no": "cat9300(config)#"}.get(cmd, "cat9300(config)#")
    out = rb.drive(C(), "crypto pki enroll X")
    assert sent == ["crypto pki enroll X", "no"] and out.endswith("#")


def test_the_script_never_prints_the_p12_password():
    src = Path(rb.__file__).read_text()
    # the password only ever appears inside the switch command string and is never passed to say()/print()
    assert "say(f\"{pw}" not in src and "print(pw" not in src


def test_pki_leaves_a_working_https_server_alone(monkeypatch):
    touched = []
    monkeypatch.setattr(rb, "restconf_ok", lambda env: True)
    monkeypatch.setattr(rb, "fresh_ssh", lambda env, **k: "ok")
    monkeypatch.setattr(rb.ce, "Cli", lambda env: touched.append("cli") or (_ for _ in ()).throw(AssertionError("must not open a config session")))
    rb.p_pki({}, None)
    assert touched == []
