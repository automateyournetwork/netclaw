"""Offline contracts for the optional Genie reducers, without raw device captures."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from workflow_studio.bgp import Refused
from workflow_studio import graph, swamp_graph
from workflow_studio.mcp_metrics import COMMANDS, KINDS, summarize

CPU = "pyats-health-check.cpu"
MEMORY = "pyats-health-check.memory"
CDP = "pyats-topology.cdp"
VERSION = "pyats-health-check.version"


def memory(used, total=100):
    return dict(processor_pool=dict(total=total, used=used, free=total-used),
                lsmi_io_pool=dict(total=100, used=99, free=1))


def cdp(count):
    rows = {str(n): dict(device_id=f"private-node-{n}", local_interface=f"Ethernet0/{n}")
            for n in range(1, count + 1)}
    return dict(cdp=dict(total_entries=count, index=rows))


def release(version):
    return dict(version=dict(version=version, hostname="private-node", chassis_sn="private-serial",
                             version_short="17.12", mac_address="private-mac"))


class MetricTests(unittest.TestCase):
    def test_provider_budget_scales_with_serial_batches_only(self):
        operations = [*graph.MCP_LIVE, graph.ASSESS, graph.REPORT, graph.ADVICE]
        plan = dict(steps=[dict(id=str(i), op=op) for i, op in enumerate(operations)])
        self.assertEqual(swamp_graph.run_budget(graph.Dispatch(plan, "healthy", None)), 90)
        self.assertEqual(swamp_graph.run_budget(graph.Dispatch(plan, "mcp", None)), 45 + 7 * 80)

    def test_live_reads_without_provider_never_use_fixtures(self):
        for scenario, operations in (("cml", graph.LIVE), ("mcp", graph.MCP_LIVE)):
            for op in operations:
                dispatch = graph.Dispatch(dict(steps=[dict(id="x", op=op, after=[])]),
                                          scenario, lambda *args: None)
                with self.subTest(scenario=scenario, op=op), self.assertRaises(Refused):
                    dispatch.step("x")
                self.assertFalse(dispatch.outputs)

    def test_fixed_commands_and_kinds(self):
        self.assertEqual(COMMANDS, {CPU: "show processes cpu", MEMORY: "show processes memory",
                                    CDP: "show cdp neighbors", VERSION: "show version"})
        self.assertEqual(KINDS, {CPU: "cpu", MEMORY: "memory", CDP: "cdp", VERSION: "version"})
        with self.assertRaises(TypeError):
            COMMANDS[CPU] = "show version"
        for op in [None, [], "show processes cpu", CPU + " extra", "pyats-routing.bgp"]:
            with self.subTest(op=op), self.assertRaises(Refused):
                summarize(op, {"R1": {"five_min_cpu": 1}})

    def test_private_inputs_and_errors_do_not_escape(self):
        for op, example in [(CPU, dict(five_min_cpu=10)), (MEMORY, memory(10)),
                            (CDP, cdp(1)), (VERSION, release("17.12.1"))]:
            raw = {"private-router": dict(example, raw="private-raw")}
            before = deepcopy(raw)
            with self.subTest(op=op):
                result = summarize(op, raw)
                self.assertEqual(raw, before)
                self.assertEqual(result["kind"], KINDS[op])
                self.assertTrue(all(type(v) is int for k, v in result.items() if k != "kind"))
                for invalid in [None, {}, [], {"": example}, {"R1": "private-raw"},
                                dict(raw, other={}), {f"R{i}": example for i in range(7)}]:
                    with self.assertRaises(Refused) as failure:
                        summarize(op, invalid)
                    self.assertNotIn("private", str(failure.exception))

    def test_cpu_five_minute_device_maximum(self):
        data = {f"R{i}": dict(five_min_cpu=i, one_min_cpu=98, five_sec_cpu_total=99,
                              sort={"1": dict(five_min_cpu=97.1)}) for i in range(6)}
        self.assertEqual(summarize(CPU, data), dict(kind="cpu", devices=6, maximum=5))
        for boundary in (0, 100):
            self.assertEqual(summarize(CPU, {"R": dict(five_min_cpu=boundary)})["maximum"], boundary)

    def test_cpu_rejects_noninteger_out_of_range_and_partial_data(self):
        for value in (True, None, 1.0, "12", -1, 101):
            with self.subTest(value=value), self.assertRaises(Refused):
                summarize(CPU, {"R1": dict(five_min_cpu=90), "R2": dict(five_min_cpu=value)})
        with self.assertRaises(Refused):
            summarize(CPU, {"R1": dict(core={"0": dict(five_min_cpu=92)})})

    def test_memory_ceiling_preserves_strict_threshold(self):
        for used, expected in [(0, 0), (749, 75), (750, 75), (751, 76), (1000, 100)]:
            with self.subTest(used=used):
                data = {"R1": memory(0), "R2": memory(used, 1000)}
                self.assertEqual(summarize(MEMORY, data), dict(kind="memory", devices=2, maximum=expected))
        # Avoid floating-point rounding around the threshold.
        large = 2**60
        self.assertEqual(summarize(MEMORY, {"R": memory(large//4 + 1, large)})["maximum"], 26)

    def test_memory_rejects_invalid_pool_accounting(self):
        for pool in (None, {}, dict(total=0, used=0, free=0), dict(total=100, used=99, free=9),
                     dict(total=10, used=11, free=-1), dict(total=1, used=True, free=0),
                     dict(total="100", used=10, free=90), dict(total=8, used=4)):
            with self.subTest(pool=pool), self.assertRaises(Refused):
                summarize(MEMORY, {"R1": memory(90), "R2": dict(processor_pool=pool)})

    def test_cdp_counts_directed_entries_and_zero_neighbor_devices(self):
        fabric = {f"R{i}": cdp(count) for i, count in enumerate([4, 4, 2, 2, 2, 2])}
        self.assertEqual(summarize(CDP, fabric),
                         dict(kind="cdp", devices=6, entries=16, devices_without_neighbors=0))
        one = cdp(1)
        one["cdp"]["index"] = {1: one["cdp"]["index"]["1"]}
        data = {"R1": one, "R2": dict(cdp=dict(total_entries=0))}
        self.assertEqual(summarize(CDP, data),
                         dict(kind="cdp", devices=2, entries=1, devices_without_neighbors=1))

    def test_cdp_truncated_or_malformed_tables_are_refused(self):
        for table in [dict(total_entries=1), dict(total_entries=False), dict(total_entries=0, index=[]),
                      dict(total_entries=1, index={"1": dict(device_id="private")}),
                      dict(total_entries=1, index={"2": cdp(1)["cdp"]["index"]["1"]}),
                      dict(total_entries=2, index=cdp(1)["cdp"]["index"])]:
            with self.subTest(table=table), self.assertRaises(Refused):
                summarize(CDP, {"R": dict(cdp=table)})

    def test_version_counts_distinct_releases_without_identifiers(self):
        data = {f"R{i}": release(version) for i, version in enumerate(
            ["17.12.1", "17.12.1,", "17.12.1a", "17.15.20240326:010319"])}
        self.assertEqual(summarize(VERSION, data), dict(kind="version", devices=4, distinct_versions=3))

    def test_version_requires_a_release_identifier(self):
        for invalid in [None, True, "", "unknown", "17", "17.12.1\nprivate", "17." + "1"*100]:
            with self.subTest(invalid=invalid), self.assertRaises(Refused):
                summarize(VERSION, {"R": release(invalid)})
