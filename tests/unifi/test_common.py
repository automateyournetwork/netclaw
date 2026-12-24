"""Smoke test for the UniFi harness: synthetic tarball and stand-in server (spec 305)."""
import json
import tarfile
import unittest
import urllib.request

import common


def mcp_call(server, method, params=None, session=None):
    """POST one JSON-RPC message to the stand-in; returns (headers, parsed result)."""
    headers = {"Authorization": "Bearer agent-secret", "Content-Type": "application/json"}
    if session:
        headers["mcp-session-id"] = session
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
    with urllib.request.urlopen(urllib.request.Request(server.url, body, headers)) as reply:
        data = reply.read().decode().split("data: ", 1)[1]
        return reply.headers, json.loads(data)["result"]


class HarnessSmoke(common.Case):
    def test_tarball_layout(self):
        with tarfile.open(self.release / common.ASSET) as tar:
            names = tar.getnames()
        self.assertIn(f"{common.TOP}/rustunifimcp", names)
        self.assertIn(f"{common.TOP}/BUILD-INFO", names)
        self.assertIn(f"{common.TOP}/packaging/systemd/rustunifimcp.service", names)

    def test_stand_in_server(self):
        server = common.start_unifi_server(change_sets=[common.change_set_reply()])
        self.addCleanup(server.shutdown)
        headers, _ = mcp_call(server, "initialize")
        session = headers["mcp-session-id"]
        _, listed = mcp_call(server, "tools/list", session=session)
        self.assertEqual(len(listed["tools"]), 13)
        _, called = mcp_call(server, "tools/call", {"name": "unifi_get_change_set",
                             "arguments": {"change_set_id": "cs-1"}}, session)
        record = json.loads(called["content"][0]["text"])
        self.assertEqual((record["state"], len(record["plan_digest"])), ("Staged", 64))

    def test_stand_in_approval(self):
        refused = dict(common.change_set_reply("cs-2"), approve_error="two-person control: refused")
        server = common.start_unifi_server(change_sets=[common.change_set_reply(), refused])
        self.addCleanup(server.shutdown)
        headers, _ = mcp_call(server, "initialize")
        session = headers["mcp-session-id"]
        approve = {"name": "unifi_approve_change_set", "arguments": {"change_set_id": "cs-1"}}
        _, called = mcp_call(server, "tools/call", approve, session)
        self.assertEqual(json.loads(called["content"][0]["text"])["state"], "Approved")
        approve["arguments"]["change_set_id"] = "cs-2"
        _, called = mcp_call(server, "tools/call", approve, session)
        self.assertTrue(called["isError"])
        self.assertEqual(refused["state"], "Staged")


if __name__ == "__main__":
    unittest.main()
