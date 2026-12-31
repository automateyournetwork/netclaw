"""Offline pyATS pre-change dispatch. Script the MCP wire and Swamp scheduler only."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import bgp, cml, controller, mcp_lab, registry, studio, swamp_evidence, swamp_graph
from workflow_studio.bgp import Refused
from test_management_mcp import Wire, host

PEERS = "pyats-config-mgmt.prechange-bgp"
PORTS = "pyats-config-mgmt.prechange-management"
POWER = "power:cml-lab-lifecycle.status"
TOKENS = [POWER, f"neighbors:{PEERS}:power", f"ports:{PORTS}:power", "r:studio.report:power,neighbors,ports"]
HANDLERS = {"pyats-routing.bgp": bgp.COMMAND, "pyats-network.management": mcp_lab.BRIEF}


class PrechangeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name).resolve()
        self.routers = [f"private-r{i}" for i in range(1, 7)]
        self.scope = dict(routers=self.routers, mcp="offline", binding=dict(lab="fixture"))
        self.spec = dict(name="before", version=1, tokens=TOKENS, scope=self.scope,
                         graph=registry.compile_plan(TOKENS, self.directory, self.scope))

    def execute(self, engine, state="STARTED", booted=6):
        ready = state == "STARTED" and booted == 6
        devices = {name: host(i) for i, name in enumerate(self.routers, 1)}
        order = list(HANDLERS) if engine == "native" else list(reversed(HANDLERS))

        def status(directory, scope, op, markers):
            for tool in controller.TOOLS[op]:
                markers.append(dict(provider="cml-mcp", tool=tool, calls=1, ms=1))
            return dict(kind="status", state=state, booted=booted, routers=len(self.routers))

        async def collect(directory, scope, command, markers):
            self.assertEqual((directory, scope), (self.directory, self.scope))
            self.assertIn(command, HANDLERS.values())
            # Exercise the actual pyATS MCP handshake, tool selection and result parsing.
            peer = Wire(scope, command)
            values = await mcp_lab.transact(peer, "pyats", scope, command, markers)
            calls = [row["params"] for row in peer.writes if row["method"] == "tools/call"]
            self.assertEqual([c["name"] for c in calls], [mcp_lab.LIST] + [mcp_lab.SHOW]*6)
            self.assertEqual([c["arguments"]["device_name"] for c in calls[1:]], self.routers)
            self.assertEqual({c["arguments"]["command"] for c in calls[1:]}, {command})
            return values

        def reversed_swamp(dispatch, operation, directory):
            dispatch.step("power")
            for step in ("ports", "neighbors"):
                if ready:
                    dispatch.step(step)
                else:
                    with self.assertRaises(Refused):
                        dispatch.step(step)
            dispatch.step("r")
            return "mock-swamp", "d"*64

        with patch.object(controller, "read", side_effect=status) as control, \
                patch.object(cml, "capacity", return_value=6), \
                patch.object(mcp_lab, "reviewed_management", return_value=devices) as reviewed, \
                patch.object(mcp_lab, "collect", side_effect=collect) as wire, \
                patch.object(mcp_lab, "read", wraps=mcp_lab.read) as read, \
                patch.object(swamp_graph, "run", side_effect=reversed_swamp) as swamp:
            report = registry.run(self.spec, self.directory, engine, "offline", lambda *_: None)
            self.assertEqual(swamp.call_count, int(engine == "swamp"))
            control.assert_called_once_with(self.directory, self.scope, registry.STATUS, report["providers"])
            self.assertEqual(read.call_args_list, [call(self.directory, self.scope, op, report["providers"],
                                                         report["observed"], None) for op in order] if ready else [])
            self.assertEqual(wire.await_count, 2 if ready else 0)
            if ready:
                reviewed.assert_called_once_with(self.directory, self.scope)
            else:
                reviewed.assert_not_called()
        self.assertEqual((report["scenario"], report["engine"]), ("ops", engine))
        self.assertEqual(report["swamp_run"], "mock-swamp" if engine == "swamp" else None)
        report.update(name=self.spec["name"], version=1, definition=studio.digest(self.spec))
        evidence = swamp_evidence._project(report, self.spec, 1, None)
        self.assertEqual(evidence["guard"], "succeeded" if ready else "skipped")
        calls = evidence["providers"]
        self.assertEqual((calls["nodeReads"], calls["labReads"]), (1, 1))
        self.assertEqual((calls["inventories"], calls["showReads"]), (2, 12) if ready else (0, 0))
        self.assertNotIn("private-r", json.dumps(evidence))
        return report, evidence

    def test_ready_read_only_scope_and_equivalent_evidence_in_either_order(self):
        nodes = self.spec["graph"]["steps"]
        self.assertEqual([n["op"] for n in nodes[1:3]], [PEERS, PORTS])
        jobs = swamp_graph.compile_workflow(nodes, "offline")["jobs"]
        for node, job in zip(nodes[1:3], jobs[1:3], strict=True):
            self.assertEqual((node["after"], node["when"]), (["power"], "ready"))
            rule = node["contract"]
            self.assertEqual((rule["provider"], rule["effect"], rule["argument"]), ("pyats-mcp", "read", "none"))
            self.assertIn('!data.latest("netclaw-step", "step-power").attributes.ready', job["steps"][0]["guard"])
        native, a = self.execute("native")
        swamp, b = self.execute("swamp")
        self.assertEqual([s["step"] for s in native["steps"]], ["power", "neighbors", "ports", "r"])
        self.assertEqual([s["step"] for s in swamp["steps"]], ["power", "ports", "neighbors", "r"])
        self.assertEqual(native["result"], swamp["result"])
        self.assertEqual(native["status"], "HEALTHY")
        self.assertEqual(native["result"]["values"]["neighbors"]["established"], 6)
        self.assertEqual(native["result"]["values"]["ports"]["verified"], 6)
        for key in ("observedDigest", "resultDigest", "metrics", "providers"):
            self.assertEqual(a[key], b[key])
        self.assertIsNotNone(a["observedDigest"])

    def test_stopped_or_partial_scope_skips_both_reads_on_both_engines(self):
        for state, booted in (("STOPPED", 0), ("STARTING", 6), ("STARTED", 5)):
            with self.subTest(state=state, booted=booted):
                native, a = self.execute("native", state, booted)
                swamp, b = self.execute("swamp", state, booted)
                self.assertEqual(a["resultDigest"], b["resultDigest"])
                for report in (native, swamp):
                    self.assertEqual(report["status"], "INCOMPLETE")
                    self.assertEqual(report["result"]["gaps"], ["neighbors", "ports"])
                    self.assertEqual(set(report["result"]["values"]), {"power"})
                    self.assertFalse(report["observed"])
                    self.assertEqual({s["step"] for s in report["steps"] if s["state"] == "skipped"},
                                     {"neighbors", "ports"})

    def test_reject_duplicate_reads_parameters_and_wrong_guards(self):
        with self.assertRaises(Refused):
            registry.compile_plan(TOKENS, self.directory, None)
        for op, original in zip((PEERS, PORTS), HANDLERS, strict=True):
            for a, b in ((op, op), (op, original), (original, op)):
                with self.subTest(first=a, duplicate=b), self.assertRaises(Refused):
                    registry.compile_plan([POWER, f"x:{a}:power", f"y:{b}:power", "r:studio.report:power,x,y"],
                                          self.directory, self.scope)
            for suffix in ("", "=private-r1:power", "=command:power", "=:power", ":power,power"):
                with self.subTest(operation=op, suffix=suffix), self.assertRaises(Refused):
                    registry.compile_plan([POWER, f"x:{op}{suffix}", "r:studio.report:power,x"],
                                          self.directory, self.scope)
            with self.assertRaises(Refused):
                registry.compile_plan(["c:cml-admin.capacity", f"x:{op}:c", "r:studio.report:c,x"],
                                      self.directory, self.scope)

    def test_swamp_evidence_refuses_missing_ssh_calls_removed_guard_or_wrong_source(self):
        report, _ = self.execute("swamp")
        for change in ("call", "guard", "source"):
            candidate, spec = deepcopy(report), deepcopy(self.spec)
            if change == "call":
                candidate["providers"].pop()
            elif change == "guard":
                del spec["graph"]["steps"][1]["when"]
                candidate["definition"] = studio.digest(spec)
            else:
                candidate["scenario"] = "mcp"
            with self.subTest(change=change), self.assertRaises(Refused):
                swamp_evidence._project(candidate, spec, 1, None)


if __name__ == "__main__":
    unittest.main()
