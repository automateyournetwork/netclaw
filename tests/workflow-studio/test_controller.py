"""Offline contracts for the read-only CML controller. No CML or Swamp install needed."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import cml, controller as api, controller_mcp as server, mcp_lab
from workflow_studio.bgp import Refused

CAPACITY = "cml-admin.capacity"
STATUS = "cml-lab-lifecycle.status"
LINKS = "cml-topology-builder.links"
LAB = "private-lab"
ROUTERS = {f"R{i}": f"private-node-{i}" for i in range(6)}
BINDING = dict(lab=LAB, nodes=ROUTERS)
SPEC = dict(binding=BINDING, routers=list(ROUTERS))
INVENTORY = dict(routers=6, booted=0)


def inventory():
    rows = [dict(id=value, label=name, node_definition="iol-xe", state="STOPPED", lab_id=LAB)
            for name, value in ROUTERS.items()]
    for helper in ("unmanaged_switch", "external_connector"):
        rows.append(dict(id=helper, label=helper, node_definition=helper, state="STOPPED", lab_id=LAB))
    return rows


def links():
    routers = list(ROUTERS.values())
    edges = [(a, b) for a in routers[:2] for b in routers[2:]]
    edges.extend((a, "unmanaged_switch") for a in routers)
    edges.append(("unmanaged_switch", "external_connector"))
    return [dict(id=f"link-{i}", lab_id=LAB, node_a=a, node_b=b,
                 interface_a=f"port-{i}-a", interface_b=f"port-{i}-b") for i, (a, b) in enumerate(edges)]


class ControllerTests(unittest.TestCase):
    def test_pinned_sources_and_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            source = root / "tool.py"
            source.write_bytes(b"reviewed")
            pins = {source.name: hashlib.sha256(source.read_bytes()).hexdigest()}
            with patch.object(api, "PINS", pins), patch.object(mcp_lab, "verify_runtime", return_value=root) as verify:
                self.assertEqual(api.verify(root, SPEC), root)
                verify.assert_called_once_with(root, SPEC)
                source.write_bytes(b"other version")
                with self.assertRaises(Refused):
                    api.verify(root, SPEC)
                alternate = root / "other.py"
                source.rename(alternate)
                alternate.write_bytes(b"reviewed")
                source.symlink_to(alternate)
                with self.assertRaises(Refused):
                    api.verify(root, SPEC)

    def test_capacity_matches_existing_gate(self):
        def check(healthy=True, free=7150*1048576, cpu=22, load=0.75):
            return api.project(CAPACITY, [dict(healthy=healthy),
                                          dict(free_bytes=free, cpu_percent=cpu, load1=load)], 6)
        self.assertEqual(check(), dict(kind="capacity", free_mib=7150, cpu_percent=22,
                                       load1=0.75, healthy=True, eligible=True))
        for key in [dict(healthy=False), dict(free=6144*1048576), dict(cpu=60), dict(load=3.5)]:
            self.assertFalse(check(**key)["eligible"])
        for bad in [dict(free=-1), dict(cpu=101), dict(load=float("nan")), dict(healthy=1), dict(cpu=True)]:
            with self.assertRaises(Refused):
                check(**bad)

    def test_stopped_is_valid_but_changed_scope_is_not(self):
        _, scoped = server.inventory(inventory(), BINDING)
        self.assertEqual(api.project(STATUS, [scoped, dict(state="STOPPED")], 6),
                         dict(kind="status", state="STOPPED", routers=6, booted=0))
        with self.assertRaises(Refused):
            api.project(STATUS, [dict(routers=6, booted=1), dict(state="STOPPED")], 6)
        with self.assertRaises(Refused):
            api.project(STATUS, [scoped, dict(state="private-data")], 6)
        for changed in [dict(lab_id="different-lab"), dict(label="missing"), dict(id="other"),
                        dict(node_definition="external_connector")]:
            rows = inventory()
            rows[0].update(changed)
            with self.assertRaises(Refused):
                server.inventory(rows, BINDING)

    def test_link_projection_and_partial_scope(self):
        for size, fabric in ((6, 8), (3, 2), (1, 0)):
            scope = dict(lab=LAB, nodes=dict(list(ROUTERS.items())[:size]))
            roles, scoped = server.inventory(inventory(), scope)
            stats = server.topology(links(), scope, roles)
            result = api.project(LINKS, [scoped, stats], size)
            self.assertEqual(result, dict(kind="links", total=fabric+size+1, fabric=fabric, management=size+1))
            self.assertNotIn("private-", json.dumps(result))

    def test_rewired_and_duplicate_endpoints(self):
        roles, _ = server.inventory(inventory(), BINDING)
        for change in (dict(node_a="unknown"), dict(node_b="external_connector"),
                       dict(lab_id="other"), dict(id="link-1"), dict(interface_a="port-1-b")):
            rows = links()
            rows[0].update(change)
            with self.assertRaises(Refused):
                server.topology(rows, BINDING, roles)

    def test_scoped_lab_and_forbidden_requests(self):
        restricted = server.ReadOnly(Path("."), BINDING, api.LABS)
        with patch.object(cml, "request") as get, patch.object(cml, "private_file", return_value="session"):
            self.assertEqual(asyncio.run(restricted.get("/labs", {"show_all": True})), [LAB])
            for path in ("/labs/other", "/system_stats", f"/labs/{LAB}/start", f"/labs/{LAB}/nodes"):
                with self.assertRaises(Refused):
                    asyncio.run(restricted.get(path))
            get.assert_not_called()
            get.return_value = dict(id="other")
            with self.assertRaises(Refused):
                asyncio.run(restricted.get(f"/labs/{LAB}"))
            get.assert_called_once_with(BINDING, "labs/" + LAB, "session")

    def test_unknown_operation_cannot_launch(self):
        with patch.object(api, "collect") as launch, self.assertRaises(Refused):
            api.read(Path("."), SPEC, "cml-lab-lifecycle.start", [])
        launch.assert_not_called()

    def test_stdio_call_contract_and_markers(self):
        proc = SimpleNamespace(stdout=None, stdin=None)
        init = dict(protocolVersion="2025-06-18", capabilities=dict(tools={}), serverInfo=dict(name="cml-mcp"))
        listing = dict(tools=[dict(name=n, inputSchema=dict(type="object", properties={}))
                              for n in api.TOOLS[STATUS]])
        def reply(obj):
            return dict(content=[dict(type="text", text=json.dumps(obj))])
        replies = [init, None, listing, reply(INVENTORY), reply(dict(state="STOPPED", secret="private-data"))]
        markers = []
        with patch.object(mcp_lab, "exchange", AsyncMock(side_effect=replies)) as rpc:
            result = asyncio.run(api.transact(proc, SPEC, STATUS, markers))
        self.assertEqual(result["state"], "STOPPED")
        self.assertNotIn("private-", json.dumps([markers, result]))
        self.assertEqual([m["tool"] for m in markers], list(api.TOOLS[STATUS]))
        self.assertTrue(all(m["provider"] == "cml-mcp" and m["calls"] == 1 for m in markers))
        self.assertEqual([call.args[3] for call in rpc.call_args_list[-2:]],
                         [dict(name=n, arguments={}) for n in api.TOOLS[STATUS]])
        for bad in [dict(listing, nextCursor="more"), dict(tools=[]),
                    dict(tools=[dict(t, inputSchema=dict(type="object", required=["lab"])) for t in listing["tools"]])]:
            with patch.object(mcp_lab, "exchange", AsyncMock(side_effect=[init, None, bad])), self.assertRaises(Refused):
                asyncio.run(api.transact(proc, SPEC, STATUS, []))


if __name__ == "__main__":
    unittest.main()
