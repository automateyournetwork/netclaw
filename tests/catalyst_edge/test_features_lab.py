"""Feature-stage driver (spec 9000): shape validation, dry-run, ordering/needs, stop-on-failure, secrets, rollback, safety. Fake CLI only."""
import re, sys, textwrap
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "scripts" / "catalyst-edge"))
import catalyst_edge_features_lab as fl   # noqa: E402

AUTH, PRIV = "Auth-Secret-123", "Priv-Secret-456"
ENV_SNMP = {"C9K_SNMPV3_AUTH_PASSWORD": AUTH, "C9K_SNMPV3_PRIV_PASSWORD": PRIV}


import shutil, tempfile
MON_DIR = Path(tempfile.mkdtemp(prefix="nc-monstage-"))     # only the monitoring stage: other workers' stages are tested by their own files
shutil.copy(ROOT / "scripts/catalyst-edge/lab_stages/monitoring.py", MON_DIR / "monitoring.py")


def run(argv, **kw):
    kw.setdefault("stages_dir", MON_DIR)
    return fl.main(argv, **kw)


class FakeCli:
    """Keeps a running-config set; `no X` removes X. Answers the monitoring stage's show commands from it."""
    def __init__(self, reject=(), preset=()):
        self.cfg, self.log, self.reject, self.secret_lines = set(preset), [], tuple(reject), []

    def config(self, lines, wait=1.5):
        out = ""
        for l in lines:
            self.log.append(l)
            if any(l.startswith(r) for r in self.reject):
                out += f"{l}\n% Invalid input detected at '^' marker.\n"; continue
            l = l.strip()
            if l.startswith("no "):
                self.cfg = {c for c in self.cfg if not c.startswith(l[3:])}
            else:
                self.cfg.add(l)
        return out

    def run(self, cmd, wait=3):
        self.log.append(cmd)
        if re.match(r"\s*(reload|write\s+erase|erase|format)", cmd):
            raise SystemExit("refusing forbidden command")
        m = re.match(r"show running-config \| include (.*)", cmd)
        if m:
            return "\n".join(c for c in sorted(self.cfg) if re.search(m.group(1), c) and not c.startswith("snmp-server user"))
        if cmd.startswith("show logging"):
            return "Trap logging: level informational, 10 message lines logged" if any(c.startswith("logging host") for c in self.cfg) else ""
        if cmd == "show lldp":
            return "Status: ACTIVE" if "lldp run" in self.cfg else "% LLDP is not enabled"
        if cmd == "show cdp":
            return "Sending CDP packets every 60 seconds" if "cdp run" in self.cfg else "% CDP is not enabled"
        if cmd == "show snmp host":
            return "\n".join(f"Notification host: {m.group(1)}   udp-port: {m.group(3)}   type: trap\nuser: {m.group(2)}   security model: v3 priv"
                             for c in self.cfg for m in [re.match(r"snmp-server host (\S+) traps version 3 priv (\S+) udp-port (\d+)", c)] if m)
        if cmd == "show snmp user":
            return "\n".join(f"User name: {c.split()[2]}" for c in self.cfg if c.startswith("snmp-server user"))
        return ""


@pytest.fixture
def stages():
    return fl.discover(MON_DIR, env=ENV_SNMP)


def stage_file(d, name, body):
    (d / f"{name}.py").write_text(textwrap.dedent(body))


GOOD = lambda name, order, needs="[]", extra="": f'''
STAGE = {{"name": "{name}", "order": {order}, "wait": 0, "config": ["hostname-keep"], "checks": [("show version", "ok", "proof {name}")],
         "rollback": [], "needs": {needs}{extra}}}
'''


# ---- shape ---------------------------------------------------------------------------------------------------
def test_monitoring_stage_shape_valid(stages):
    s = {x["name"]: x for x in stages}["monitoring"]
    assert s["order"] == 10 and s["needs"] == [] and s["config"] and s["checks"] and s["rollback"]


