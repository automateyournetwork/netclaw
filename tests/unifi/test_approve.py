"""Tests for scripts/integrations/unifi_approve.py against the stand-in MCP server (spec 305, US3, T027)."""
import fcntl
import os
import pty
import signal
import subprocess
import sys
import json
import termios
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import ROOT, Case, change_set_reply, px, start_unifi_server

APPROVE = ROOT / "scripts" / "integrations" / "unifi_approve.py"
TOKEN = "approver-secret-0123"
CSID = "cs-42"
DIGEST = "sha256:" + "ab" * 32
ARGS = {"controller": "lab", "change_set_id": CSID}
FUTURE = int(time.time()) + 3600


def record(**over):
    return {**change_set_reply(CSID, state="planned", plan_digest=DIGEST, expires_at_unix=FUTURE),
            "controller": "lab", "preview": '{"atomicity": {"atomic_apply": false}}', **over}


class _BrokenApprove(BaseHTTPRequestHandler):
    """Answers the handshake and the preview normally, then breaks the approve reply the way `server.mode` says."""

    def log_message(self, *args):
        pass

    def _send(self, body, length=None):
        raw = ("event: message\ndata: " + json.dumps(body) + "\n\n").encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("mcp-session-id", "sess-1")
        self.send_header("Content-Length", str(length or len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        name = (msg.get("params") or {}).get("name", "")
        if msg.get("method") == "initialize":
            return self._send({"jsonrpc": "2.0", "id": msg["id"], "result": {"serverInfo": {"version": "0.9.1"}}})
        if "id" not in msg:
            return self._send({})
        if name == "unifi_get_change_set":
            return self._send({"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": json.dumps(record())}]}})
        self.server.approvals += 1
        if self.server.mode == "null":
            return self._send({"jsonrpc": "2.0", "id": msg["id"], "result": None})
        if self.server.mode == "null-error":
            return self._send({"jsonrpc": "2.0", "id": msg["id"], "error": None})
        self._send({"jsonrpc": "2.0", "id": msg["id"], "result": {"content": []}}, length=4096)  # promise more than is sent, then close
        self.close_connection = True


