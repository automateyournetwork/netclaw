"""Two-person mode: the system unit under `unifimcp`, `migrate-system`, `migrate-user`, `diagnose` (spec 305, research D2/D3).

No real sudo: `UNIFI_SUDO` points at a fake that logs its argv, re-roots absolute system paths under
`UNIFI_SYSTEM_ROOT`, and makes files "belong to another user" by dropping every permission bit.
Needs a non-root user (os.access is what diagnose relies on).
"""
import os
import re
import unittest

from common import AGENT_TOKEN, CHANGE_SET_TOOLS, UNIT_V091, ScriptCase, px

executable = px.executable

FAKE_SUDO = r'''#!/usr/bin/env python3
import os, sys
root, log = os.environ["UNIFI_SYSTEM_ROOT"], os.environ["FAKE_LOG_DIR"]
argv = sys.argv[1:]
open(log + "/sudo.log", "a").write(" ".join(argv) + "\n")
if argv[:1] == ["-v"]:
    sys.exit(0)
if argv[:3] == ["-k", "-n", "-l"]:
    grant = os.environ.get("FAKE_NOPASSWD_GRANT")
    print(f"    (root) NOPASSWD: {grant}" if grant else "", end="")
    sys.exit(0 if grant else 1)
if argv[:2] == ["-k", "-n"]:
    sys.exit(0 if os.environ.get("FAKE_NOPASSWD") else 1)
if argv[:2] == ["-n", "true"]:
    sys.exit(0 if os.environ.get("FAKE_NOPASSWD") else 1)
if argv[:1] == ["-u"]:
    argv = argv[2:]
argv = [root + a if a.startswith(("/etc/", "/var/", "/usr/local/")) else a for a in argv]
name, args = argv[0], argv[1:]
if name == "systemd-sysusers":
    sys.exit(0)
if name == "systemd-tmpfiles":
    for line in open(args[-1]):
        if line.startswith("d "):
            os.makedirs(root + line.split()[1], exist_ok=True)
    sys.exit(0)
if name == "install":
    cleaned, skip = [], False
    for a in args:
        if skip:
            skip = False
        elif a in ("-o", "-g"):
            skip = True
        else:
            cleaned.append(a)
    if len(cleaned) > 1 and cleaned[-2].startswith(root) and os.path.isfile(cleaned[-2]):
        os.chmod(cleaned[-2], 0o600)  # root can read what the unprivileged user cannot
    done = os.system(" ".join(["install"] + ["'%s'" % a for a in cleaned]))
    dst = cleaned[-1]
    if done == 0 and "-d" not in cleaned and os.path.isfile(dst):
        owner = args[args.index("-o") + 1] if "-o" in args else ""
        if owner == "root":
            os.chmod(dst, 0o555 if os.access(dst, os.X_OK) else 0o444)
        elif owner == "unifimcp":
            os.chmod(dst, 0)
    sys.exit(1 if done else 0)
if name == "tee":
    os.chmod(args[0], 0o600)
    open(args[0], "w").write(sys.stdin.read())
    os.chmod(args[0], 0o444 if "systemd" in args[0] else 0)
    sys.exit(0)
os.execvp(name, argv)
'''

FAKE_SYSTEMCTL = r'''#!/bin/sh
echo "$@" >> "$FAKE_LOG_DIR/systemctl.log"
case "$1" in
  --user) exit 0;;
  is-active) echo active; exit 0;;
  show) if [ -f "$FAKE_LOG_DIR/show.txt" ]; then cat "$FAKE_LOG_DIR/show.txt"; else cat <<EOS
LoadState=loaded
ActiveState=active
User=unifimcp
MainPID=4242
FragmentPath=/etc/systemd/system/rustunifimcp.service
ExecStart={ path=/usr/local/bin/rustunifimcp ; argv[]=/usr/local/bin/rustunifimcp --host 127.0.0.1 --port 30033 --tokens-file /var/lib/unifimcp/tokens.json }
EOS
  fi; exit 0;;
esac
exit 0
'''
UNIT = "rustunifimcp.service"
SYS_BIN = "/usr/local/bin/rustunifimcp"
SHOW = ("LoadState=loaded\nActiveState=active\nUser=unifimcp\nMainPID=1\nFragmentPath=/etc/systemd/system/rustunifimcp.service\n"
        "ExecStart={ argv[]=/usr/local/bin/rustunifimcp --host 127.0.0.1 }\n")