@pytest.mark.parametrize("bad", [
    'STAGE = {"name": "x"}',
    'STAGE = {"name": "x", "order": "1", "wait": 0, "config": [], "checks": [("show a", "a", "p")], "rollback": [], "needs": []}',
    'STAGE = {"name": "x", "order": 1, "wait": 0, "config": [], "checks": [], "rollback": [], "needs": []}',
    'STAGE = {"name": "x", "order": 1, "wait": 0, "config": [], "checks": [("show a", "(", "p")], "rollback": [], "needs": []}',
    'STAGE = {"name": "x", "order": 1, "wait": 0, "config": [], "checks": [("conf t", "a", "p")], "rollback": [], "needs": []}',
    'STAGE = {"name": "x", "order": 1, "wait": 0, "config": [], "checks": [("show a", "a")], "rollback": [], "needs": []}',
    'STAGE = {"name": "X!", "order": 1, "wait": 0, "config": [], "checks": [("show a", "a", "p")], "rollback": [], "needs": []}',
])
def test_malformed_stage_fails_loudly(tmp_path, bad):
    stage_file(tmp_path, "x", bad)
    with pytest.raises(fl.StageError):
        fl.discover(tmp_path)
    out = []
    assert fl.main(["--dry-run"], stages_dir=tmp_path, env={}, say=out.append) == 2 and "REFUSED" in out[0]


def test_needs_unknown_or_not_earlier_rejected(tmp_path):
    stage_file(tmp_path, "a", GOOD("a", 10, '["ghost"]'))
    with pytest.raises(fl.StageError, match="unknown"):
        fl.discover(tmp_path)
    stage_file(tmp_path, "a", GOOD("a", 10, '["b"]')); stage_file(tmp_path, "b", GOOD("b", 20))
    with pytest.raises(fl.StageError, match="earlier"):
        fl.discover(tmp_path)


@pytest.mark.parametrize("line", ["reload", "write erase", "erase flash:", "format flash:", "app-hosting appid x", "delete /force flash:a"])
def test_stage_with_forbidden_line_refused(tmp_path, line):
    stage_file(tmp_path, "x", GOOD("x", 1).replace('"hostname-keep"', repr(line)))
    with pytest.raises(fl.StageError, match="forbidden"):
        fl.discover(tmp_path)


def test_monitoring_never_emits_forbidden_or_app_hosting(stages):
    for s in stages:
        for key in ("config", "best_effort", "rollback"):
            assert not [l for l in s.get(key, []) if fl.FORBIDDEN.match(l)]


# ---- dry run -------------------------------------------------------------------------------------------------
def test_dry_run_touches_nothing_and_prints_no_secret():
    cli, out = FakeCli(), []
    assert run(["--dry-run"], cli=cli, env=dict(ENV_SNMP), say=out.append) == 0
    assert cli.log == [] and cli.cfg == set()
    text = "\n".join(out)
    assert "logging host 172.31.254.2" in text and "<C9K_SNMPV3_AUTH_PASSWORD>" in text and AUTH not in text and PRIV not in text


# ---- apply / idempotence / save ------------------------------------------------------------------------------
def test_run_applies_checks_then_saves_and_is_idempotent():
    cli, out = FakeCli(), []
    assert run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=out.append) == 0
    assert "write memory" in cli.log and cli.log.index("write memory") > max(i for i, l in enumerate(cli.log) if l.startswith("snmp-server host"))
    before = set(cli.cfg)
    assert run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=out.append) == 0
    assert cli.cfg == before
    assert AUTH not in "\n".join(out) and PRIV not in "\n".join(out)


def test_secret_substituted_only_on_the_wire():
    cli = FakeCli()
    run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=lambda *_: None)
    user = [l for l in cli.log if l.startswith("snmp-server user")]
    assert user and AUTH in user[0] and PRIV in user[0] and "<C9K" not in user[0]