@unittest.skipUnless(APPROVE.exists(), "scripts/integrations/unifi_approve.py not created yet")
class ApproveTest(Case):
    def setUp(self):
        super().setUp()
        self.server = start_unifi_server(token=TOKEN, mode="lab", change_sets=[record()])
        self.addCleanup(self.server.shutdown)

    def run_helper(self, stdin=None, confirm=f"approve {CSID}\n", url=None, extra=(), wait=True, args=("lab", CSID)):
        """Run the helper with the token on stdin; `confirm` is typed on a pty that is its controlling terminal (None: no terminal)."""
        argv = [sys.executable, "-I", str(APPROVE), "--url", url or self.server.url, "--token-stdin", *extra, *args]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.home), "UNIFI_MCP_TOKEN": "agent-secret"}
        stdin = f"{TOKEN}\n" if stdin is None else stdin
        master = slave = None
        kwargs = {"start_new_session": True}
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

    def approvals(self):
        return [call for call in self.server.calls if call[0] == "unifi_approve_change_set"]

    def test_tool_pair_arguments_and_digest(self):
        done = self.run_helper()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.server.calls, [("unifi_get_change_set", ARGS),
                                             ("unifi_approve_change_set", {**ARGS, "expected_digest": DIGEST})])
        self.assertIn(DIGEST, done.stdout)
        self.assertIn(CSID, done.stdout)
        self.assertIn("approved", done.stdout.lower())

    def test_session_handshake_and_operator_token_only(self):
        self.run_helper()
        self.assertEqual([r["method"] for r in self.server.requests][:2], ["initialize", "notifications/initialized"])
        self.assertEqual({r["auth"] for r in self.server.requests}, {f"Bearer {TOKEN}"})

    def test_preview_is_verbatim_with_escapes_neutralised(self):
        self.server.change_sets[CSID] = record(preview="line one\n\x1b[2Jscreen\x07bell\x9b31m\ttab\nline three")
        done = self.run_helper()
        self.assertNotIn("\x1b", done.stdout)
        self.assertNotIn("\x07", done.stdout)
        self.assertIn("line one\n\\x1b[2Jscreen\\x07bell\\x9b31m\ttab\nline three", done.stdout)

    def test_wrong_confirmation_does_not_approve(self):
        for answer in ("", "yes", "approve", f"approve {CSID}x", f"APPROVE {CSID}"):
            with self.subTest(answer=answer):
                self.server.calls.clear()
                done = self.run_helper(confirm=f"{answer}\n")
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertEqual(self.approvals(), [])

    def test_state_expiry_or_missing_preview_exits_3_without_approving(self):
        for over in ({"state": "approved"}, {"state": "applied"}, {"state": "expired"}, {"preview": ""},
                     {"expires_at_unix": int(time.time()) - 10}):
            with self.subTest(over=over):
                self.server.calls.clear()
                self.server.change_sets[CSID] = record(**over)
                done = self.run_helper()
                self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
                self.assertEqual(self.approvals(), [])

    def test_unknown_change_set_exits_3(self):
        self.assertEqual(self.run_helper(args=("lab", "nope")).returncode, 3)

    def test_server_refusal_exits_5_and_is_not_retried(self):
        self.server.change_sets[CSID] = record(approve_error="plan digest mismatch: the change set moved on")
        done = self.run_helper()
        self.assertEqual(done.returncode, 5, done.stdout + done.stderr)
        self.assertIn("digest mismatch", done.stdout + done.stderr)
        self.assertEqual(len(self.approvals()), 1)

    def test_rejected_token_exits_5(self):
        self.assertEqual(self.run_helper(stdin="wrong-token\n").returncode, 5)

    def test_token_never_in_argv_output_or_files(self):
        for confirm in (f"approve {CSID}\n", "no\n"):
            done = self.run_helper(confirm=confirm)
            self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertNotIn(TOKEN, " ".join(done.args))
        self.assertEqual([p for p in self.tmp.rglob("*") if p.is_file() and TOKEN in p.read_text(errors="ignore")], [])

    def test_token_is_not_accepted_as_an_argument(self):
        done = self.run_helper(extra=["--token", TOKEN])
        self.assertEqual(done.returncode, 2)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)

    def test_non_loopback_url_refused_before_any_connection(self):
        for url in ("http://192.0.2.10:30033/mcp", "https://unifi.example.org/mcp"):
            with self.subTest(url=url):
                done = self.run_helper(url=url)
                self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
                self.assertIn("loopback", done.stderr)

    def test_remote_needs_https(self):
        done = self.run_helper(url="http://192.0.2.10/mcp", extra=["--allow-remote"])
        self.assertEqual(done.returncode, 2)
        self.assertIn("https", done.stderr)

    def test_unreachable_server_exits_2(self):
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(self.run_helper().returncode, 2)

    def test_confirmation_is_never_read_from_stdin(self):
        done = self.run_helper(stdin=f"{TOKEN}\napprove {CSID}\n", confirm="no\n")
        self.assertEqual(done.returncode, 1)
        self.assertEqual(self.approvals(), [])

    def test_no_terminal_refuses_before_connecting(self):
        done = self.run_helper(stdin=f"{TOKEN}\napprove {CSID}\n", confirm=None)
        self.assertEqual(done.returncode, 3, done.stdout + done.stderr)
        self.assertEqual(self.server.requests, [])

    def test_reply_that_does_not_prove_approval_exits_4_without_retry(self):
        for reply in ("not json", '{"state": "planned"}', "{}"):
            with self.subTest(reply=reply):
                self.server.calls.clear()
                self.server.change_sets[CSID] = record(approve_reply=reply)
                done = self.run_helper()
                self.assertEqual(done.returncode, 4, done.stdout + done.stderr)
                self.assertIn("OUTCOME UNKNOWN", done.stderr)
                self.assertEqual(len(self.approvals()), 1)

    def test_malformed_or_truncated_approve_reply_is_outcome_unknown(self):
        for mode in ("null", "null-error", "truncated"):
            with self.subTest(mode=mode):
                broken = ThreadingHTTPServer(("127.0.0.1", 0), _BrokenApprove)
                broken.mode, broken.approvals = mode, 0
                threading.Thread(target=broken.serve_forever, daemon=True).start()
                self.addCleanup(broken.shutdown)
                done = self.run_helper(url=f"http://127.0.0.1:{broken.server_port}/mcp")
                self.assertEqual(done.returncode, 4, done.stdout + done.stderr)
                self.assertIn("OUTCOME UNKNOWN", done.stderr)
                self.assertNotIn("Traceback", done.stderr)
                self.assertEqual(broken.approvals, 1)

    def test_interrupt_after_the_approve_was_sent_is_outcome_unknown(self):
        self.server.change_sets[CSID] = record(approve_delay=5)
        proc = self.run_helper(wait=False)
        deadline = time.time() + 15
        while time.time() < deadline and not self.approvals():
            time.sleep(0.05)
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 4, out + err)
        self.assertIn("OUTCOME UNKNOWN", err)

    def test_redirect_is_refused_and_never_carries_the_bearer(self):
        target = start_unifi_server(token=TOKEN, mode="lab", change_sets=[record()])
        redirect = px.start_redirect_server(target.url)
        for server in (target, redirect):
            self.addCleanup(server.shutdown)
        done = self.run_helper(url=redirect.url)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertEqual(target.requests, [])

    def test_empty_token_exits_2(self):
        self.assertEqual(self.run_helper(stdin="\n").returncode, 2)

    def test_default_url_uses_unifi_mcp_port(self):
        spec = __import__("importlib.util").util.spec_from_file_location("unifi_approve", APPROVE)
        module = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(module)
        os.environ.pop("UNIFI_MCP_PORT", None)
        self.assertEqual(module.parse(["lab", CSID]).url, "http://127.0.0.1:30033/mcp")
        os.environ["UNIFI_MCP_PORT"] = "31000"
        self.addCleanup(os.environ.pop, "UNIFI_MCP_PORT", None)
        self.assertEqual(module.parse(["lab", CSID]).url, "http://127.0.0.1:31000/mcp")


if __name__ == "__main__":
    unittest.main()
