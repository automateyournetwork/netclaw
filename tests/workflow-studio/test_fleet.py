"""Offline projections and admission tests. These tests never contact a controller."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import composer, controller, fleet, fleet_mcp, graph, mcp_lab, onboarding, registry
from workflow_studio.bgp import Refused

SCOPE = dict(routers=["R1", "R2"], binding={}, mcp="private")
STEPS = ("power:cml-lab-lifecycle.status peers:pyats-parallel-ops.bgp:power "
         "images:pyats-upgrade-readiness.images:power load:pyats-platform-health.resources:power "
         "r:studio.report:power,peers,images,load")


def bgp(**states):
    return {"vrf": {"default": {"neighbor": {
        addr: {"address_family": {"": {"state_pfxrcd": state}}} for addr, state in states.items()}}}}


def image(name, version="17.12.1"):
    return {"version": {"version": version, "system_image": name}}


class FleetTests(unittest.TestCase):
    def test_reports_zero_down_and_unknown_without_device_details(self):
        value = fleet.peers({"R1": bgp(**{"192.0.2.1": "Active", "192.0.2.2": 0, "192.0.2.3": "3"}),
                             "R2": bgp(), "R3": bgp(**{"192.0.2.4": True}),
                             "R4": bgp(**{"192.0.2.1": "Idle", "192.0.2.2": "invalid"})})
        self.assertEqual(value, dict(kind="fleetbgp", devices=4, established=2, zero=1, down=1, empty=1, unknown=2))
        verdict = registry.summarize({"a": value}, [])
        self.assertEqual((verdict["status"], verdict["alerts"], verdict["gaps"]), ("INCOMPLETE", ["a"], ["a"]))
        self.assertEqual(registry.summarize({"a": dict(value, empty=0, unknown=0)}, [])["status"], "WARNING")

    def test_virtual_images_are_counted_and_unknown_images_leave_a_gap(self):
        rows = dict(R1=image("unix:/iol"), R2=image("flash:packages.conf"),
                    R3=image("bootflash:/device.bin", "17.9.1"), R4=image("unknown"))
        result = fleet.images(rows)
        self.assertEqual(result, dict(kind="images", devices=4, distinct_versions=2,
                                      bundle=1, packages=1, virtual=1, other=1))
        self.assertEqual(registry.summarize({"check": result}, [])["gaps"], ["check"])
        rows.pop("R4")
        self.assertEqual(registry.summarize({"check": fleet.images(rows)}, [])["status"], "WARNING")
        for row in (image("C:\nunsafe"), image(1), image("x.bin", "unknown")):
            with self.assertRaises(Refused):
                fleet.images({"R1": row})

    def test_percentages_use_separate_fleet_maxima_and_round_memory_up(self):
        cpu = {"R1": dict(five_min_cpu=75), "R2": dict(five_min_cpu=7)}
        mem = {"R1": dict(processor_pool=dict(total=100, free=40, used=60)),
               "R2": dict(processor_pool=dict(total=1000, free=249, used=751))}
        with patch.object(fleet_mcp, "collect", side_effect=[cpu, mem]) as collect:
            result = fleet.read(ROOT, SCOPE, fleet.RESOURCES, [])
        self.assertEqual([c.args[2] for c in collect.call_args_list], list(fleet.COMMANDS[fleet.RESOURCES]))
        self.assertEqual(result, dict(kind="resources", devices=2, cpu_max=75, memory_max=76))
        self.assertEqual(registry.summarize({"a": result}, [])["status"], "WARNING")
        self.assertEqual(registry.summarize({"a": dict(result, memory_max=75)}, [])["status"], "HEALTHY")

    def test_scope_must_be_complete_and_invalid_first_batch_stops_second(self):
        with patch.object(fleet_mcp, "collect", return_value={"R1": {}}) as collect:
            with self.assertRaises(Refused):
                fleet.read(ROOT, SCOPE, fleet.RESOURCES, [])
            self.assertEqual(collect.call_count, 1)
        with patch.object(fleet_mcp, "collect") as collect:
            with self.assertRaises(Refused):
                fleet.read(ROOT, SCOPE, "pyats-parallel-ops.arbitrary", [])
            collect.assert_not_called()

    def plan(self, text=STEPS, scope=SCOPE):
        return registry.compile_plan(text.split(), ROOT, scope)

    def test_scope_arguments_and_unsupported_readiness_requirements(self):
        for text in (STEPS.replace(".bgp:power", ".bgp"), STEPS.replace(".bgp:power", ".bgp=x:power"),
                     STEPS.replace(".images:power", ".images:peers"), STEPS.replace(".resources", ".fans"),
                     STEPS.replace("pyats-upgrade-readiness.images", "pyats-license-status.review")):
            with self.subTest(text=text), self.assertRaises(Refused):
                self.plan(text)
        with self.assertRaises(Refused):
            self.plan(scope=None)

    def test_preview_and_review_bind_adapter_and_exact_scope(self):
        plan = self.plan()
        self.assertTrue({"fleet_provider.py", "fleet_mcp.py", "fleet.py", "mcp_provider.py"} <= set(plan["sources"]))
        spec = dict(name="fabric", tokens=STEPS.split(), version=1, engine="swamp", graph=plan, scope=SCOPE)
        preview = composer.preview(spec, True)
        self.assertIn("4 device reads", preview)
        self.assertIn("up to 2 at once", preview)
        self.assertIn("show ip bgp summary", preview)
        with patch.object(controller, "verify") as verify:
            registry.validate(spec, ROOT)
            verify.assert_called_once()
            spec["graph"]["sources"]["fleet_provider.py"] = "0" * 64
            with self.assertRaises(Refused):
                registry.validate(spec, ROOT)

    def test_no_fleet_read_when_a_router_is_not_ready(self):
        spec = dict(graph=self.plan(), scope=SCOPE)
        with patch.object(controller, "read", return_value=dict(kind="status", state="STARTED", booted=1, routers=2)), \
                patch.object(fleet_mcp, "collect") as collect:
            report = registry.run(spec, ROOT, "native", "operation", lambda *_: None)
            self.assertEqual(report["status"], "INCOMPLETE")
            self.assertEqual(report["result"]["gaps"], ["peers", "images", "load"])
            collect.assert_not_called()

    def test_all_commands_are_covered_once_and_contracts_are_ops_only(self):
        commands = [cmd for cmds in fleet.COMMANDS.values() for cmd in cmds]
        self.assertCountEqual(commands, fleet_mcp.COMMANDS)
        catalog = onboarding.bindings()
        for op in fleet.COMMANDS:
            skill = op.split(".")[0]
            matches = [x for x in catalog[skill] if x["operation"] == op]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0]["source"], "ops")
            self.assertEqual(matches[0]["tools"], [mcp_lab.LIST, fleet_mcp.MULTI])
            self.assertNotIn(op, graph.MCP_LIVE)


if __name__ == "__main__":
    unittest.main()
