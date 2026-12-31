"""Offline management-provider contracts. No Cisco packages, devices or Swamp required."""
import asyncio
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import bgp, cml, graph, mcp_lab as lab, mcp_provider, studio, swamp_graph
from workflow_studio import swamp_evidence
from workflow_studio.bgp import Refused

ROUTERS = ["R1", "R2"]
PORT = "Ethernet1/0"
STEPS = ("ready:cml-node-operations.booted ports:pyats-network.management "
         "peers:pyats-routing.bgp check:studio.assess:ready,ports,peers:75 "
         "brief:studio.report:check why:pyats-troubleshoot.explain:brief")
LEGACY = STEPS.replace("ports:pyats-network.management ", "").replace("ports,", "")


def host(number):
    # Inert placeholders. No network client can receive them in this suite.
    return dict(ip=f"10.72.1.{number}", interface=PORT, host_key="ssh-rsa " + chr(65 + number)*372)


def brief(number):
    return dict(interface={PORT: dict(ip_address=host(number)["ip"], status="up", protocol="up")})


def peers(number):
    family = {"ipv4 unicast": dict(state_pfxrcd=str(number))}
    return dict(vrf=dict(default=dict(neighbor={f"192.0.2.{number}": dict(address_family=family)})))


def nodes(spec):
    binding = spec["binding"]
    return [dict(label=name, id=identity, lab_id=binding["lab"], state="BOOTED", node_definition="iol-xe")
            for name, identity in binding["nodes"].items()]


class Wire:
    """A scripted stdio peer. Exercise the real client's handshake and JSON-RPC sequence."""
    def __init__(self, spec, command=None):
        self.stdout = self.stdin = self
        self.writes = []
        self.close = Mock()
        self.wait = AsyncMock(return_value=0)
        self.kill = Mock()
        self.meta = dict(protocolVersion="2025-06-18", capabilities={"tools": {}},
                         serverInfo=dict(name="pyats-mcp" if command else "cml-mcp", version="1"))
        tools = [lab.SHOW, lab.LIST] if command else [lab.NODES]
        self.listing = dict(tools=[dict(name=name) for name in tools])
        if not command:
            self.calls = [dict(nodes=nodes(spec))]
        else:
            inventory = {name: dict(os="iosxe") for name in spec["routers"]}
            self.calls = [dict(status="completed", devices=inventory)]
            for number, name in enumerate(spec["routers"], 1):
                self.calls.append(dict(status="completed", command=command, device=name, parsed=True,
                                       output=brief(number) if command == lab.BRIEF else peers(number)))

    def write(self, data):
        self.writes.append(json.loads(data))

    async def drain(self):
        pass

    async def readline(self):
        number = self.writes[-1]["id"]
        if number <= 2:
            result = self.meta if number == 1 else self.listing
        else:
            result = dict(content=[dict(type="text", text=json.dumps(self.calls[number-3]))])
        return json.dumps(dict(jsonrpc="2.0", id=number, result=result)).encode() + b"\n"


class ManagementCase(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.addCleanup(os.umask, os.umask(0o077))
        self.home = Path(temp.name).resolve()
        self.directory = self.home / "workflow-studio"
        self.directory.mkdir()
        self.root = self.home / "runtime"
        self.root.mkdir()
        self.work = self.home / "private"
        self.work.mkdir()
        self.install(patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True))
        self.api = self.install(patch.object(cml, "request", side_effect=AssertionError("unexpected HTTP")))
        self.launch = self.install(patch.object(asyncio, "create_subprocess_exec",
                                                side_effect=AssertionError("unexpected process")))
        self.config = dict(host="10.80.1.254", certificate_sha256="a"*64, lab=str(uuid.uuid4()),
                           nodes={r: str(uuid.uuid4()) for r in ROUTERS},
                           management={r: host(i) for i, r in enumerate(ROUTERS, 1)})
        self.login = {r: dict(username=f"reader{i}", password=f"offline_fixture_only_42_{i}")
                      for i, r in enumerate(ROUTERS, 1)}
        self.inventory = self.directory / "mcp-devices.json"
        self.credentials = self.directory / "mcp-login.json"
        self.inventory.write_text(json.dumps(self.config))
        self.credentials.write_text(json.dumps(self.login))
        (self.directory / "mcp-root").write_text(str(self.root))
        pins = {}
        for name in lab.PINS:
            source = self.root / name
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text("offline " + name)
            pins[name] = hashlib.sha256(source.read_bytes()).hexdigest()
        self.install(patch.dict(lab.PINS, pins))
        for provider in ("pyats", "cml"):
            binary = self.root / (provider + "-env") / "bin/python"
            binary.parent.mkdir(parents=True, exist_ok=True)
            binary.touch(mode=0o700)
        self.spec = lab.scope(self.directory, ROUTERS)

    def install(self, replacement):
        value = replacement.start()
        self.addCleanup(replacement.stop)
        return value

    def verify(self):
        return lab.verify_runtime(self.directory, self.spec)

    def assert_private(self, text):
        for router in ROUTERS:
            device = self.config["management"][router]
            for value in [device["ip"], device["host_key"], *self.login[router].values()]:
                self.assertNotIn(value, text)