@unittest.skipUnless(os.geteuid() != 0, "needs a non-root user")
class TwoPersonTest(ScriptCase):
    def setUp(self):
        super().setUp()
        self.sysroot = self.tmp / "sys"
        (self.sysroot / "etc" / "systemd" / "system").mkdir(parents=True)  # exists on any systemd host
        executable(self.bin / "sudo", FAKE_SUDO)
        executable(self.bin / "systemctl", FAKE_SYSTEMCTL)
        self.sudo = str(self.bin / "sudo")

    def run_script(self, *args, code=0, **env):
        return super().run_script(*args, code=code, UNIFI_SUDO=self.sudo, UNIFI_SYSTEM_ROOT=str(self.sysroot), **env)

    def sys_path(self, path):
        return self.sysroot / path.lstrip("/")

    def sudo_log(self):
        return (self.logs / "sudo.log").read_text()

    def append_env(self, text):
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + text)

    def read_system(self, path):
        """Read a file the fake made unreadable to the agent, as root would."""
        target = self.sys_path(path)
        target.chmod(0o600)
        text = target.read_text()
        target.chmod(0)
        return text

    def migrate(self, **env):
        self.write_env(UNIFI_WRITE_MODE="two-person", **env)
        self.run_script("configure", code=6)
        root = self.unifi_root()  # what the agent's account could have planted while in lab mode
        (root / "tokens.json").write_text('{"version":1,"tokens":[{"name":"netclaw-agent"},{"name":"planted","actor_type":"human"}]}')
        (root / "changesets.json").write_text('{"marker":"state"}')
        (root / "audit.jsonl").write_text('{"event":"marker"}\n')
        (root / "audit-hmac.key").write_text("old-user-hmac-key")
        return self.run_script("migrate-system")

    def fake_system_store(self):
        """The fake server mints nothing; stand in for the store the real one writes as the service user."""
        path = self.sys_path("/var/lib/unifimcp/tokens.json")
        path.write_text('{"version":1,"tokens":[{"name":"netclaw-agent","actor_type":"agent"}]}')
        path.chmod(0)

    def test_two_person_without_the_system_form_exits_6_and_names_the_fix(self):
        self.write_env(UNIFI_WRITE_MODE="two-person")
        for command in ("configure", "enable", "start", "restart"):
            self.assertIn("migrate-system", self.run_script(command, code=6))
        self.assertIn("migrate-system", self.run_script("diagnose", code=5))

    def test_migrate_system_refuses_the_wrong_mode_and_a_missing_key(self):
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.assertIn("two-person", self.run_script("migrate-system", code=2))
        self.write_env(UNIFI_WRITE_MODE="two-person", UNIFI_API_KEY="")
        self.assertIn("UNIFI_API_KEY", self.run_script("migrate-system", code=2))
        self.assertFalse((self.logs / "sudo.log").exists())

    def test_migrate_system_runs_the_privileged_steps_in_order_through_one_sudo_session(self):
        self.assertIn("diagnose ok", self.migrate())
        log = self.sudo_log().splitlines()
        needles = ["-v", "systemd-sysusers", "systemd-tmpfiles --create", "install -m 0755 -o root -g root",
                   f"{SYS_BIN} token set-scope", "systemctl daemon-reload", f"systemctl enable {UNIT}", f"systemctl restart {UNIT}"]
        positions = [next(i for i, line in enumerate(log) if needle in line) for needle in needles]
        self.assertEqual(positions, sorted(positions), log)
        self.assertTrue(all(line.split()[0] in ("-n", "-v", "-k", "-u", "systemd-sysusers", "systemd-tmpfiles", "install", "tee", "systemctl", "test", "rm")
                            for line in log), log)
        self.assertIn("--user stop netclaw-unifi-mcp.service", self.systemctl_log())

    def test_passwordless_sudo_skips_the_password_check_sudo_rs_would_refuse(self):
        self.write_env(UNIFI_WRITE_MODE="two-person")
        # it migrates, then its own diagnose rightly fails the agent's account for having passwordless sudo
        self.assertIn("passwordless sudo", self.run_script("migrate-system", code=5, FAKE_NOPASSWD="1"))
        log = self.sudo_log().splitlines()
        self.assertEqual(log[0], "-n true")
        self.assertNotIn("-v", log)

    def test_migrate_system_carries_only_the_audit_log_and_leaves_no_secret_in_the_runtime_home(self):
        out = self.migrate(UNIFI_MCP_TOKEN="old-user-unit-bearer")
        self.assertIn("not carried over", out)
        self.assertIn("restart the gateway", out)
        self.assertIn("re-plan", out)
        audit = self.sys_path("/var/lib/unifimcp/audit.jsonl")
        os.chmod(audit, 0o600)
        self.assertIn("marker", audit.read_text())
        # T056: nothing from the agent-writable stores comes across, and the fake server mints nothing
        for fresh in ("tokens.json", "changesets.json"):
            self.assertFalse(self.sys_path(f"/var/lib/unifimcp/{fresh}").exists(), fresh)
        self.assertNotIn("planted", self.sudo_log())
        self.assertRegex(self.server_log(), r"(?m)^token add --tokens-file \S*/var/lib/unifimcp/tokens.json --name netclaw-agent ")
        self.assertNotIn("old-user-hmac-key", self.read_system("/var/lib/unifimcp/audit-hmac.key"))
        controllers = self.read_system("/etc/unifimcp/controllers.json")
        self.assertIn("/etc/unifimcp/secrets/unifi.key", controllers)
        self.assertNotIn("k3y-value-for-tests", controllers)
        self.assertEqual(self.read_system("/etc/unifimcp/secrets/unifi.key").strip(), "k3y-value-for-tests")
        self.assertNotIn("k3y-value-for-tests", self.sudo_log())
        root = self.unifi_root()
        for gone in ("tokens.json", "changesets.json", "audit.jsonl", "audit-hmac.key", "controllers.json", "secrets"):
            self.assertFalse((root / gone).exists(), gone)
        self.assertEqual(self.units(), [])
        env = (self.runtime / ".env").read_text()
        self.assertRegex(env, r'(?m)^UNIFI_API_KEY=("")?$')
        self.assertRegex(env, rf"(?m)^UNIFI_MCP_TOKEN={AGENT_TOKEN}$")
        self.assertNotIn("old-user-unit-bearer", env)

    def test_remigrating_onto_a_retained_store_rotates_the_agent_bearer(self):
        self.sys_path("/var/lib/unifimcp").mkdir(parents=True)
        self.fake_system_store()  # kept by `remove` without --purge; it does not know the user unit's bearer
        self.migrate(UNIFI_MCP_TOKEN="old-user-unit-bearer")
        self.assertEqual(len(self.token_calls("rotate")), 1)
        self.assertEqual(self.token_calls("add"), [])
        self.assertNotIn("old-user-unit-bearer", (self.runtime / ".env").read_text())

    def test_remigrating_keeps_retained_system_audit_and_files_the_incoming_log_beside_it(self):
        lib = self.sys_path("/var/lib/unifimcp")
        lib.mkdir(parents=True)
        (lib / "audit.jsonl").write_text('{"event":"system-history"}\n')
        self.migrate()
        self.assertIn("system-history", self.read_system("/var/lib/unifimcp/audit.jsonl"))
        carried = [p for p in lib.iterdir() if p.name.startswith("audit.user-") and p.name.endswith(".jsonl")]
        self.assertEqual(len(carried), 1)
        self.assertIn("marker", self.read_system(f"/var/lib/unifimcp/{carried[0].name}"))

    def test_the_system_unit_is_the_tarballs_own_unit_with_only_execstart_replaced(self):
        self.migrate()
        unit = self.sys_path(f"/etc/systemd/system/{UNIT}").read_text()
        self.assertNotRegex(unit, r"@[A-Z_]+@")
        execstart = re.search(r"^ExecStart=(?:.*\\\n)*.*\n", unit, re.M)[0]
        for wanted in (f"{SYS_BIN} ", "--host 127.0.0.1", "--port 30033", "--approval-timeout-secs 900", "--controllers-file /etc/unifimcp/controllers.json",
                       "--tokens-file /var/lib/unifimcp/tokens.json", "--state-file /var/lib/unifimcp/changesets.json",
                       "--audit-hmac-key-file /var/lib/unifimcp/audit-hmac.key", "--audit-log-file /var/lib/unifimcp/audit.jsonl"):
            self.assertIn(wanted, execstart)
        for forbidden in ("--lab-mode", "--allow-self-approval", "--allow-direct-commit", "--allowed-host", "--allowed-origin", "--tls-cert", "--allow-insecure-bind"):
            self.assertNotIn(forbidden, unit)
        strip = lambda text: re.sub(r"^ExecStart=(?:.*\\\n)*.*\n", "", text, flags=re.M)
        self.assertEqual(strip(unit), strip(UNIT_V091))  # every hardening line, comment and section verbatim

    def test_direct_commit_adds_its_flag_and_client_action_to_the_system_form(self):
        show = self.logs / "show.txt"
        show.write_text(SHOW.replace("--host 127.0.0.1", "--host 127.0.0.1 --allow-direct-commit"))
        self.migrate(UNIFI_ALLOW_DIRECT_COMMIT="true")
        execstart = re.search(r"^ExecStart=.*$", self.sys_path(f"/etc/systemd/system/{UNIT}").read_text(), re.M)[0]
        self.assertIn("--allow-direct-commit", execstart)
        self.assertNotIn("--lab-mode", execstart)
        scopes = [line for line in self.server_log().splitlines() if "set-scope" in line][-1]
        tools = scopes.split("--tools ")[1].split()[0].split(",")
        self.assertEqual(len(tools), 21)
        self.assertIn("unifi_client_action", tools)
        show.write_text(SHOW)  # a service started before the flag was set
        self.assertIn("no --allow-direct-commit", self.run_script("diagnose", code=5))

    def test_the_port_and_window_follow_the_environment(self):
        self.migrate(UNIFI_MCP_PORT="30099", UNIFI_APPROVAL_TIMEOUT_SECS="120")
        unit = self.sys_path(f"/etc/systemd/system/{UNIT}").read_text()
        self.assertIn("--port 30099", unit)
        self.assertIn("--approval-timeout-secs 120", unit)

    def test_the_agent_token_has_the_change_set_tools_and_never_approve_or_add_controller(self):
        self.migrate(UNIFI_AGENT_SITES="default")
        scopes = [line for line in self.server_log().splitlines() if "set-scope" in line][-1]
        tools = scopes.split("--tools ")[1].split()[0].split(",")
        self.assertEqual(len(tools), 20)
        self.assertTrue(set(CHANGE_SET_TOOLS) <= set(tools))
        for banned in ("unifi_approve_change_set", "unifi_add_controller"):
            self.assertNotIn(banned, tools)
        self.assertIn("--devices unifi", scopes)
        self.assertIn("--sites default", scopes)
        self.assertIn("/var/lib/unifimcp/tokens.json", scopes)

    def test_commands_act_on_the_system_form(self):
        self.migrate()
        for verb in ("restart", "stop", "start"):
            self.run_script(verb)
            self.assertIn(f"systemctl {verb} {UNIT}", self.sudo_log())
        self.assertNotIn("--user restart", self.systemctl_log())
        self.assertIn("rustunifimcp 0.10.1", self.run_script("status"))
        self.run_script("remove")
        self.assertFalse(self.sys_path(f"/etc/systemd/system/{UNIT}").exists())
        self.assertFalse(self.sys_path(SYS_BIN).exists())
        self.assertTrue(self.sys_path("/var/lib/unifimcp").exists())
        self.run_script("remove", "--purge")
        self.assertFalse(self.sys_path("/var/lib/unifimcp").exists())
        self.assertFalse(self.sys_path("/etc/unifimcp").exists())

    def test_lab_configure_is_refused_while_the_system_form_is_installed(self):
        self.migrate()
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.assertIn("migrate-user", self.run_script("configure", code=2))

    def test_diagnose_two_person_names_each_separation_failure(self):
        self.migrate()
        self.fake_system_store()
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        show = self.logs / "show.txt"
        for text, needle in ((SHOW.replace("User=unifimcp", "User=operator"), "user"),
                             (SHOW.replace("/etc/systemd/system", "/home/x/.config/systemd/user"), "system"),
                             (SHOW.replace("--host 127.0.0.1", "--host 127.0.0.1 --lab-mode"), "--lab-mode"),
                             (SHOW.replace("--host 127.0.0.1", "--host 127.0.0.1 --allow-self-approval"), "--allow-self-approval"),
                             (SHOW.replace("LoadState=loaded", "LoadState=not-found"), "not loaded")):
            show.write_text(text)
            self.assertIn(needle, self.run_script("diagnose", code=5))
        show.unlink()
        for path, needle in (("/var/lib/unifimcp/tokens.json", "token store"), ("/var/lib/unifimcp/audit-hmac.key", "audit HMAC"),
                             ("/etc/unifimcp/secrets/unifi.key", "API key"), (SYS_BIN, "binary")):
            target = self.sys_path(path)
            before = target.stat().st_mode & 0o777
            target.chmod(before | 0o200)
            self.assertIn(needle, self.run_script("diagnose", code=5))
            target.chmod(before)
        state = self.sys_path("/var/lib/unifimcp/changesets.json")
        state.write_text("{}")
        self.assertIn("change-set state", self.run_script("diagnose", code=5))
        state.unlink()
        self.append_env("UNIFI_API_KEY=back\n")
        self.assertIn("UNIFI_API_KEY", self.run_script("diagnose", code=5))

    def test_diagnose_fails_when_the_agent_has_passwordless_sudo(self):
        self.migrate()
        self.assertIn("passwordless sudo", self.run_script("diagnose", code=5, FAKE_NOPASSWD="1"))
        self.assertIn("passwordless sudo", self.run_script("diagnose", code=5, FAKE_NOPASSWD_GRANT="/usr/bin/cat"))
        self.assertIn("diagnose ok", self.run_script("diagnose"))

    def test_diagnose_fails_while_the_user_unit_still_exists(self):
        self.migrate()
        unit = self.home / ".config" / "systemd" / "user" / "netclaw-unifi-mcp.service"
        unit.parent.mkdir(parents=True, exist_ok=True)
        unit.write_text("[Service]\n")
        self.assertIn("user unit", self.run_script("diagnose", code=5))

    def test_migrate_system_copies_a_custom_ca_into_etc(self):
        ca = self.tmp / "private-ca.pem"
        ca.write_text("PEM-DATA\n")
        self.migrate(UNIFI_CA_PATH=str(ca))
        self.assertEqual(self.sys_path("/etc/unifimcp/ca.pem").read_text(), "PEM-DATA\n")
        self.assertIn('"ca_pem_path": "/etc/unifimcp/ca.pem"', self.read_system("/etc/unifimcp/controllers.json"))

    def test_configure_re_renders_the_unit_when_the_port_changes(self):
        self.migrate()
        before = self.sudo_log()
        self.run_script("configure")
        self.assertEqual(self.sudo_log().count("daemon-reload"), before.count("daemon-reload"))  # unchanged: no reload
        self.append_env("UNIFI_MCP_PORT=30099\n")
        self.run_script("configure")
        self.assertIn("--port 30099", self.sys_path(f"/etc/systemd/system/{UNIT}").read_text())
        tail = self.sudo_log()[len(before):]
        self.assertLess(tail.index("daemon-reload"), tail.index(f"systemctl try-restart {UNIT}"))
        self.assertNotIn(f"systemctl restart {UNIT}", tail)  # configure never starts a stopped unit

    def test_migrate_user_refuses_two_person_and_a_missing_system_form(self):
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.assertIn("system", self.run_script("migrate-user", code=2))
        self.migrate()
        self.assertIn("read-only or lab", self.run_script("migrate-user", code=2))

    def test_migrate_user_brings_back_audit_logs_filed_by_a_re_migration(self):
        lib = self.sys_path("/var/lib/unifimcp")
        lib.mkdir(parents=True)
        (lib / "audit.jsonl").write_text('{"event":"system-history"}\n')
        self.migrate()
        self.fake_system_store()
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.run_script("migrate-user")
        root = self.unifi_root()
        carried = [p for p in root.iterdir() if p.name.startswith("audit.user-")]
        self.assertEqual(len(carried), 1)
        self.assertIn("marker", carried[0].read_text())
        self.assertIn("system-history", (root / "audit.jsonl").read_text())

    def test_migrate_user_moves_state_back_and_removes_the_system_form(self):
        self.migrate()
        self.fake_system_store()
        store = self.sys_path("/var/lib/unifimcp/tokens.json")
        store.chmod(0o600)  # the operator minted an approver while in two-person
        store.write_text('{"version":1,"tokens":[{"name":"netclaw-agent","actor_type":"agent"},{"name":"approver-op","actor_type":"human"}]}')
        store.chmod(0)
        state = self.sys_path("/var/lib/unifimcp/changesets.json")
        state.write_text('{"marker":"two-person-state"}')
        state.chmod(0)
        self.write_env(UNIFI_WRITE_MODE="lab")
        self.assertIn("approver-op", self.run_script("migrate-user"))
        root = self.unifi_root()
        self.assertNotIn("approver-op", (root / "tokens.json").read_text())
        log = self.sudo_log()
        self.assertIn(f"systemctl stop {UNIT}", log)
        self.assertIn(f"systemctl disable {UNIT}", log)
        self.assertIn("netclaw-agent", (root / "tokens.json").read_text())
        self.assertIn("two-person-state", (root / "changesets.json").read_text())
        self.assertEqual(self.mode(root / "tokens.json"), 0o600)
        self.assertEqual((root / "secrets" / "unifi.key").read_text().strip(), "k3y-value-for-tests")
        self.assertIn("--lab-mode", self.units()[0].read_text())
        self.assertFalse(self.sys_path(f"/etc/systemd/system/{UNIT}").exists())
        self.assertFalse(self.sys_path("/etc/unifimcp").exists())
        self.assertFalse(self.sys_path("/var/lib/unifimcp").exists())


if __name__ == "__main__":
    unittest.main()
