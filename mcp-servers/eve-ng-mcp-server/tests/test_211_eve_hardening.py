#!/usr/bin/env python3
"""Spec 211 security-audit regressions for the EVE-NG MCP server. No EVE host.

F-012 nonexistent numeric node never dials a guessed console port (live listener).
F-028 a crafted .unl lab id cannot steer the runtime-dir delete.
F-040 recv_until aborts at its byte cap against a live streaming socket.
F-074 eve_list_labs surfaces auth failures instead of "Found 0 labs".
F-075 eve_stop_node is not verified when polling never observed the node.

Run: python3 mcp-servers/eve-ng-mcp-server/tests/test_211_eve_hardening.py
"""

from __future__ import annotations

import json
import os
import re
import socket
import sys
import tempfile
import threading
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

SERVER_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVER_DIR))

_TMP = tempfile.TemporaryDirectory()
os.environ["EVE_LAB_ROOT"] = str(Path(_TMP.name) / "labs")

# The tool modules register on a FastMCP 4 instance; a stand-in keeps this test
# free of that runtime so it runs under any interpreter with httpx + dotenv.
_stub = types.ModuleType("mcp_init")
_stub.mcp = types.SimpleNamespace(tool=lambda *a, **k: (lambda fn: fn))
_stub._task_tool = lambda fn: fn
sys.modules["mcp_init"] = _stub

import eve_client  # noqa: E402
import eve_console  # noqa: E402
import tools_config  # noqa: E402
import tools_console_exec  # noqa: E402
import tools_lab  # noqa: E402
import tools_node  # noqa: E402

# Responses are asserted as JSON; bypass the optional GCF encoder.
eve_client._serialize_payload = lambda payload: json.dumps(payload, default=str)


def _resp(status: int, body) -> httpx.Response:
    return httpx.Response(status, content=json.dumps(body).encode(),
                          request=httpx.Request("GET", "http://eve.invalid/"))


class FakeClient:
    base_url = "http://eve.invalid"

    def __init__(self, routes):
        self.routes = routes
        self.paths: list[str] = []

    def get(self, path, **_):
        self.paths.append(path)
        for prefix, handler in self.routes:
            if path.startswith(prefix):
                return handler(path) if callable(handler) else handler
        return _resp(404, {"status": "fail", "message": "not found"})

    def invalidate_cache(self):
        pass


class ConsolePortTests(unittest.TestCase):  # F-012
    def test_nonexistent_numeric_node_never_dials(self):
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(0.5)
        port = listener.getsockname()[1]
        node_id = str(port - 32768)  # the id whose guessed port is our listener
        client = FakeClient([(f"/api/labs/demo.unl/nodes/{node_id}",
                              _resp(404, {"status": "fail", "message": "Node not found"}))])
        with patch.object(tools_console_exec, "get_client", return_value=client), \
             patch.object(tools_console_exec, "EVE_CONSOLE_HOST", "127.0.0.1"):
            out = json.loads(tools_console_exec.eve_exec_ios("/demo.unl", node_id, ["show version"]))
        dialled = True
        try:
            listener.accept()[0].close()
        except socket.timeout:
            dialled = False
        listener.close()
        self.assertFalse(out.get("success", True), out)
        self.assertEqual(out.get("error_code"), "EVE_NOT_FOUND", out)
        self.assertFalse(dialled, "a guessed console port was dialled for a nonexistent node")

    def test_existing_node_without_port_uses_formula(self):
        client = FakeClient([("/api/labs/demo.unl/nodes/3",
                              _resp(200, {"status": "success", "data": {"name": "R3", "console": "telnet"}})),
                             ("/api/status", _resp(200, {"status": "success", "data": {"version": "6.2.0-4"}}))])
        self.assertEqual(eve_client.get_console_port(client, "/demo.unl", "3"), 32771)
        with self.assertRaises(eve_client.EVEError):
            eve_client.get_console_port(client, "/demo.unl", "../3")