class InventoryTests(ManagementCase):
    def test_binding_uses_separate_management_inventory(self):
        self.assertEqual(self.verify(), self.root)
        self.assert_private(json.dumps(self.spec))
        with self.assertRaises(Refused):
            cml.scope(self.directory, ROUTERS)
        self.inventory.rename(self.directory / "cml-devices.json")
        self.assertEqual(cml.scope(self.directory, ROUTERS), self.spec["binding"])
        with self.assertRaises(Refused):
            lab.scope(self.directory, ROUTERS)
        self.api.assert_not_called()

    def test_identity_changes_require_review(self):
        for key, value in [("host_key", host(3)["host_key"]), ("ip", host(3)["ip"]),
                           ("interface", "Ethernet1/1")]:
            with self.subTest(key=key), patch.dict(self.config["management"]["R1"], {key: value}):
                self.inventory.write_text(json.dumps(self.config))
                with self.assertRaises(Refused):
                    self.verify()
        self.config["nodes"]["R1"] = str(uuid.uuid4())
        self.inventory.write_text(json.dumps(self.config))
        with self.assertRaises(Refused):
            self.verify()

    def test_inventory_refresh_between_runtime_check_and_testbed_is_refused(self):
        # Published versions must retain their original serialized pin.
        approved = json.dumps([self.config["management"], lab.PINS], sort_keys=True).encode()
        self.assertEqual(self.spec["mcp"], hashlib.sha256(approved).hexdigest())
        self.assertEqual(self.verify(), self.root)
        self.config["management"]["R1"] = host(3)
        self.inventory.write_text(json.dumps(self.config))
        with self.assertRaisesRegex(Refused, "binding changed"):
            mcp_provider.testbed(self.directory, self.spec, self.work)
        self.assertEqual(list(self.work.iterdir()), [])

    def test_inventory_refresh_during_collection_cannot_relabel_results(self):
        async def refresh(*args):
            self.config["management"]["R1"] = host(3)
            self.inventory.write_text(json.dumps(self.config))
            return {"R1": brief(3), "R2": brief(2)}

        with patch.object(cml, "capacity", return_value=2), patch.object(lab, "collect", side_effect=refresh):
            with self.assertRaisesRegex(Refused, "binding changed"):
                lab.read(self.directory, self.spec, "pyats-network.management", [], {}, None)

    def test_ambiguous_or_unsafe_targets(self):
        bad = [dict(ip=ip) for ip in ["127.0.0.1", "0.0.0.0", "169.254.1.2", "192.0.2.10",
                                       "8.8.8.8", "::1", host(2)["ip"]]]
        bad.extend([dict(interface=PORT + " extra"), dict(host_key=host(2)["host_key"]),
                    dict(host_key="ssh-rsa invalid"), dict(host_key=host(1)["host_key"] + "\nextra")])
        for change in bad:
            with self.subTest(change=change), patch.dict(self.config["management"]["R1"], change):
                self.inventory.write_text(json.dumps(self.config))
                with self.assertRaises(Refused):
                    lab.scope(self.directory, ROUTERS)

    def test_files_are_private_and_sources_pinned(self):
        for path in [self.inventory, self.directory / "mcp-root", self.root]:
            mode = path.stat().st_mode
            path.chmod(mode | 0o040)
            with self.subTest(path=path), self.assertRaises(Refused):
                self.verify()
            path.chmod(mode)
        source = self.root / next(iter(lab.PINS))
        original = source.rename(self.home / "moved")
        source.symlink_to(original)
        with self.assertRaises(Refused):
            self.verify()
        source.unlink()
        source.write_text("changed")
        with self.assertRaises(Refused):
            self.verify()

    def test_both_providers_required_before_dispatch(self):
        (self.root / "pyats-env/bin/python").unlink()
        with self.assertRaises(Refused):
            asyncio.run(lab.collect(self.directory, self.spec, None, []))
        self.launch.assert_not_called()

    def test_pinned_ssh_no_configuration_or_console(self):
        path = mcp_provider.testbed(self.directory, self.spec, self.work)
        known = self.work / "known_hosts"
        self.assertEqual(known.read_text().splitlines(), [f"{d['ip']} {d['host_key']}"
                                                         for d in self.config["management"].values()])
        for item in path, known:
            self.assertEqual(item.stat().st_mode & 0o077, 0)
        devices = json.loads(path.read_text())["devices"]
        for name in ROUTERS:
            device = devices[name]
            self.assertEqual(device["credentials"]["default"], self.login[name])
            cli = device["connections"]["cli"]
            self.assertEqual((cli["protocol"], cli["port"], cli["ip"]),
                             ("ssh", 22, self.config["management"][name]["ip"]))
            args = device["custom"]["connection_args"]
            self.assertFalse(args["init_config_commands"] or args["init_exec_commands"]
                             or args["goto_enable"] or args["log_stdout"])
            for option in ["StrictHostKeyChecking=yes", f"UserKnownHostsFile={known}",
                           "GlobalKnownHostsFile=/dev/null", "UpdateHostKeys=no"]:
                self.assertIn(option, cli["ssh_options"])

    def test_credential_failures_do_not_create_testbed(self):
        for bad in [dict(username="a b"), dict(password="short"), dict(password="x"*16 + "\ny")]:
            with self.subTest(bad=bad), patch.dict(self.login["R1"], bad):
                self.credentials.write_text(json.dumps(self.login))
                with self.assertRaises(Refused):
                    mcp_provider.testbed(self.directory, self.spec, self.work)
        self.credentials.chmod(0o644)
        with self.assertRaises((ValueError, Refused)):
            mcp_provider.testbed(self.directory, self.spec, self.work)
        self.assertFalse((self.work / "testbed.yaml").exists())


