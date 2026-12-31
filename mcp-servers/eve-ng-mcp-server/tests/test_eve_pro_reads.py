#!/usr/bin/env python3
"""EVE-NG Pro read regressions. No EVE host; response shapes follow Pro 6.5.

Run: python3 mcp-servers/eve-ng-mcp-server/tests/test_eve_pro_reads.py
"""

from __future__ import annotations

import gzip
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_stub = types.ModuleType("mcp_init")
_stub.mcp = types.SimpleNamespace(tool=lambda *a, **k: (lambda fn: fn))
_stub._task_tool = lambda fn: fn
sys.modules.setdefault("mcp_init", _stub)

import eve_client  # noqa: E402
import tools_config  # noqa: E402
import tools_console_exec  # noqa: E402
import tools_node  # noqa: E402

eve_client._serialize_payload = lambda payload: json.dumps(payload, default=str)

NODES = {
    "10": {"name": "wan", "console": "telnet", "url": "telnet://eve.invalid:32779", "status": 2, "config": "2"},
    "11": {"name": "sw", "console": "telnet", "url": "telnet://eve.invalid:42205", "status": 2, "config": "0"},
    "12": {"name": "host", "console": "vnc", "url": "vnc://eve.invalid:44987", "status": 2, "config": "-1"},
    "13": {"name": "off", "console": "telnet", "url": "telnet://eve.invalid:0", "status": 0, "config": "2"},
}
LAB = "/api/labs/demo.unl"


class Server:
    """Answers like EVE-NG, gzip included, through the real EVEClient."""

    def __init__(self, version="6.5.0-27-PRO", nodes=NODES, community=False):
        self.version, self.nodes, self.community = version, nodes, community
        self.calls: list[tuple[str, str]] = []

    def client(self):
        c = eve_client.EVEClient("http://eve.invalid", "u", "p")
        c._client = httpx.Client(transport=httpx.MockTransport(self.handle))
        return c

    def reply(self, data, code=200, status="success"):
        body = gzip.compress(json.dumps({"code": code, "status": status, "message": "m", "data": data}).encode())
        return httpx.Response(code, content=body, headers={"content-encoding": "gzip"})

    def handle(self, request):
        path, method = request.url.path, request.method
        self.calls.append((method, path))
        if path == "/api/auth/login":
            return self.reply(None)
        if path == "/api/status":
            return self.reply({"version": self.version})
        if path.startswith("/api/folders"):
            root = {"labs": [{"file": "demo.unl", "path": "/demo.unl"}],
                    "folders": [{"name": "Running"}, {"name": "team"}]}
            return self.reply({
                "/api/folders/": root,
                "/api/folders/Running": {"labs": [{"file": "demo", "path": "/demo.unl"}], "folders": []},
                "/api/folders/team": {"labs": [{"file": "x.unl"}], "folders": []},
            }[path])
        if path == f"{LAB}/nodes":
            return self.reply(self.nodes)
        if path.startswith(f"{LAB}/nodes/"):
            return self.reply(self.nodes[path.rsplit("/", 1)[1]])
        if path.startswith(f"{LAB}/configs"):
            if method == "GET" and not self.community:
                return self.reply(None, 400, "fail")
            set_id = 2 if self.community else json.loads(request.content)["cfsid"]
            nid = path[len(f"{LAB}/configs"):].strip("/")
            if nid:
                return self.reply({"id": nid, "data": f"set{set_id}-node{nid}"})
            return self.reply({n: {"name": v["name"], "len": int(set_id == 2),
                                   **({} if self.community else {"configdata": "SECRET" if set_id == 2 else ""})} for n, v in self.nodes.items()})
        return self.reply(None, 404, "fail")


class CacheTests(unittest.TestCase):
    def test_repeat_read_of_gzip_response_comes_from_cache(self):
        server = Server()
        c = server.client()
        first, second = c.get("/api/status").json(), c.get("/api/status").json()
        self.assertEqual(first, second)
        self.assertEqual(server.calls.count(("GET", "/api/status")), 1)