def test_rejection_message_redacts_secret():
    cli, out = FakeCli(reject=("snmp-server user",)), []
    cli.config = (lambda orig: lambda lines, w=1.5: orig(lines, w).replace("Invalid input", f"Invalid input {AUTH}"))(cli.config)
    assert run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=out.append) == 1
    assert AUTH not in "\n".join(out) and "write memory" not in cli.log


def test_no_secret_no_snmp():
    cli, out = FakeCli(), []
    assert run([], cli=cli, env={}, sleep=lambda s: None, say=out.append) == 0
    assert not [l for l in cli.log if l.startswith("snmp-server")]
    assert any("SNMP skipped" in o for o in out)
    assert "write memory" in cli.log


def test_weak_secret_skips_snmp():
    cli = FakeCli()
    run([], cli=cli, env={"C9K_SNMPV3_AUTH_PASSWORD": "short", "C9K_SNMPV3_PRIV_PASSWORD": PRIV}, sleep=lambda s: None, say=lambda *_: None)
    assert not [l for l in cli.log if l.startswith("snmp-server")]


def test_ntp_only_when_env_set():
    a, b = FakeCli(), FakeCli()
    run([], cli=a, env={}, sleep=lambda s: None, say=lambda *_: None)
    run([], cli=b, env={"C9K_NTP_SERVER": "10.1.1.1"}, sleep=lambda s: None, say=lambda *_: None)
    assert not [l for l in a.log if l.startswith("ntp")] and "ntp server 10.1.1.1" in b.cfg


def test_no_v2c_community_ever():
    cli = FakeCli()
    run([], cli=cli, env=dict(ENV_SNMP, C9K_SNMP_COMMUNITY="public"), sleep=lambda s: None, say=lambda *_: None)
    assert not [l for l in cli.log if "community" in l]


def test_best_effort_rejection_is_warning_not_failure():
    cli, out = FakeCli(reject=("snmp-server enable traps isis", "gnxi")), []
    assert run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=out.append) == 0
    assert any("warn" in o and "isis" in o for o in out) and "write memory" in cli.log


def test_core_rejection_fails_and_does_not_save():
    cli, out = FakeCli(reject=("snmp-server enable traps bgp",)), []
    assert run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=out.append) == 1
    assert "write memory" not in cli.log


# ---- ordering / needs / stop-on-failure ----------------------------------------------------------------------
class ScriptCli:
    def __init__(self, answers): self.answers, self.log = answers, []
    def config(self, lines, wait=1.5): self.log += lines; return ""
    def run(self, cmd, wait=3): self.log.append(cmd); return self.answers.get(cmd, "ok")


def test_ordering_and_stop_on_first_failure(tmp_path):
    for n, o in (("c", 30), ("a", 10), ("b", 20)):
        stage_file(tmp_path, n, GOOD(n, o).replace("hostname-keep", f"cfg-{n}"))
    cli = ScriptCli({})
    assert fl.main([], cli=cli, env={}, stages_dir=tmp_path, sleep=lambda s: None, say=lambda *_: None) == 0
    assert [l for l in cli.log if l.startswith("cfg-")] == ["cfg-a", "cfg-b", "cfg-c"]
    cli = ScriptCli({"show version": "nope"})
    assert fl.main([], cli=cli, env={}, stages_dir=tmp_path, sleep=lambda s: None, say=lambda *_: None) == 1
    assert [l for l in cli.log if l.startswith("cfg-")] == ["cfg-a"] and "write memory" not in cli.log


def test_needs_refused_when_unverified_and_allowed_when_verified(tmp_path):
    stage_file(tmp_path, "a", '''
STAGE = {"name": "a", "order": 10, "wait": 0, "config": ["cfg-a"], "checks": [("show a", "ready", "a ready")], "rollback": [], "needs": []}
''')
    stage_file(tmp_path, "b", GOOD("b", 20, '["a"]').replace("hostname-keep", "cfg-b"))
    cli, out = ScriptCli({"show a": "not yet"}), []
    assert fl.main(["--only", "b"], cli=cli, env={}, stages_dir=tmp_path, sleep=lambda s: None, say=out.append) == 2
    assert "cfg-b" not in cli.log and any("needs 'a'" in o for o in out)
    cli = ScriptCli({"show a": "ready"})
    assert fl.main(["--only", "b"], cli=cli, env={}, stages_dir=tmp_path, sleep=lambda s: None, say=lambda *_: None) == 0
    assert "cfg-b" in cli.log and "cfg-a" not in cli.log