class ProtocolTests(ManagementCase):
    def transact(self, wire):
        return asyncio.run(lab.transact(wire, "pyats", self.spec, bgp.COMMAND, []))

    def test_provider_handshake_and_exported_tools(self):
        for change in [dict(protocolVersion="unexpected"), dict(capabilities={}),
                       dict(serverInfo=dict(name="other", version="1"))]:
            wire = Wire(self.spec, bgp.COMMAND)
            wire.meta.update(change)
            with self.subTest(change=change), self.assertRaises(Refused):
                self.transact(wire)
            self.assertEqual(len(wire.writes), 1)
        for names in [[lab.SHOW], [lab.LIST, lab.SHOW, "other"], [lab.LIST, lab.SHOW, lab.SHOW]]:
            wire = Wire(self.spec, bgp.COMMAND)
            wire.listing["tools"] = [dict(name=name) for name in names]
            with self.subTest(names=names), self.assertRaises(Refused):
                self.transact(wire)
            self.assertEqual(wire.writes[-1]["method"], "tools/list")
        wire = Wire(self.spec, bgp.COMMAND)
        wire.listing["nextCursor"] = "more"
        with self.assertRaises(Refused):
            self.transact(wire)

    def test_rpc_ids_errors_and_notification_bound(self):
        wire = Wire(self.spec)
        note = b'{"jsonrpc":"2.0","method":"notifications/message"}'
        for replies in [[b'{"jsonrpc":"2.0","id":2,"result":{}}'],
                        [b'{"jsonrpc":"2.0","id":1,"error":{"code":-32603}}'], [note]*16]:
            wire.readline = AsyncMock(side_effect=replies)
            with self.assertRaises(Refused):
                asyncio.run(lab.exchange(wire, wire, "tools/list", {}, 1))
        wire.readline = AsyncMock(side_effect=[note, b'{"jsonrpc":"2.0","id":1,"result":{}}'])
        self.assertEqual(asyncio.run(lab.exchange(wire, wire, "tools/list", {}, 1)), {})

    def test_cml_node_scope_exact(self):
        for change in [dict(id=str(uuid.uuid4())), dict(lab_id=str(uuid.uuid4())), dict(label="other"),
                       dict(node_definition="other"), dict(state="STOPPED")]:
            data = nodes(self.spec)
            data[0].update(change)
            with self.subTest(change=change), self.assertRaises(Refused):
                lab.verify_nodes(dict(nodes=data), self.spec)
        first, second = nodes(self.spec)
        for data in [[first], [first, first], [first, second, second]]:
            with self.assertRaises(Refused):
                lab.verify_nodes(dict(nodes=data), self.spec)

    def test_inventory_mismatch_stops_before_show(self):
        for change in [dict(status="error"), dict(devices={"R1": dict(os="iosxe")}),
                       dict(devices={"R1": dict(os="iosxe"), "R2": dict(os="nxos")})]:
            wire = Wire(self.spec, bgp.COMMAND)
            wire.calls[0].update(change)
            with self.subTest(change=change), self.assertRaises(Refused):
                self.transact(wire)
            self.assertEqual(wire.writes[-1]["params"]["name"], lab.LIST)

    def test_bad_show_result_never_retries_or_advances(self):
        for change in [dict(status="error"), dict(command=lab.BRIEF), dict(device="R2"),
                       dict(truncated=True), dict(parsed=False), dict(parsed=1), dict(output="raw text")]:
            wire = Wire(self.spec, bgp.COMMAND)
            wire.calls[1].update(change)
            with self.subTest(change=change), self.assertRaises(Refused):
                self.transact(wire)
            self.assertEqual(len(wire.writes), 5)
            self.assertEqual(wire.writes[-1]["params"]["arguments"],
                             dict(device_name="R1", command=bgp.COMMAND, timeout=30, retries=1))

    def test_timeout_kills_stuck_provider_and_removes_workspace(self):
        wire = Wire(self.spec, bgp.COMMAND)
        wire.wait.side_effect = [asyncio.TimeoutError(), 0]
        self.launch.side_effect = [wire]
        os.environ["SHOULD_STAY_LOCAL"] = "private"
        with patch.object(lab, "transact", side_effect=asyncio.TimeoutError()), self.assertRaises(asyncio.TimeoutError):
            asyncio.run(lab.collect(self.directory, self.spec, bgp.COMMAND, []))
        wire.kill.assert_called_once()
        wire.close.assert_called_once()
        options = self.launch.call_args.kwargs
        self.assertNotIn("SHOULD_STAY_LOCAL", options["env"])
        self.assert_private(json.dumps(options["env"]))
        self.assertFalse(Path(options["cwd"]).exists())


