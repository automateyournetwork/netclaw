"""Offline tests for one-shot pyATS inventory, dispatch and evidence validation."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import cml, fleet_mcp as fleet, fleet_provider, mcp_lab, mcp_provider
from workflow_studio.bgp import Refused

ROUTERS = ["R1", "R2"]
COMMAND = "show version"


def inventory():
    return dict(status="completed", devices={k: dict(os="iosxe", type="router") for k in ROUTERS})


def listing():
    return dict(tools=[
        dict(name=mcp_lab.LIST, inputSchema=dict(type="object", properties={})),
        dict(name=fleet.MULTI, inputSchema=dict(
            type="object", required=["device_names", "command"],
            properties=dict(command=dict(type="string"),
                            device_names=dict(type="array", items=dict(type="string"))))),
    ])


def batch():
    return dict(status="completed", command=COMMAND,
                summary=dict(total=2, success=2, failed=0),
                budget=dict(cli_used=2, cli_reserved=0, init_cli=0, devices_used=2,
                            limits=dict(cli=2, devices=2)),
                results=[dict(device=r, command=COMMAND, status="completed", parsed=True,
                              output=dict(version=i)) for i, r in enumerate(reversed(ROUTERS))])


def envelope(reply):
    return dict(content=[dict(type="text", text=json.dumps(reply))])


class FleetClientTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name).resolve()
        self.spec = dict(routers=ROUTERS)
        self.markers = []
        self.runtime = self.stub(mcp_lab, "verify_runtime", return_value=self.directory)
        self.capacity = self.stub(cml, "capacity", return_value=len(ROUTERS))
        self.process = SimpleNamespace(stdout=Mock(), stdin=Mock(), wait=AsyncMock(return_value=0), kill=Mock())
        self.launch = self.stub(asyncio, "create_subprocess_exec", return_value=self.process)
        self.meta = dict(protocolVersion="2025-06-18", serverInfo=dict(name="pyats-mcp"), capabilities=dict(tools={}))
        self.rpc = self.stub(mcp_lab, "exchange")

    def stub(self, owner, name, **opts):
        p = patch.object(owner, name, **opts)
        self.addCleanup(p.stop)
        return p.start()

    def collect(self, *, devices=None, tools=None, data=None):
        self.rpc.side_effect = [self.meta, None, tools or listing(),
                                envelope(devices or inventory()), envelope(data or batch())]
        return fleet.collect(self.directory, self.spec, COMMAND, self.markers)

    def test_single_valid_fanout_with_exact_inventory_and_reordered_results(self):
        with patch.dict(os.environ, SECRET_TEST_VALUE="never-inherit"):
            result = self.collect()
        self.assertEqual(list(result), ROUTERS)
        self.assertEqual(result, {"R1": {"version": 1}, "R2": {"version": 0}})
        self.assertEqual([m["tool"] for m in self.markers], [mcp_lab.LIST, fleet.MULTI])
        self.assertEqual([set(m) for m in self.markers],
                         [{"provider", "tool", "calls", "ms"},
                          {"provider", "tool", "calls", "ms", "parsed", "command"}])
        self.assertTrue(all(m["provider"] == "pyats-mcp" and m["calls"] == 1 for m in self.markers))
        self.assertIs(self.markers[1]["parsed"], True)
        self.assertEqual(self.markers[1]["command"], COMMAND)
        self.assertEqual(self.rpc.await_count, 5)
        self.assertEqual(self.rpc.await_args_list[-2].args[3], dict(name=mcp_lab.LIST, arguments={}))
        self.assertEqual(self.rpc.await_args.args[3], dict(name=fleet.MULTI,
                         arguments=dict(device_names=ROUTERS, command=COMMAND)))
        self.runtime.assert_called_once_with(self.directory, self.spec)
        self.capacity.assert_called_once_with(self.spec, self.directory)
        self.launch.assert_awaited_once()
        self.assertNotIn("SECRET_TEST_VALUE", self.launch.await_args.kwargs["env"])
        self.assertFalse(Path(self.launch.await_args.kwargs["cwd"]).exists())
        self.process.stdin.close.assert_called_once()
        self.process.kill.assert_not_called()

    def test_bad_scope_or_command_never_checks_network(self):
        for aliases in ([], ["R1"] * 2, ["../R1"], ["one two"], [True], [str(i) for i in range(7)]):
            with self.subTest(scope=aliases), self.assertRaises(Refused):
                fleet.collect(self.directory, dict(routers=aliases), COMMAND, self.markers)
        for cmd in ("show clock", COMMAND + " ", COMMAND + "\nshow version", COMMAND + " | include IOS", None):
            with self.subTest(command=cmd), self.assertRaises(Refused):
                fleet.collect(self.directory, self.spec, cmd, self.markers)
        self.runtime.assert_not_called()
        self.capacity.assert_not_called()
        self.launch.assert_not_called()

    def test_capacity_and_identity_gate_before_launch(self):
        self.capacity.return_value = 1
        with self.assertRaises(Refused):
            self.collect()
        self.runtime.side_effect = Refused("changed")
        with self.assertRaises(Refused):
            self.collect()
        self.capacity.assert_called_once()
        self.launch.assert_not_called()
        self.assertEqual(self.markers, [])

    def test_refuse_schema_drift_before_inventory_or_dispatch(self):
        for mutate in (
            lambda x: x.update(nextCursor="more"),
            lambda x: x["tools"].append(x["tools"][0]),
            lambda x: x["tools"][1].update(name=mcp_lab.SHOW),
            lambda x: x["tools"][1]["inputSchema"]["properties"].update(timeout={}),
            lambda x: x["tools"][1]["inputSchema"]["properties"]["device_names"]["items"].update(type="number"),
            lambda x: x["tools"][1]["inputSchema"]["required"].pop(),
        ):
            tools = listing()
            mutate(tools)
            self.rpc.reset_mock()
            with self.assertRaises(Refused):
                self.collect(tools=tools)
            self.assertEqual(self.rpc.await_count, 3)
            self.assertEqual(self.markers, [])

    def test_incomplete_or_changed_inventory_stops_before_fanout(self):
        for mutate in (
            lambda x: x.update(status="error"),
            lambda x: x["devices"].pop("R2"),
            lambda x: x["devices"].update(R3=dict(os="iosxe", type="router")),
            lambda x: x["devices"]["R1"].update(os="nxos"),
            lambda x: x["devices"]["R1"].update(type="switch"),
        ):
            devices = inventory()
            mutate(devices)
            self.rpc.reset_mock()
            with self.assertRaises(Refused):
                self.collect(devices=devices)
            self.assertEqual(self.rpc.await_count, 4)
            self.assertEqual(self.markers, [])

    def test_budget_mismatch_partial_batch_or_failed_member_never_retries(self):
        for mutate in (
            lambda x: x.update(command="show processes cpu"),
            lambda x: x.update(status="error"),
            lambda x: x.update(truncated=True),
            lambda x: x["summary"].update(failed=False),
            lambda x: x["summary"].update(failed=1, success=1),
            lambda x: x.pop("budget"),
            lambda x: x["budget"].update(cli_used=1),
            lambda x: x["budget"].update(cli_reserved=1),
            lambda x: x["budget"].update(init_cli=1),
            lambda x: x["budget"]["limits"].update(devices=6),
            lambda x: x["results"].pop(),
            lambda x: x["results"][0].update(status="error", error="private device text"),
            lambda x: x["results"][0].update(device="R1"),
            lambda x: x["results"][0].update(device="R3"),
            lambda x: x["results"][0].update(command="show ip bgp summary"),
            lambda x: x["results"][0].update(parsed=1),
            lambda x: x["results"][0].update(truncated=True),
            lambda x: x["results"][0].update(partial=True),
            lambda x: x["results"][0].update(outcome_unknown=True),
            lambda x: x["results"][0].update(cleanup="unconfirmed"),
            lambda x: x["results"][0].update(output="private device text"),
            lambda x: x["results"][0].update(output={}),
        ):
            data = batch()
            mutate(data)
            self.rpc.reset_mock()
            self.launch.reset_mock()
            with self.assertRaises(Refused) as failure:
                self.collect(data=data)
            self.assertNotIn("private device text", str(failure.exception))
            self.assertEqual(self.rpc.await_count, 5)
            self.launch.assert_awaited_once()
            self.assertEqual(self.markers, [])

    def test_unconfirmed_shutdown_discards_result(self):
        self.process.wait.side_effect = [TimeoutError, 0]
        with self.assertRaisesRegex(Refused, "shutdown unconfirmed"):
            self.collect()
        self.process.kill.assert_called_once()
        self.launch.assert_awaited_once()
        self.assertEqual(self.markers, [])


class FleetProviderTests(unittest.TestCase):
    def test_stdio_requires_one_inventory_and_one_exact_claim(self):
        tools = {}
        server = Mock()

        def register(fn):
            tools[fn.__name__] = fn
            return fn

        server.tool.return_value = register
        upstream = SimpleNamespace(pyats_list_devices=AsyncMock(return_value=json.dumps(inventory())),
                                   pyats_run_show_command_multi=AsyncMock(return_value=json.dumps(batch())))
        modules = {"pyats_mcp_server": upstream, "mcp.server.mcpserver": SimpleNamespace(MCPServer=lambda _: server)}
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder).resolve()
            with (patch.object(Path, "cwd", return_value=work),
                  patch.object(mcp_lab, "verify_runtime", return_value=work),
                  patch.object(mcp_provider, "testbed", return_value=work / "testbed.yaml"),
                  patch.dict(os.environ, {}, clear=True), patch.dict(sys.modules, modules),
                  patch.object(sys, "path", list(sys.path))):
                fleet_provider.serve(work.parent, dict(routers=ROUTERS), COMMAND)
                self.assertEqual(os.environ["PYATS_MCP_MAX_DEVICES"], "2")
                self.assertEqual(os.environ["PYATS_MCP_MAX_CLI"], "2")
                self.assertEqual(os.environ["PYATS_MCP_MAX_PARALLEL"], "2")
                self.assertEqual(os.environ["PYATS_MCP_CONN_CACHE_TTL"], "0")
                self.assertEqual(os.environ["PYATS_MCP_CALL_TIMEOUT"], "60")

        server.run.assert_called_once_with(transport="stdio")
        self.assertEqual(set(tools), {mcp_lab.LIST, fleet.MULTI})
        show = tools[fleet.MULTI]
        with self.assertRaises(Refused):
            asyncio.run(show(ROUTERS, COMMAND))
        asyncio.run(tools[mcp_lab.LIST]())
        with self.assertRaises(Refused):
            asyncio.run(tools[mcp_lab.LIST]())
        for aliases, command in ((ROUTERS[::-1], COMMAND), (ROUTERS[:1], COMMAND), (ROUTERS, "show processes cpu")):
            with self.assertRaises(Refused):
                asyncio.run(show(aliases, command))
        upstream.pyats_run_show_command_multi.assert_not_awaited()
        self.assertEqual(json.loads(asyncio.run(show(ROUTERS, COMMAND))), batch())
        with self.assertRaises(Refused):
            asyncio.run(show(ROUTERS, COMMAND))
        upstream.pyats_list_devices.assert_awaited_once_with()
        upstream.pyats_run_show_command_multi.assert_awaited_once_with(ROUTERS, COMMAND)


if __name__ == "__main__":
    unittest.main()