def test_needs_satisfied_by_earlier_stage_in_same_run(tmp_path):
    stage_file(tmp_path, "a", GOOD("a", 10).replace("hostname-keep", "cfg-a"))
    stage_file(tmp_path, "b", GOOD("b", 20, '["a"]').replace("hostname-keep", "cfg-b"))
    cli = ScriptCli({})
    assert fl.main([], cli=cli, env={}, stages_dir=tmp_path, sleep=lambda s: None, say=lambda *_: None) == 0


def test_only_from_and_unknown(tmp_path):
    for n, o in (("a", 10), ("b", 20), ("c", 30)):
        stage_file(tmp_path, n, GOOD(n, o).replace("hostname-keep", f"cfg-{n}"))
    cli = ScriptCli({})
    fl.main(["--from", "b"], cli=cli, env={}, stages_dir=tmp_path, sleep=lambda s: None, say=lambda *_: None)
    assert [l for l in cli.log if l.startswith("cfg-")] == ["cfg-b", "cfg-c"]
    assert fl.main(["--only", "zzz"], cli=cli, env={}, stages_dir=tmp_path, say=lambda *_: None) == 2


# ---- verify / rollback ---------------------------------------------------------------------------------------
def test_verify_is_read_only():
    cli = FakeCli(); out = []
    assert run(["--verify"], cli=cli, env=dict(ENV_SNMP), say=out.append) == 1     # nothing configured yet
    assert cli.cfg == set() and "write memory" not in cli.log and all(l.startswith("show") for l in cli.log)
    run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=lambda *_: None)
    cli.log.clear()
    assert run(["--verify"], cli=cli, env=dict(ENV_SNMP), say=lambda *_: None) == 0
    assert all(l.startswith("show") for l in cli.log)


def test_rollback_removes_then_verifies_absence_and_saves():
    cli, out = FakeCli(), []
    run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=lambda *_: None)
    assert run(["--rollback", "monitoring"], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=out.append) == 0
    assert not [c for c in cli.cfg if c.startswith(("logging host", "snmp-server host", "snmp-server user", "snmp-server enable"))]
    assert {"netconf-yang", "restconf", "lldp run", "cdp run"} <= cli.cfg      # shared services are left alone
    assert run(["--verify"], cli=cli, env=dict(ENV_SNMP), say=lambda *_: None) == 1


def test_rollback_incomplete_does_not_save():
    class Sticky(FakeCli):
        def config(self, lines, wait=1.5):
            return super().config([l for l in lines if not l.startswith("no logging host")], wait)
    cli = Sticky()
    run([], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=lambda *_: None)
    cli.log.clear()
    assert run(["--rollback", "monitoring"], cli=cli, env=dict(ENV_SNMP), sleep=lambda s: None, say=lambda *_: None) == 1
    assert "write memory" not in cli.log


def test_rollback_refused_when_another_stage_needs_it(tmp_path):
    stage_file(tmp_path, "a", GOOD("a", 10, extra=', "rollback_checks": [("show a", "x", "p")]').replace('"rollback": []', '"rollback": ["no a"]'))
    stage_file(tmp_path, "b", GOOD("b", 20, '["a"]'))
    assert fl.main(["--rollback", "a"], cli=ScriptCli({}), env={}, stages_dir=tmp_path, say=lambda *_: None) == 2


def test_driver_cli_refuses_reload(stages):
    with pytest.raises(SystemExit):
        FakeCli().run("reload")