class ProviderTests(ManagementCase):
    """Test the adapters with local registration stubs and no external packages."""
    def setUp(self):
        super().setUp()
        self.tools = {}
        server = Mock()

        def register(fn):
            self.tools[fn.__name__] = fn
            return fn

        server.tool.return_value = register
        self.server = server
        self.sdk = SimpleNamespace(FastMCP=Mock(return_value=server), MCPServer=Mock(return_value=server))

    def test_only_selected_cml_read_survives_registration(self):
        clients = ContextVar("request", default=None)
        params = dict(data=True, operational=True, exclude_configurations=True)

        def register(server):
            @server.tool()
            async def get_nodes_for_cml_lab(lab_id):
                rows = await clients.get().get(f"/labs/{lab_id}/nodes", params)
                self.assertFalse(any("operational" in row for row in rows))
                return rows

            @server.tool()
            async def another_tool():
                raise AssertionError("unexpected method")

        package = SimpleNamespace(dependencies=SimpleNamespace(_request_client=clients),
                                  nodes=SimpleNamespace(register_tools=register))
        modules = {"cml_mcp.tools": package, "fastmcp": self.sdk}
        (self.directory / "cml-session").write_text("offline")
        self.api.side_effect = None
        rows = [dict(item, operational={"console": "omit"}, configuration="omit") for item in nodes(self.spec)]
        self.api.return_value = rows + [dict(label="unselected")]
        with patch.dict(sys.modules, modules):
            mcp_provider.serve_cml(self.directory, self.spec)
        self.assertEqual(set(self.tools), {lab.NODES})
        self.assertEqual(self.server.run.call_args.kwargs["transport"], "stdio")
        get = self.tools[lab.NODES]
        with self.assertRaises(Refused):
            asyncio.run(get(str(uuid.uuid4())))
        self.api.assert_not_called()
        data = asyncio.run(get(self.config["lab"]))
        self.assertEqual(json.loads(data), dict(nodes=nodes(self.spec)))
        self.assertIsNone(clients.get())
        params["exclude_configurations"] = False
        with self.assertRaises(Refused):
            asyncio.run(get(self.config["lab"]))
        self.assertIsNone(clients.get())
        self.api.assert_called_once()

    def test_pyats_command_scope_and_single_claim_even_on_failure(self):
        upstream = SimpleNamespace(pyats_list_devices=AsyncMock(return_value="inventory"),
                                   pyats_run_show_command=AsyncMock(side_effect=["ok", TimeoutError()]))
        os.environ["STUDIO_COMMAND"] = bgp.COMMAND
        with self.assertRaises(Refused):
            mcp_provider.serve_pyats(self.directory, self.spec, self.root, "show running-config")
        with patch.dict(sys.modules, {"pyats_mcp_server": upstream, "mcp.server.mcpserver": self.sdk}), \
                patch.object(sys, "path", sys.path.copy()), patch.object(Path, "cwd", return_value=self.work):
            mcp_provider.serve_pyats(self.directory, self.spec, self.root, bgp.COMMAND)
        self.assertEqual(set(self.tools), {lab.SHOW, lab.LIST})
        self.assertEqual(self.server.run.call_args.kwargs["transport"], "stdio")
        self.assertEqual(asyncio.run(self.tools[lab.LIST]()), "inventory")
        show = self.tools[lab.SHOW]
        for args in [("other", bgp.COMMAND, 30, 1), ("R1", lab.BRIEF, 30, 1),
                     ("R1", bgp.COMMAND, 30, 2), ("R1", bgp.COMMAND, 10, 1)]:
            with self.subTest(args=args), self.assertRaises(Refused):
                asyncio.run(show(*args))
        upstream.pyats_run_show_command.assert_not_called()
        self.assertEqual(asyncio.run(show("R1", bgp.COMMAND, 30, 1)), "ok")
        with self.assertRaises(TimeoutError):
            asyncio.run(show("R2", bgp.COMMAND, 30, 1))
        for name in ROUTERS:
            with self.assertRaises(Refused):
                asyncio.run(show(name, bgp.COMMAND, 30, 1))
        self.assertEqual(upstream.pyats_run_show_command.await_count, 2)


