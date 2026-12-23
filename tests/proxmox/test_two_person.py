"""Two-person mode: the system unit under `proxmoxmcp`, `migrate-system`, `migrate-user`, `diagnose` (spec 286, research D4).

No real sudo: `PROXMOX_SUDO` points at a fake that logs its argv, re-roots absolute system paths under
`PROXMOX_SYSTEM_ROOT`, and makes files "belong to another user" by dropping every permission bit.
Needs a non-root user (os.access is what diagnose relies on).
"""
import os
import subprocess
import unittest

from common import SCRIPT, VERSION, ScriptCase, executable

FAKE_SUDO = r'''#!/usr/bin/env python3
import os, sys
root, log = os.environ["PROXMOX_SYSTEM_ROOT"], os.environ["FAKE_LOG_DIR"]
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
        elif owner == "proxmoxmcp":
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
User=proxmoxmcp
MainPID=4242
FragmentPath=/etc/systemd/system/rust-proxmoxmcp.service
ExecStart={ path=/usr/local/bin/rust-proxmoxmcp ; argv[]=/usr/local/bin/rust-proxmoxmcp --host 127.0.0.1 --port 30031 --tokens-file /var/lib/proxmoxmcp/tokens.json }
EOS
  fi; exit 0;;
esac
exit 0
'''

PACKAGING = {"rust-proxmoxmcp.sysusers": 'u proxmoxmcp - "svc" /var/lib/proxmoxmcp /usr/sbin/nologin\n',
             "rust-proxmoxmcp.tmpfiles": "d /etc/proxmoxmcp 0750 root proxmoxmcp -\nd /etc/proxmoxmcp/secrets 0700 proxmoxmcp proxmoxmcp -\n"
                                         "d /var/lib/proxmoxmcp 0700 proxmoxmcp proxmoxmcp -\n",
             "rust-proxmoxmcp.service": "[Service]\nUser=proxmoxmcp\nExecStart=/usr/local/bin/rust-proxmoxmcp\n"}
UNIT = "rust-proxmoxmcp.service"


@unittest.skipUnless("migrate_system" in (SCRIPT.parent / "proxmox_enable.py").read_text() and os.geteuid() != 0,
                     "until commit 12b (migrate-system); needs a non-root user")