class RuntimeResetTests(unittest.TestCase):  # F-028
    def setUp(self):
        base = Path(_TMP.name)
        self.labs = base / "labs"
        self.runtime = base / "runtime"
        self.labs.mkdir(exist_ok=True)
        self.runtime.mkdir(exist_ok=True)
        self.victim = self.runtime / "0" / "1"   # what id='../0' would reach
        self.victim.mkdir(parents=True, exist_ok=True)
        (self.victim / "keep").write_text("other lab state")

    def _lab(self, lab_id):
        (self.labs / "crafted.unl").write_text(f'<lab id="{lab_id}" name="x"><topology/></lab>')

    def test_traversal_lab_id_refused(self):
        for bad in ("../0", "0", "a/b", "..", "not-a-uuid"):
            self._lab(bad)
            with patch.dict(os.environ, {"EVE_RUNTIME_ROOT": str(self.runtime)}):
                with self.assertRaises(eve_client.EVEError, msg=bad):
                    tools_config._reset_node_runtime_dir("/crafted.unl", "1")
            self.assertTrue((self.victim / "keep").exists(), bad)

    def test_uuid_lab_id_still_resets_its_own_dir(self):
        uuid = "0f2b6a1e-1234-4abc-9def-0123456789ab"
        self._lab(uuid)
        own = self.runtime / uuid / "1"
        own.mkdir(parents=True, exist_ok=True)
        with patch.dict(os.environ, {"EVE_RUNTIME_ROOT": str(self.runtime)}):
            result = tools_config._reset_node_runtime_dir("/crafted.unl", "1")
        self.assertTrue(result["runtime_reset"])
        self.assertFalse(own.exists())
        self.assertTrue((self.victim / "keep").exists())


class RecvCapTests(unittest.TestCase):  # F-040
    def test_streaming_console_aborts_at_cap(self):
        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        stop = threading.Event()

        def stream():
            conn, _ = server.accept()
            try:
                while not stop.is_set():
                    conn.sendall(b"x" * 65536)
            except OSError:
                pass
            finally:
                conn.close()

        threading.Thread(target=stream, daemon=True).start()
        with patch.object(eve_console, "MAX_RECV_BYTES", 256 * 1024):
            with eve_console.TelnetSession("127.0.0.1", port) as sess:
                with self.assertRaises(eve_client.EVEError) as ctx:
                    sess.recv_until(re.compile(r"NEVER#$"), timeout=10_000)
        stop.set()
        server.close()
        self.assertEqual(ctx.exception.error_code, "EVE_CONSOLE_OVERFLOW")


class ListLabsTests(unittest.TestCase):  # F-074
    def test_auth_failure_is_an_error(self):
        client = FakeClient([("/api/folders", _resp(401, {"status": "fail", "message": "Unauthorized"}))])
        with patch.object(tools_lab, "get_client", return_value=client):
            out = json.loads(tools_lab.eve_list_labs("/"))
        self.assertFalse(out.get("success", True), out)
        self.assertEqual(out.get("error_code"), "EVE_AUTH_FAILED")

    def test_real_listing_still_works(self):
        client = FakeClient([("/api/folders/", _resp(200, {"status": "success", "data": {
            "labs": [{"file": "a.unl"}], "folders": []}}))])
        with patch.object(tools_lab, "get_client", return_value=client):
            labs = eve_client.collect_labs(client, "/")
        self.assertEqual(labs, ["/a.unl"])


class StopVerificationTests(unittest.TestCase):  # F-075
    def _stop(self, polled):
        before = _resp(200, {"status": "success", "data": {"5": {"name": "R5", "status": 2}}})
        calls = {"n": 0}

        def nodes(_path):
            calls["n"] += 1
            return before if calls["n"] == 1 else polled

        client = FakeClient([("/api/labs/demo.unl/nodes/5/stop", _resp(200, {"status": "success"})),
                             ("/api/labs/demo.unl/nodes", nodes)])
        with patch.object(tools_node, "get_client", return_value=client), \
             patch.object(eve_client.time, "sleep", lambda *_: None):
            return json.loads(tools_node.eve_stop_node("/demo.unl", "5"))

    def _verification(self, out):
        return out["data"]["verification"]

    def test_failed_polls_are_not_verified(self):
        v = self._verification(self._stop(_resp(500, {"status": "fail", "message": "boom"})))
        self.assertIs(v["verified"], False)
        self.assertIsNone(v["after_running"])

    def test_node_missing_from_poll_is_not_verified(self):
        v = self._verification(self._stop(_resp(200, {"status": "success", "data": {"9": {"status": 0}}})))
        self.assertIs(v["verified"], False)

    def test_observed_stop_is_verified(self):
        v = self._verification(self._stop(_resp(200, {"status": "success", "data": {"5": {"status": 0}}})))
        self.assertIs(v["verified"], True)


if __name__ == "__main__":
    unittest.main()
