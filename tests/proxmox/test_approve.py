"""Tests for scripts/integrations/proxmox_approve.py against the stand-in MCP server (spec 286, US3). Skipped until the helper exists."""
import fcntl
import os
import pty
import signal
import subprocess
import sys
import termios
import time
import unittest

from common import ROOT, Case, ScriptCase, start_mcp_server, start_redirect_server

APPROVE = ROOT / "scripts" / "integrations" / "proxmox_approve.py"
TOKEN = "approver-secret-0123"
CSID = "cs-42"
GUEST = ["guest", "lab", "101", CSID]
FIREWALL = ["firewall", "lab", CSID, "--scope", "guest", "--object", "rules", "--node", "pve1", "--vmid", "101", "--name", "web"]
HA = ["ha", "lab", CSID, "--rule", "keep-apart"]
KINDS = {  # kind -> (argv, get tool, approve tool, expected arguments)
    "guest": (GUEST, "get_proxmox_change_set", "approve_proxmox_change_set", {"cluster": "lab", "vmid": 101, "change_set_id": CSID}),
    "firewall": (FIREWALL, "get_firewall_change_set", "approve_firewall_change",
                 {"cluster": "lab", "change_set_id": CSID, "scope": "guest", "object": "rules", "node": "pve1", "vmid": 101, "name": "web"}),
    "ha": (HA, "get_ha_rule_change_set", "approve_ha_rule_change", {"cluster": "lab", "change_set_id": CSID, "rule": "keep-apart"}),
}


def record(**over):
    return {"change_set_id": CSID, "state": "Planned", "expected_digest": "d1g3st", "preview": "destroy guest 101", **over}