class TwoPersonTest(ScriptCase):
    def setUp(self):
        super().setUp()
        packaging = self.proxmox_root() / "bin" / VERSION / "packaging" / "systemd"
        packaging.mkdir(parents=True)
        for name, text in PACKAGING.items():
            (packaging / name).write_text(text)
        self.sysroot = self.tmp / "sys"
        self.sysroot.mkdir()
        executable(self.bin / "sudo", FAKE_SUDO)
        executable(self.bin / "systemctl", FAKE_SYSTEMCTL)
        self.sudo = str(self.bin / "sudo")

    def run_script(self, *args, code=0, **env):
        return super().run_script(*args, code=code, PROXMOX_SUDO=self.sudo, PROXMOX_SYSTEM_ROOT=str(self.sysroot), **env)

    def sys_path(self, path):
        return self.sysroot / path.lstrip("/")

    def sudo_log(self):
        return (self.logs / "sudo.log").read_text()

    def migrate(self, **env):
        self.write_env(PROXMOX_WRITE_MODE="two-person", **env)
        self.run_script("configure", code=6)
        self.proxmox_root().mkdir(exist_ok=True, mode=0o700)
        (self.proxmox_root() / "tokens.json").write_text(  # the agent's account could plant an approver here before migrating
            '{"version":1,"tokens":[{"name":"netclaw-agent"},{"name":"planted","actor_type":"human"}]}')
        (self.proxmox_root() / "changeset-state.json").write_text('{"marker":"state"}')
        (self.proxmox_root() / "audit.jsonl").write_text('{"event":"marker"}\n')
        return self.run_script("migrate-system")

    def fake_system_store(self):
        """The fake server mints nothing; stand in for the store and state the real one writes as the service user."""
        for name, text in (("tokens.json", '{"version":1,"tokens":[{"name":"netclaw-agent","actor_type":"agent"}]}'),
                           ("changeset-state.json", '{"marker":"state"}')):
            path = self.sys_path(f"/var/lib/proxmoxmcp/{name}")
            path.write_text(text)
            path.chmod(0)

    def test_two_person_without_the_system_form_exits_6_and_names_the_fix(self):
        self.write_env(PROXMOX_WRITE_MODE="two-person")
        for command in ("configure", "enable", "start", "restart"):
            self.assertIn("migrate-system", self.run_script(command, code=6))
        self.assertIn("migrate-system", self.run_script("diagnose", code=5))

    def test_migrate_system_refuses_the_wrong_mode_and_a_missing_secret(self):
        self.write_env(PROXMOX_WRITE_MODE="lab")
        self.assertIn("two-person", self.run_script("migrate-system", code=2))
        self.write_env(PROXMOX_WRITE_MODE="two-person", PROXMOX_TOKEN_SECRET="")
        self.assertIn("PROXMOX_TOKEN_SECRET", self.run_script("migrate-system", code=2))
        self.assertFalse((self.logs / "sudo.log").exists())

    def test_migrate_system_runs_the_privileged_steps_in_order_through_one_sudo_session(self):
        self.assertIn("diagnose ok", self.migrate())
        log = self.sudo_log().splitlines()
        needles = ["-v", "systemd-sysusers", "systemd-tmpfiles --create", "install -m 0755 -o root -g root",
                   "/usr/local/bin/rust-proxmoxmcp token set-scopes", f"systemctl daemon-reload", f"systemctl enable {UNIT}",
                   f"systemctl restart {UNIT}"]
        positions = [next(i for i, line in enumerate(log) if needle in line) for needle in needles]
        self.assertEqual(positions, sorted(positions), log)
        self.assertTrue(all(line.split()[0] in ("-v", "-k", "-u", "systemd-sysusers", "systemd-tmpfiles", "install", "tee", "systemctl", "test")
                            for line in log), log)
        self.assertIn("--user stop netclaw-proxmox-mcp.service", self.systemctl_log())

    def test_migrate_system_carries_only_the_audit_log_and_renders_etc_without_leaving_secrets_in_the_runtime_home(self):
        out = self.migrate()
        self.assertIn("not carried over", out)
        self.assertIn("restart the gateway", out)
        audit = self.sys_path("/var/lib/proxmoxmcp/audit.jsonl")
        os.chmod(audit, 0o600)
        self.assertIn("marker", audit.read_text())
        for fresh in ("tokens.json", "changeset-state.json"):  # the fake server mints nothing, so nothing is there at all
            self.assertFalse(self.sys_path(f"/var/lib/proxmoxmcp/{fresh}").exists(), fresh)
        self.assertRegex(self.server_log(), r"(?m)^token add --tokens-file \S*/var/lib/proxmoxmcp/tokens.json --name netclaw-agent ")
        clusters = self.sys_path("/etc/proxmoxmcp/clusters.json")
        os.chmod(clusters, 0o600)
        self.assertIn("/etc/proxmoxmcp/secrets/lab.token", clusters.read_text())
        secret = self.sys_path("/etc/proxmoxmcp/secrets/lab.token")
        os.chmod(secret, 0o600)
        self.assertEqual(secret.read_text().strip(), "s3cr3t-value")
        self.assertNotIn("s3cr3t-value", self.sudo_log())
        root = self.proxmox_root()
        for gone in ("tokens.json", "changeset-state.json", "clusters.json", "secrets"):
            self.assertFalse((root / gone).exists(), gone)
        self.assertEqual(self.units(), [])
        env = (self.runtime / ".env").read_text()
        self.assertRegex(env, r'(?m)^PROXMOX_TOKEN_SECRET=("")?$')
        self.assertRegex(env, r"(?m)^PROXMOX_MCP_TOKEN=\S+")

    def test_drop_in_carries_loopback_flags_and_no_lab_or_protectedtag(self):
        self.migrate()
        dropin = self.sys_path(f"/etc/systemd/system/{UNIT}.d/netclaw.conf").read_text()
        for wanted in ("ExecStart=\n", "--host 127.0.0.1", "--port 30031", "--tokens-file /var/lib/proxmoxmcp/tokens.json",
                       "--state-file /var/lib/proxmoxmcp/changeset-state.json", "--clusters-file /etc/proxmoxmcp/clusters.json"):
            self.assertIn(wanted, dropin)
        for forbidden in ("--lab-mode", "--protectedtag", "--allow-direct-commit", "--allowed-host"):
            self.assertNotIn(forbidden, dropin)

    def test_agent_token_in_two_person_has_the_lifecycle_tools_and_no_approve_tool(self):
        self.migrate(PROXMOX_AGENT_GUESTS="tag:disposable")
        scopes = [line for line in self.server_log().splitlines() if "set-scopes" in line][-1]
        self.assertIn("plan_proxmox_destroy", scopes)
        self.assertIn("apply_ha_rule_change", scopes)
        self.assertIn("read,low,destructive", scopes)
        self.assertIn("tag:disposable", scopes)
        self.assertNotIn("approve_", scopes)
        self.assertIn("/var/lib/proxmoxmcp/tokens.json", scopes)

    def test_commands_act_on_the_system_form(self):
        self.migrate()
        for verb in ("restart", "stop", "start"):
            self.run_script(verb)
            self.assertIn(f"systemctl {verb} {UNIT}", self.sudo_log())
        self.assertNotIn("--user restart", self.systemctl_log())
        self.assertIn("rust-proxmoxmcp 1.1.2", self.run_script("status"))
        self.run_script("remove")
        self.assertFalse(self.sys_path(f"/etc/systemd/system/{UNIT}").exists())
        self.assertFalse(self.sys_path("/usr/local/bin/rust-proxmoxmcp").exists())
        self.assertTrue(self.sys_path("/var/lib/proxmoxmcp").exists())
        self.run_script("remove", "--purge")
        self.assertFalse(self.sys_path("/var/lib/proxmoxmcp").exists())

    def test_lab_configure_is_refused_while_the_system_form_is_installed(self):
        self.migrate()
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_TOKEN_SECRET="s3cr3t-value")
        self.assertIn("migrate-user", self.run_script("configure", code=2))

    def test_diagnose_two_person_names_each_separation_failure(self):
        self.migrate()
        self.fake_system_store()
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        show = self.logs / "show.txt"
        base = ("LoadState=loaded\nActiveState=active\nUser=proxmoxmcp\nMainPID=1\n"
                "FragmentPath=/etc/systemd/system/rust-proxmoxmcp.service\nExecStart={ argv[]=/usr/local/bin/rust-proxmoxmcp --host 127.0.0.1 }\n")
        for text, needle in ((base.replace("User=proxmoxmcp", "User=operator"), "user"),
                             (base.replace("/etc/systemd/system", "/home/x/.config/systemd/user"), "system"),
                             (base.replace("--host 127.0.0.1", "--host 127.0.0.1 --lab-mode"), "--lab-mode"),
                             (base.replace("LoadState=loaded", "LoadState=not-found"), "not loaded")):
            show.write_text(text)
            self.assertIn(needle, self.run_script("diagnose", code=5))
        show.unlink()
        tokens = self.sys_path("/var/lib/proxmoxmcp/tokens.json")
        tokens.chmod(0o600)
        self.assertIn("tokens.json", self.run_script("diagnose", code=5))
        tokens.chmod(0)
        binary = self.sys_path("/usr/local/bin/rust-proxmoxmcp")
        binary.chmod(0o755)
        self.assertIn("binary", self.run_script("diagnose", code=5))
        binary.chmod(0o555)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + "PROXMOX_TOKEN_SECRET=back\n")
        self.assertIn("PROXMOX_TOKEN_SECRET", self.run_script("diagnose", code=5))

    def test_diagnose_fails_when_the_agent_has_passwordless_sudo(self):
        self.migrate()
        self.assertIn("passwordless sudo", self.run_script("diagnose", code=5, FAKE_NOPASSWD="1"))
        self.assertIn("-k -n true", self.sudo_log())
        # A command-scoped grant fails `true` but still reads the secrets.
        self.assertIn("passwordless sudo", self.run_script("diagnose", code=5, FAKE_NOPASSWD_GRANT="/usr/bin/cat"))
        self.assertIn("diagnose ok", self.run_script("diagnose"))

    def test_diagnose_flags_a_running_service_that_disagrees_with_the_direct_commit_setting(self):
        import subprocess, sys
        self.migrate()
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + "PROXMOX_ALLOW_DIRECT_COMMIT=true\n")
        self.run_script("configure")
        show = self.logs / "show.txt"

        def running(*flags):
            process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *flags])
            self.addCleanup(process.kill)
            show.write_text(f"LoadState=loaded\nActiveState=active\nUser=proxmoxmcp\nMainPID={process.pid}\n"
                            "FragmentPath=/etc/systemd/system/rust-proxmoxmcp.service\n"
                            "ExecStart={ argv[]=/usr/local/bin/rust-proxmoxmcp --host 127.0.0.1 --allow-direct-commit }\n")
        running()
        self.assertIn("restart needed", self.run_script("diagnose", code=5))
        running("--allow-direct-commit")
        self.assertIn("diagnose ok", self.run_script("diagnose"))
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text().replace("true", "false"))
        self.assertIn("--allow-direct-commit", self.run_script("diagnose", code=5))

    def test_diagnose_rejects_a_readable_but_unwritable_secret(self):
        self.migrate()
        self.fake_system_store()
        secret = self.sys_path("/etc/proxmoxmcp/secrets/lab.token")
        secret.chmod(0o444)
        self.assertIn("Proxmox API secret", self.run_script("diagnose", code=5))
        secret.chmod(0)
        tokens = self.sys_path("/var/lib/proxmoxmcp/tokens.json")
        tokens.chmod(0o444)
        self.assertIn("token store", self.run_script("diagnose", code=5))

    def test_migrate_system_copies_a_custom_ca_into_etc(self):
        ca = self.tmp / "private-ca.pem"
        ca.write_text("PEM-DATA\n")
        self.migrate(PROXMOX_CA_PATH=str(ca))
        copy = self.sys_path("/etc/proxmoxmcp/ca.pem")
        self.assertEqual(copy.read_text(), "PEM-DATA\n")
        clusters = self.sys_path("/etc/proxmoxmcp/clusters.json")
        clusters.chmod(0o600)
        self.assertIn('"ca_pem_path": "/etc/proxmoxmcp/ca.pem"', clusters.read_text())
        self.assertNotIn(str(ca), clusters.read_text())

    def test_configure_re_renders_the_drop_in_when_the_port_changes(self):
        self.migrate()
        before = self.sudo_log()
        self.run_script("configure")
        self.assertEqual(self.sudo_log().count("daemon-reload"), before.count("daemon-reload"))  # unchanged: no reload
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + "PROXMOX_MCP_PORT=30099\n")
        self.run_script("configure")
        self.assertIn("--port 30099", self.sys_path(f"/etc/systemd/system/{UNIT}.d/netclaw.conf").read_text())
        tail = self.sudo_log()[len(before):]
        self.assertLess(tail.index("daemon-reload"), tail.index(f"systemctl try-restart {UNIT}"))
        self.assertNotIn(f"systemctl restart {UNIT}", tail)  # configure never starts a stopped unit

    def test_direct_commit_flag_and_tools_follow_the_setting_in_the_system_form(self):
        from test_modes import DIRECT
        dropin = self.sys_path(f"/etc/systemd/system/{UNIT}.d/netclaw.conf")
        self.migrate()
        self.assertNotIn("--allow-direct-commit", dropin.read_text())
        before = self.sudo_log()
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + "PROXMOX_ALLOW_DIRECT_COMMIT=true\n")
        self.run_script("configure")
        self.assertIn("--allow-direct-commit", dropin.read_text())
        scopes = [line for line in self.server_log().splitlines() if "set-scopes" in line][-1]
        self.assertEqual(sorted(t for t in scopes.split("--tools ")[1].split()[0].split(",") if t in DIRECT), sorted(DIRECT))
        tail = self.sudo_log()[len(before):]
        self.assertLess(tail.index("daemon-reload"), tail.index(f"systemctl try-restart {UNIT}"))
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text().replace("true", "false"))
        self.run_script("configure")
        self.assertNotIn("--allow-direct-commit", dropin.read_text())
        scopes = [line for line in self.server_log().splitlines() if "set-scopes" in line][-1]
        self.assertEqual([t for t in scopes.split("--tools ")[1].split()[0].split(",") if t in DIRECT], [])

    def test_migrate_user_refuses_two_person_and_a_missing_system_form(self):
        self.write_env(PROXMOX_WRITE_MODE="lab")
        self.assertIn("system", self.run_script("migrate-user", code=2))
        self.migrate()
        self.assertIn("read-only or lab", self.run_script("migrate-user", code=2))

    def test_migrate_user_moves_state_back_and_removes_the_system_form(self):
        self.migrate()
        self.fake_system_store()
        store = self.sys_path("/var/lib/proxmoxmcp/tokens.json")
        store.chmod(0o600)  # the operator minted an approver while in two-person
        store.write_text('{"version":1,"tokens":[{"name":"netclaw-agent","actor_type":"agent"},{"name":"approver-op","actor_type":"human"}]}')
        store.chmod(0)
        self.write_env(PROXMOX_WRITE_MODE="lab", PROXMOX_TOKEN_SECRET="s3cr3t-value")
        self.assertIn("approver-op", self.run_script("migrate-user"))
        self.assertNotIn("approver-op", (self.proxmox_root() / "tokens.json").read_text())
        log = self.sudo_log()
        self.assertIn(f"systemctl stop {UNIT}", log)
        self.assertIn(f"systemctl disable {UNIT}", log)
        root = self.proxmox_root()
        self.assertIn("netclaw-agent", (root / "tokens.json").read_text())
        self.assertIn("marker", (root / "changeset-state.json").read_text())
        self.assertEqual(self.mode(root / "tokens.json"), 0o600)
        self.assertEqual((root / "secrets" / "lab.token").read_text().strip(), "s3cr3t-value")
        self.assertIn("--lab-mode", self.units()[0].read_text())
        self.assertFalse(self.sys_path(f"/etc/systemd/system/{UNIT}").exists())
        self.assertFalse(self.sys_path("/etc/proxmoxmcp").exists())
        self.assertFalse(self.sys_path("/var/lib/proxmoxmcp").exists())


if __name__ == "__main__":
    unittest.main()
