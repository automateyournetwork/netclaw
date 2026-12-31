#!/usr/bin/env python3
"""Read-only mode and path checks. No EVE host. Needs the server's own requirements.

Run: python3 mcp-servers/eve-ng-mcp-server/tests/test_eve_read_only.py
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SERVER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SERVER))

import eve_client  # noqa: E402
import eve_ng_mcp_server as server  # noqa: E402
import tools_node  # noqa: E402

eve_client._serialize_payload = lambda payload: json.dumps(payload, default=str)
LAB = "/api/labs/a b/demo.unl"
LIST = ("import asyncio, json, eve_ng_mcp_server as s; "
        "print(json.dumps([t.name for t in asyncio.run(s.mcp.list_tools())]))")


def offered(value: str) -> set[str]:
    out = subprocess.run([sys.executable, "-c", LIST], cwd=SERVER, capture_output=True, text=True,
                         check=True, env={**os.environ, "EVE_READ_ONLY": value})
    return set(json.loads(out.stdout))


class ToolTests(unittest.TestCase):
    def test_read_only_mode_offers_only_the_read_tools(self):
        for value in ("true", "1", "ture"):
            self.assertEqual(offered(value), server.READ_ONLY_TOOLS)

    def test_default_still_offers_everything(self):
        self.assertEqual(len(offered("")), 39)

    def test_every_tool_says_whether_it_changes_anything(self):
        tools = asyncio.run(server.mcp.list_tools())
        hints = {t.name: t.annotations.model_dump(by_alias=True)["readOnlyHint"] for t in tools}
        self.assertNotIn(None, hints.values())
        config_text = {"eve_get_node_config", "eve_get_all_configs"}
        self.assertEqual({n for n, read in hints.items() if read}, server.READ_ONLY_TOOLS | config_text)


class RequestTests(unittest.TestCase):
    def test_reads_are_allowed(self):
        for path in ("/api/status", "/api/auth", "/api/list/templates/", "/api/folders/", "/api/folders/team", LAB,
                     f"{LAB}/nodes", f"{LAB}/nodes/3", f"{LAB}/nodes/3/interfaces", f"{LAB}/networks",
                     f"{LAB}/topology", f"{LAB}/configs"):
            self.assertTrue(eve_client.is_read_request("GET", path), path)
        self.assertTrue(eve_client.is_read_request("POST", f"{LAB}/configs", {"cfsid": 2}))

    def test_changes_and_config_text_are_not(self):
        for method, path, body in (
            ("GET", f"{LAB}/nodes/start", None), ("GET", f"{LAB}/nodes/3/stop", None),
            ("GET", f"{LAB}/nodes/3/wipe", None), ("GET", f"{LAB}/nodes/3/wipe?.unl", None),
            ("GET", f"{LAB}/configs/3", None), ("POST", f"{LAB}/configs/3", {"cfsid": 2}),
            ("POST", f"{LAB}/configs", {"cfsid": 2, "data": "x"}), ("POST", f"{LAB}/nodes", {}),
            ("PUT", f"{LAB}/configs", {"cfsid": 2}), ("DELETE", LAB, None), ("POST", "/api/export", {}),
            ("GET", "/api/users/", None),
        ):
            self.assertFalse(eve_client.is_read_request(method, path, body), (method, path))

    def test_client_refuses_before_logging_in(self):
        client = eve_client.EVEClient("http://eve.invalid", "u", "p")
        with patch.object(eve_client, "EVE_READ_ONLY", True), patch.object(client, "_login") as login:
            with self.assertRaises(eve_client.EVEError) as caught:
                client.delete(LAB)
        self.assertEqual(caught.exception.error_code, "EVE_READ_ONLY")
        login.assert_not_called()


class PathTests(unittest.TestCase):
    def test_a_path_cannot_smuggle_in_an_action(self):
        for path in ("x.unl/nodes/1/wipe?", "x.unl/nodes/1/wipe#", "x.unl/nodes/1/wipe", "x.unl/nodes/1/wipe%3F",
                     "../x", "a/../x.unl", "a\\x"):
            with self.assertRaises(eve_client.EVEError, msg=path):
                eve_client.normalize_lab_path(path)
        with self.assertRaises(eve_client.EVEError):
            eve_client.normalize_folder_path("/../labs/x.unl/nodes/1/stop")

    def test_ordinary_paths_are_unchanged(self):
        self.assertEqual(eve_client.normalize_lab_path("Team A/v1..2-lab"), "/Team A/v1..2-lab.unl")
        self.assertEqual(eve_client.normalize_folder_path("/"), "/")


class NodeTests(unittest.TestCase):
    def test_node_details_leave_out_passwords(self):
        class Fake:
            base_url = "http://eve.invalid"

            def get(self, path, **_):
                data = {"name": "R1", "rdp_password": "SECRET"}
                return eve_client.httpx.Response(200, json={"status": "success", "data": data})

        with patch.object(tools_node, "get_client", return_value=Fake()):
            out = tools_node.eve_get_node("/demo.unl", "1")
        self.assertIn("R1", out)
        self.assertNotIn("rdp_password", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