class WorkflowTests(ManagementCase):
    def ask(self, command):
        return studio.execute(self.home, "compose " + command)

    def draft(self):
        result = self.ask("draft-mcp routers new native R1,R2 " + STEPS)
        self.assert_private(result)
        self.assertIn(lab.BRIEF, result)
        self.assertIn(bgp.COMMAND, result)
        return re.search(r"Review ([a-f0-9]{16})", result)[1]

    def publish(self):
        self.ask("save routers " + self.draft())
        self.api.assert_not_called()
        self.launch.assert_not_called()

    def test_saved_run_calls_both_mcps_and_verifies_receipt(self):
        self.publish()
        wires = [Wire(self.spec, cmd) for cmd in (None, lab.BRIEF, bgp.COMMAND)]
        self.launch.side_effect = wires
        with patch.object(cml, "capacity", return_value=2) as gate:
            result = self.ask("run routers v1 native mcp")
        self.assertEqual(gate.call_count, 3)
        self.assertEqual(self.launch.await_count, 3)
        self.assertIn("HEALTHY", result)
        self.assertIn('"established": 2', result)
        self.assertIn('"verified": 2', result)
        self.assertIn("why=skipped", result)
        self.assertIn(result, self.ask("receipt routers"))
        self.assertIn("unknown usage", self.ask("usage routers"))
        self.assert_private(result)
        for name in (lab.NODES, lab.LIST, lab.SHOW):
            self.assertIn(name, result)
        for wire in wires[1:]:
            self.assertEqual([w["params"]["arguments"]["device_name"] for w in wire.writes[4:]], ROUTERS)
            wire.close.assert_called_once()

    def test_mismatched_interface_or_ip_causes_warning_and_advice(self):
        self.publish()
        ports = Wire(self.spec, lab.BRIEF)
        ports.calls[1]["output"]["interface"][PORT]["ip_address"] = host(3)["ip"]
        ports.calls[2]["output"]["interface"][PORT]["protocol"] = "down"
        self.launch.side_effect = [Wire(self.spec), ports, Wire(self.spec, bgp.COMMAND)]
        with patch.object(cml, "capacity", return_value=2):
            result = self.ask("run routers v1 native mcp")
        self.assertIn("WARNING", result)
        self.assertIn('"failed": 2', result)
        self.assertIn("why=succeeded", result)
        self.assert_private(result)

    def test_full_mcp_graph_uses_live_metric_routes_and_exports_counters(self):
        extra = ("cpu:pyats-health-check.cpu mem:pyats-health-check.memory "
                 "neighbors:pyats-topology.cdp image:pyats-health-check.version")
        steps = STEPS.replace("check:studio.assess:ready,ports,peers:75",
                              extra + " check:studio.assess:ready,ports,peers,cpu,mem,neighbors,image:75")
        draft = self.ask("draft-mcp routers new native R1,R2 " + steps)
        self.assertIn("threshold > 75%", draft)
        self.ask("save routers " + re.search(r"Review ([a-f0-9]{16})", draft)[1])
        self.launch.assert_not_called()
        commands = ["show processes cpu", "show processes memory", "show cdp neighbors", "show version"]
        wires = [Wire(self.spec, cmd) for cmd in (None, lab.BRIEF, bgp.COMMAND, *commands)]
        for i in (1, 2):
            used = 750 if i == 1 else 751
            wires[3].calls[i]["output"] = dict(five_min_cpu=76 if i == 1 else 40)
            wires[4].calls[i]["output"] = dict(processor_pool=dict(total=1000, used=used, free=1000-used))
            neighbor = dict(device_id="private-neighbor", local_interface="Ethernet0/0")
            wires[5].calls[i]["output"] = dict(cdp=dict(total_entries=1, index={"1": neighbor}))
            wires[6].calls[i]["output"] = dict(version=dict(version=f"17.12.{i}", chassis_sn="private-serial"))
        self.launch.side_effect = wires
        with patch.object(cml, "capacity", return_value=2) as gate, \
                patch.object(graph, "fixture", side_effect=AssertionError("unexpected fixture")), \
                patch.object(cml, "collect", side_effect=AssertionError("unexpected console")):
            result = self.ask("run routers v1 native mcp")
        self.assertEqual(gate.call_count, 7)
        self.assertEqual(self.launch.await_count, 7)
        self.assertIn("WARNING", result)
        self.assertIn("why=succeeded", result)
        for command, wire in zip(commands, wires[3:]):
            self.assertIn(command, draft)
            calls = [message["params"]["arguments"] for message in wire.writes[4:]]
            self.assertEqual(calls, [dict(device_name=r, command=command, timeout=30, retries=1)
                                     for r in ROUTERS])
        row, = swamp_evidence.snapshot(self.home, "routers", 1)
        self.assertEqual(row["alerts"], 2)
        self.assertEqual(row["providers"], dict(nodeReads=1, inventories=6, showReads=12))
        self.assertEqual([s["role"] for s in row["steps"]], [
            "nodes", "management", "peers", "cpu", "memory", "cdp", "version", "assess", "report", "advice"])
        metrics = {entry["metric"]: entry["value"] for entry in row["metrics"]}
        expected = {"cpu.maximum": 76, "memory.maximum": 76, "cdp.entries": 2,
                    "cdp.devices_without_neighbors": 0, "version.distinct_versions": 2}
        for key, value in expected.items():
            self.assertEqual(metrics[key], value)
        for text in (result, json.dumps(row)):
            self.assert_private(text)
            self.assertNotIn("private-neighbor", text)
            self.assertNotIn("private-serial", text)

    def test_invalid_genie_results_do_not_commit_or_fall_back(self):
        self.publish()
        for command in (lab.BRIEF, bgp.COMMAND):
            sequence = [Wire(self.spec), Wire(self.spec, lab.BRIEF)]
            if command == bgp.COMMAND:
                sequence.append(Wire(self.spec, command))
            sequence[-1].calls[1]["output"] = {"unexpected": self.login["R1"]["password"]}
            self.launch.side_effect = sequence
            with self.subTest(command=command), patch.object(cml, "capacity", return_value=2), \
                    patch.object(cml, "collect") as console, patch.object(graph, "fixture") as fixture:
                with self.assertRaises(Refused) as failure:
                    self.ask("run routers v1 native mcp")
                self.assert_private(str(failure.exception))
                self.assertIn("No runs", self.ask("history routers"))
                fixture.assert_not_called()
                console.assert_not_called()

    def test_no_effect_on_changed_binding_at_save_or_run(self):
        code = self.draft()
        original = self.inventory.read_text()
        self.config["management"]["R1"] = host(3)
        updated = json.dumps(self.config)
        self.inventory.write_text(updated)
        with self.assertRaises(Refused):
            self.ask("save routers " + code)
        self.inventory.write_text(original)
        self.ask("save routers " + code)
        self.inventory.write_text(updated)
        with patch.object(swamp_graph, "run") as worker:
            for engine in graph.ENGINES:
                with self.assertRaises(Refused):
                    self.ask(f"run routers v1 {engine} mcp")
            worker.assert_not_called()
        self.api.assert_not_called()
        self.launch.assert_not_called()

    def test_no_implicit_engine_source_or_legacy_fallback(self):
        self.publish()
        for args in ["", "v1 native", "v1 native healthy", "v1 swamp cml"]:
            with self.subTest(args=args), self.assertRaises(Refused):
                self.ask("run routers " + args)
        with patch.object(cml, "capacity", side_effect=Refused("overloaded")), self.assertRaises(Refused):
            self.ask("run routers v1 native mcp")
        self.launch.assert_not_called()
        self.api.assert_not_called()
        self.assertIn("No runs", self.ask("history routers"))

    def test_mcp_routes_are_disjoint_from_legacy_and_synthetic(self):
        legacy = graph.compile_plan(LEGACY.split(), live=True)
        self.assertEqual(legacy["schema"], "netclaw.cml.v2.1")
        with self.assertRaises(Refused):
            graph.run(legacy, "native", "cml", "test", lambda *_: None, self.directory, scope=self.spec)
        for kwargs in [{}, {"live": True}, {"mcp": True}]:
            with self.assertRaises(Refused):
                graph.compile_plan(STEPS.split(), **kwargs)
        plan = graph.compile_plan(STEPS.split(), mcp=True, live=True)
        self.assertEqual(plan["schema"], "netclaw.mcp.v2.2")
        with self.assertRaises(Refused):
            graph.run(plan, "native", "mcp", "test", lambda *_: None, self.directory,
                      scope=dict(routers=ROUTERS, binding=self.spec["binding"]))
        workflow = swamp_graph.compile_workflow(plan["steps"], str(uuid.uuid4()))
        self.assertEqual(len(workflow["jobs"]), 6)
        self.assert_private(json.dumps(workflow))
        for value in [self.config["lab"], self.config["host"], *ROUTERS, bgp.COMMAND, lab.BRIEF]:
            self.assertNotIn(value, json.dumps(workflow))
