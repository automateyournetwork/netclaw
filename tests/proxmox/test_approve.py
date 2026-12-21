"""Tests for scripts/proxmox_approve.py against the stand-in MCP server (spec 286, US3). Skipped until the helper exists."""
import subprocess
import sys
import unittest

from common import ROOT, Case, start_mcp_server

APPROVE = ROOT / "scripts" / "proxmox_approve.py"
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


@unittest.skipUnless(APPROVE.exists(), "scripts/proxmox_approve.py not created yet")
class ApproveTest(Case):
    def setUp(self):
        super().setUp()
        self.server = start_mcp_server(token=TOKEN, tools=[], change_sets={CSID: record()})
        self.addCleanup(self.server.shutdown)

    def run_helper(self, args, stdin=f"{TOKEN}\napprove {CSID}\n", url=None, extra=()):
        argv = [sys.executable, "-I", str(APPROVE), "--url", url or self.server.url, "--token-stdin", *extra, *args]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "PROXMOX_MCP_TOKEN": "agent-secret"}
        return subprocess.run(argv, input=stdin, capture_output=True, text=True, env=env, cwd=self.tmp, timeout=30)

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
                done = self.run_helper(GUEST, stdin=f"{TOKEN}\n{answer}\n")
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
        self.assertEqual(self.run_helper(GUEST, stdin=f"wrong-token\napprove {CSID}\n").returncode, 5)

    def test_token_never_in_output_or_files(self):
        for stdin in (f"{TOKEN}\napprove {CSID}\n", f"{TOKEN}\nno\n"):
            done = self.run_helper(GUEST, stdin=stdin)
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

    def test_empty_token_exits_2(self):
        self.assertEqual(self.run_helper(GUEST, stdin="\n").returncode, 2)


if __name__ == "__main__":
    unittest.main()