class LabListTests(unittest.TestCase):
    def test_running_folder_does_not_duplicate_labs(self):
        self.assertEqual(eve_client.collect_labs(Server().client()), ["/demo.unl", "/team/x.unl"])

    def test_listing_only_the_running_folder_gives_real_paths(self):
        self.assertEqual(eve_client.collect_labs(Server().client(), "/Running"), ["/demo.unl"])


class ConsolePortTests(unittest.TestCase):
    def port(self, node_id, **kw):
        return eve_client.get_console_port(Server(**kw).client(), "/demo.unl", node_id)

    def test_uses_the_reported_port_not_a_neighbours(self):
        self.assertEqual(self.port("11"), 42205)  # the formula gives 32779, node 10's console

    def test_numeric_console_field_still_wins(self):
        self.assertEqual(self.port("1", nodes={"1": {"console": 40001}}), 40001)

    def test_vnc_and_stopped_nodes_are_refused(self):
        for node_id, code in (("12", "EVE_VALIDATION"), ("13", "EVE_CONFLICT")):
            with self.assertRaises(eve_client.EVEError) as caught:
                self.port(node_id)
            self.assertEqual(caught.exception.error_code, code)

    def test_formula_only_when_the_server_is_known_not_to_be_pro(self):
        bare = {"3": {"console": "telnet"}}
        self.assertEqual(self.port("3", nodes=bare, version="6.2.0-4"), 32771)
        for version in ("6.5.0-27-PRO", ""):
            with self.assertRaises(eve_client.EVEError):
                self.port("3", nodes=bare, version=version)

    def test_exec_dials_reported_port_and_never_dials_a_stopped_node(self):
        dialled = []

        def session(host, port):
            dialled.append(port)
            raise eve_client.EVEError("EVE_CONSOLE_TIMEOUT", "stop here", 504)

        for node in ("sw", "off", "host"):
            with patch.object(tools_console_exec, "get_client", return_value=Server().client()), \
                 patch.object(tools_console_exec, "TelnetSession", side_effect=session):
                for tool in ("ios", "junos", "vpcs", "eos", "nxos"):
                    getattr(tools_console_exec, f"eve_exec_{tool}")("/demo.unl", node, ["show version"])
        self.assertEqual(dialled, [42205] * 5)

    def test_node_list_shows_real_ports(self):
        with patch.object(tools_node, "get_client", return_value=Server().client()):
            rows = json.loads(tools_node.eve_list_nodes("/demo.unl"))["data"]
        self.assertEqual({r["name"]: r["console_port"] for r in rows},
                         {"wan": 32779, "sw": 42205, "host": None, "off": None})


class ConfigTests(unittest.TestCase):
    def run_tool(self, name, server, *args):
        with patch.object(tools_config, "get_client", return_value=server.client()):
            out = json.loads(getattr(tools_config, name)("/demo.unl", *args))
        self.assertTrue(out["success"], out)
        return out["data"]

    def test_pro_summaries_use_each_nodes_own_set(self):
        rows = self.run_tool("eve_list_config_summaries", Server())
        self.assertEqual({r["name"]: r["has_startup_config"] for r in rows},
                         {"wan": True, "sw": False, "host": False, "off": True})

    def test_summary_reports_size_but_never_the_text(self):
        rows = self.run_tool("eve_list_config_summaries", Server())
        self.assertNotIn("SECRET", json.dumps(rows))
        self.assertEqual({r["name"]: r["startup_config_size"] for r in rows},
                         {"wan": 6, "sw": 0, "host": 0, "off": 6})

    def test_pro_config_text(self):
        self.assertEqual(self.run_tool("eve_get_node_config", Server(), "wan")["startup_config_data"], "set2-node10")
        rows = self.run_tool("eve_get_all_configs", Server())
        self.assertEqual({r["name"]: r["startup_config_data"] for r in rows},
                         {"wan": "set2-node10", "sw": None, "host": None, "off": "set2-node13"})

    def test_community_never_posts(self):
        server = Server(community=True)
        self.run_tool("eve_list_config_summaries", server)
        self.run_tool("eve_get_node_config", server, "wan")
        self.assertEqual([c for c in server.calls if c[0] == "POST" and c[1] != "/api/auth/login"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