@unittest.skipUnless(APPROVE.exists(), "scripts/integrations/proxmox_approve.py not created yet")
class ApproveTest(Case):
    def setUp(self):
        super().setUp()
        self.server = start_mcp_server(token=TOKEN, tools=[], change_sets={CSID: record()})
        self.addCleanup(self.server.shutdown)

    def run_helper(self, args, stdin=None, confirm=f"approve {CSID}\n", url=None, extra=(), wait=True):
        """Run the helper with the token on stdin. `confirm` is typed on a pty that is its controlling terminal; None means no terminal."""
        argv = [sys.executable, "-I", str(APPROVE), "--url", url or self.server.url, "--token-stdin", *extra, *args]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "PROXMOX_MCP_TOKEN": "agent-secret"}
        stdin = f"{TOKEN}\n" if stdin is None else stdin
        master = slave = None
        kwargs = {"start_new_session": True}  # no controlling terminal unless a pty is attached below
        if confirm is not None:
            master, slave = pty.openpty()
            self.addCleanup(os.close, master)
            kwargs = {"preexec_fn": lambda: (os.setsid(), fcntl.ioctl(slave, termios.TIOCSCTTY, 0))}
            os.write(master, confirm.encode())
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env, cwd=self.tmp, **kwargs)
        if slave is not None:
            os.close(slave)
        if not wait:
            proc.stdin.write(stdin)
            proc.stdin.flush()
            return proc
        out, err = proc.communicate(stdin, timeout=30)
        return subprocess.CompletedProcess(argv, proc.returncode, out, err)

    def tool_calls(self):
        return self.server.calls

    def test_each_kind_calls_the_right_tools_with_the_right_arguments(self):
        for kind, (argv, getter, approver, arguments) in KINDS.items():
            with self.subTest(kind=kind):
                self.server.calls.clear()
                self.server.change_sets[CSID] = record()
                done = self.run_helper(argv)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assertEqual(self.tool_calls(), [(getter, arguments), (approver, arguments)])
                self.assertIn(CSID, done.stdout)
                self.assertIn("Approved", done.stdout)

    def test_session_handshake_and_operator_token_only(self):
        self.run_helper(GUEST)
        methods = [r["method"] for r in self.server.requests]
        self.assertEqual(methods[:2], ["initialize", "notifications/initialized"])
        self.assertEqual({r["auth"] for r in self.server.requests}, {f"Bearer {TOKEN}"})

    def test_preview_is_verbatim_with_escapes_neutralised(self):
        self.server.change_sets[CSID] = record(preview="line one\n\x1b[2Jscreen\x07bell\x9b31m\ttab\nline three")
        done = self.run_helper(GUEST)
        self.assertNotIn("\x1b", done.stdout)
        self.assertNotIn("\x07", done.stdout)
        for text in ("line one\n", "\\x1b[2Jscreen\\x07bell\\x9b31m\ttab\nline three", "d1g3st"):
            self.assertIn(text, done.stdout)

    def test_wrong_confirmation_does_not_approve(self):
        for answer in ("", "yes", "approve", f"approve {CSID}x", f"APPROVE {CSID}"):
            with self.subTest(answer=answer):
                self.server.calls.clear()
                done = self.run_helper(GUEST, confirm=f"{answer}\n")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertEqual([n for n, _ in self.tool_calls() if n.startswith("approve")], [])

    def test_state_not_awaiting_or_no_preview_exits_3_without_approving(self):
        for state, preview in (("Approved", "p"), ("Applied", "p"), ("Expired", "p"), ("Planned", "")):
            with self.subTest(state=state, preview=preview):
                self.server.calls.clear()
                self.server.change_sets[CSID] = record(state=state, preview=preview)
                done = self.run_helper(GUEST)
                self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
                self.assertEqual([n for n, _ in self.tool_calls() if n.startswith("approve")], [])

    def test_unknown_change_set_exits_3(self):
        self.assertEqual(self.run_helper(["guest", "lab", "101", "nope"]).returncode, 3)

    def test_server_refusal_exits_5_and_is_not_retried(self):
        self.server.change_sets[CSID] = record(approve_error="self-approval refused: the planner cannot approve their own change set")
        done = self.run_helper(GUEST)
        self.assertEqual(done.returncode, 5, done.stdout + done.stderr)
        self.assertIn("self-approval refused", done.stdout + done.stderr)
        self.assertEqual(len([n for n, _ in self.tool_calls() if n.startswith("approve")]), 1)

    def test_rejected_token_exits_5(self):
        self.assertEqual(self.run_helper(GUEST, stdin="wrong-token\n").returncode, 5)

    def test_token_never_in_output_or_files(self):
        for confirm in (f"approve {CSID}\n", "no\n"):
            done = self.run_helper(GUEST, confirm=confirm)
            self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertEqual([p for p in self.tmp.rglob("*") if p.is_file() and TOKEN in p.read_text(errors="ignore")], [])

    def test_token_is_not_accepted_as_an_argument(self):
        done = self.run_helper(GUEST, extra=["--token", TOKEN])
        self.assertEqual(done.returncode, 2)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)

    def test_non_loopback_url_refused_before_any_connection(self):
        for url in ("http://192.0.2.10:30031/mcp", "http://pve.example.org/mcp", "https://pve.example.org/mcp"):
            with self.subTest(url=url):
                done = self.run_helper(GUEST, url=url)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("loopback", done.stderr)

    def test_remote_needs_allow_remote_and_https(self):
        done = self.run_helper(GUEST, url="http://192.0.2.10/mcp", extra=["--allow-remote"])
        self.assertEqual(done.returncode, 2)
        self.assertIn("https", done.stderr)

    def test_unreachable_server_exits_2(self):
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(self.run_helper(GUEST).returncode, 2)

    def test_confirmation_is_never_read_from_stdin(self):
        done = self.run_helper(GUEST, stdin=f"{TOKEN}\napprove {CSID}\n", confirm="no\n")
        self.assertEqual(done.returncode, 1)
        self.assertEqual([n for n, _ in self.tool_calls() if n.startswith("approve")], [])

    def test_no_terminal_refuses_before_connecting(self):
        done = self.run_helper(GUEST, stdin=f"{TOKEN}\napprove {CSID}\n", confirm=None)
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertIn("person at a terminal", done.stderr)
        self.assertEqual(self.server.requests, [])

    def test_reply_that_does_not_prove_approval_exits_4_without_retry(self):
        for reply in ("not json", '{"state": "Planned"}', "{}"):
            with self.subTest(reply=reply):
                self.server.calls.clear()
                self.server.change_sets[CSID] = record(approve_reply=reply)
                done = self.run_helper(GUEST)
                self.assertEqual(done.returncode, 4, done.stdout + done.stderr)
                self.assertIn("OUTCOME UNKNOWN", done.stderr)
                self.assertNotIn("receipt", done.stdout)
                self.assertEqual(len([n for n, _ in self.tool_calls() if n.startswith("approve")]), 1)

    def test_interrupt_after_the_approve_was_sent_is_outcome_unknown(self):
        self.server.change_sets[CSID] = record(approve_delay=5)
        proc = self.run_helper(GUEST, wait=False)
        deadline = time.time() + 15
        while time.time() < deadline and not any(n.startswith("approve") for n, _ in self.tool_calls()):
            time.sleep(0.05)
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 4, out + err)
        self.assertIn("OUTCOME UNKNOWN", err)
        self.assertNotIn("nothing was approved", err)

    def test_redirect_is_refused_and_never_carries_the_bearer(self):
        target = start_mcp_server(token=TOKEN, tools=[], change_sets={CSID: record()})
        redirect = start_redirect_server(target.url)
        for server in (target, redirect):
            self.addCleanup(server.shutdown)
        done = self.run_helper(GUEST, url=redirect.url)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertEqual(target.requests, [])
        self.assertEqual(len(redirect.requests), 1)

    def test_empty_token_exits_2(self):
        self.assertEqual(self.run_helper(GUEST, stdin="\n").returncode, 2)


if __name__ == "__main__":
    unittest.main()


class EnableRedirectTest(ScriptCase):
    def test_diagnose_live_fails_closed_on_a_redirect(self):
        self.write_env()
        self.run_script("configure")
        self.fake_tokens_file()
        target = start_mcp_server(token="pmcp_fake_agent_token_0123456789", tools=["get_vms"])
        redirect = start_redirect_server(target.url)
        for server in (target, redirect):
            self.addCleanup(server.shutdown)
        (self.runtime / ".env").write_text((self.runtime / ".env").read_text() + f"PROXMOX_MCP_PORT={redirect.server_address[1]}\n")
        self.assertIn("HALT", self.run_script("diagnose", "--live", code=5))
        self.assertEqual(target.requests, [])
