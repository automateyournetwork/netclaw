"""Per-subject dispatch, original-nonce recovery and bounded native work."""

import concurrent.futures
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from uuid import uuid4

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "scripts/workspace-runtime")
)
from diagnostics import COMMANDS, Diagnostics
from sandbox import Sandbox, completed_text
from worker import Refusal, Worker


class ControlledSandbox:
    def __init__(self, *args):
        self.started = threading.Event()
        self.release = threading.Event()
        self.attempts = 0

    def check(self):
        pass

    def run(self, request, admit, observe, confirm=lambda: None):
        if request["kind"] == "probe":
            return "confined"
        self.attempts += 1
        if not admit():
            raise RuntimeError("already_sent")
        self.started.set()
        self.release.wait(2)
        confirm("private result")
        return "private result"


class WorkerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name).resolve()
        for file in ["canary", "key"]:
            (home / file).touch(mode=0o600)
        self.cfg = {
            "stateDir": str(home),
            "subject": "first",
            "kind": "openclaw",
            "location": "on-prem",
            "authority": "test",
            "privateCanary": str(home / "canary"),
            "keyFile": str(home / "key"),
        }
        mock = patch("worker.Sandbox", ControlledSandbox)
        mock.start()
        self.addCleanup(mock.stop)
        self.worker = self.make_worker()
        self.data = {
            "nonce": str(uuid4()),
            "id": str(uuid4()),
            "parent": str(uuid4()),
            "kind": "message",
            "content": "test",
            "history": [],
            "files": [],
        }

    def make_worker(self):
        worker = Worker(self.cfg)
        self.addCleanup(worker.db.close)
        self.addCleanup(worker.pool.shutdown)
        self.addCleanup(worker.sandbox.release.set)
        return worker

    def test_duplicate_claim_concurrent_retries(self):
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda _: self.worker.call("dispatch", self.data), range(4)))
        self.assertTrue(self.worker.sandbox.started.wait(1))
        self.assertEqual(self.worker.sandbox.attempts, 1)
        with self.assertRaises(Refusal) as cause:
            self.worker.call("dispatch", {**self.data, "content": "different"})
        self.assertEqual(cause.exception.code, 409)
        self.worker.sandbox.release.set()
        self.worker.pool.shutdown()
        self.assertEqual(
            self.worker.call("dispatch", self.data),
            {"state": "completed", "content": "private result"},
        )

    def test_original_sent_cancel_and_restart(self):
        self.worker.call("dispatch", self.data)
        self.assertTrue(self.worker.sandbox.started.wait(1))
        original = {k: self.data[k] for k in ("nonce", "id")}
        self.assertEqual(self.worker.call("cancel", original)["state"], "unknown")
        self.worker.sandbox.release.set()
        self.worker.pool.shutdown()
        reopened = self.make_worker()
        self.assertEqual(reopened.call("dispatch", self.data)["state"], "unknown")
        self.assertEqual(reopened.sandbox.attempts, 0)
        with self.assertRaises(Refusal) as e:
            reopened.call("status", {**original, "id": str(uuid4())})
        self.assertEqual(e.exception.code, 404)

    def test_wrong_binding_or_duplicate_attachment(self):
        self.cfg["subject"] = "another"
        with self.assertRaisesRegex(ValueError, "binding_changed"):
            self.make_worker()
        with self.assertRaises(Refusal):
            self.worker.call(
                "dispatch",
                {
                    **self.data,
                    "files": [
                        {"name": "a", "content": "one"},
                        {"name": "a", "content": "two"},
                    ],
                },
            )

    def test_provider_must_finish_without_tools(self):
        self.assertFalse(
            completed_text(
                b'{"choices":[{"delta":{"tool_calls":[{}]},"finish_reason":"stop"}]}',
                "application/json",
            )
        )
        self.assertFalse(completed_text(b'data: {"choices":[]}\n', "text/event-stream"))
        self.assertTrue(
            completed_text(
                b'{"choices":[{"message":{"content":"answer"},"finish_reason":"stop"}]}',
                "application/json",
            )
        )
        self.assertEqual(COMMANDS, {"show version", "show interfaces status"})
        with self.assertRaises(ValueError):
            Diagnostics({"user": "unbound"})

    def test_native_error_after_provider_response_keeps_original_unknown(self):
        def unconfirmed(_data, admit, _observe, confirm):
            self.assertTrue(admit())
            confirm("actual model text")
            return "native recovery reported an error"

        self.worker.sandbox.run = unconfirmed
        self.worker.call("dispatch", self.data)
        self.worker.pool.shutdown()
        self.assertEqual(
            self.worker.call("dispatch", self.data),
            {"state": "unknown", "content": ""},
        )

    def test_empty_terminal_output_completes(self):
        self.worker.sandbox.run = lambda *_: ""
        request = {**self.data, "kind": "terminal", "content": "ls"}
        self.worker.call("dispatch", request)
        self.worker.pool.shutdown()
        self.assertEqual(
            self.worker.call("dispatch", request),
            {"state": "completed", "content": ""},
        )

    def test_invalid_provider_deadline_rejected_before_runtime_launch(self):
        for value in (0, 181, True, "180"):
            with (
                self.subTest(value=value),
                self.assertRaisesRegex(ValueError, "invalid_provider_timeout"),
            ):
                Sandbox({"providerTimeoutSeconds": value}, [])

    def test_invalid_provider_endpoint_rejected_before_admission(self):
        for url in (
            "http://example.invalid/v1/chat/completions",
            "https://example.invalid",
        ):
            with (
                self.subTest(url=url),
                self.assertRaisesRegex(ValueError, "invalid_provider_endpoint"),
            ):
                Sandbox({"providerUrl": url}, [])
