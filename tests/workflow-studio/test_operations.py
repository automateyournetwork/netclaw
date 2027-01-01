"""Offline operation contracts and chat admission. All external reads are mocked."""
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import controller, graph, mcp_lab, registry, state_mcp, studio, subnet_provider, swamp_graph
from workflow_studio.bgp import Refused

LOCAL = "ip:subnet-calculator.summary=192.0.2.0/24 out:studio.report:ip"
STATUS = "s:cml-lab-lifecycle.status"
CHECK = STATUS + " d:pyats-state-compare.compare=before:s out:studio.report:s,d"
SCOPE = dict(routers=["R1", "R2"], mcp="test", binding={"lab": "offline"})
PIN = "a"*64


class OperationsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))
        self.scope = self.stub(mcp_lab, "scope", SCOPE)
        self.verify = self.stub(controller, "verify")
        self.control = self.stub(controller, "read", dict(kind="status", state="STARTED", booted=2, routers=2))
        self.device = self.stub(mcp_lab, "read")
        self.pin = self.stub(state_mcp, "pin", PIN)
        self.capture = self.stub(state_mcp, "capture", dict(kind="snapshot", devices=2, digest=PIN))
        self.compare = self.stub(state_mcp, "compare", dict(kind="comparison", devices=2, changed=0,
                                changes=0, errors=0, unknown=0, truncated=False, digest="b"*64))
        self.binding = self.stub(subnet_provider, "binding", PIN)
        self.subnet = self.stub(subnet_provider, "read", dict(kind="subnet", cidr="192.0.2.0/24"))
        self.swamp = self.stub(swamp_graph, "run")

    def stub(self, module, name, value=None):
        mock = patch.object(module, name, autospec=True, return_value=value)
        self.addCleanup(mock.stop)
        return mock.start()

    def spec(self, text=CHECK):
        tokens = text.split()
        return dict(tokens=tokens, scope=SCOPE, graph=registry.compile_plan(tokens, self.home, SCOPE))

    def chat(self, command):
        return studio.execute(self.home, "compose " + command)

    def test_contracts_and_distinct_local_inputs(self):
        text = LOCAL.replace("out:studio.report:ip", "v6:subnet-calculator.summary=2001:DB8::/64 out:studio.report:v6,ip")
        plan = registry.compile_plan(text.split(), self.home, None)
        self.assertEqual(plan["schema"], registry.SCHEMA)
        self.assertEqual(plan["steps"][1]["argument"], "2001:db8::/64")
        self.assertEqual(set(plan["inputs"]), {"ip", "v6"})
        self.assertEqual(set(plan["pins"]), {"subnet-calculator"})
        self.assertIn("subnet_provider.py", plan["sources"])
        self.assertFalse(plan["controllerPins"])
        self.subnet.assert_not_called()

    def test_unreviewed_operations_arguments_and_dependencies_refused(self):
        for text in (
            "x:cml-lab-lifecycle.start out:studio.report:x",
            "x:pyats-routing.bgp out:studio.report:x",
            "x:cml-admin.capacity d:pyats-routing.bgp:x out:studio.report:x,d",
            STATUS + " x:cml-admin.capacity:s out:studio.report:s,x",
            STATUS + " x:cml-lab-lifecycle.status out:studio.report:x,s",
            STATUS + " s:cml-admin.capacity out:studio.report:s",
            CHECK.replace("=before", "=../before"), CHECK.replace("=before", ""),
            CHECK.replace("status", "status=R1"), CHECK.replace("status", "status:r"),
            CHECK.replace("report:s,d", "report:s"), CHECK.replace("report:s,d", "report:s,d,d"),
            CHECK.replace(":s out:", ":s,s out:"), CHECK + " x:cml-admin.capacity",
            CHECK.replace("out:studio.report:s,d", "x:pyats-state-compare.snapshot=new:s out:studio.report:s,d,x"),
            LOCAL,
        ):
            with self.subTest(text=text), self.assertRaises(Refused):
                self.spec(text)
        for text in (CHECK, LOCAL.replace(".0/24", ".1/24"), LOCAL.replace("/24", "/24:s")):
            with self.subTest(local=text), self.assertRaises(Refused):
                registry.compile_plan(text.split(), self.home, None)
        self.control.assert_not_called()
        self.capture.assert_not_called()
        self.device.assert_not_called()

    def test_recompile_checks_provider_source_catalog_and_contract_pins(self):
        spec = self.spec()
        registry.validate(spec, self.home)
        self.verify.assert_called_once_with(self.home, SCOPE)
        for replacement in (patch.object(registry, "_sources", return_value={}),
                            patch.object(registry, "_pin", return_value="f"*64),
                            patch.dict(controller.PINS, {"other": "e"*64})):
            with replacement, self.assertRaises(Refused):
                registry.validate(spec, self.home)
        spec["graph"]["steps"][1]["contract"]["effect"] = "write"
        with self.assertRaises(Refused):
            registry.validate(spec, self.home)

    def test_ready_requires_each_step_once_and_exact_baseline(self):
        d = registry.OperationDispatch(self.spec(), self.home, lambda *_: None)
        for label in ("unknown", "d", "out"):
            with self.assertRaises(Refused):
                d.step(label)
        d.step("s")
        with self.assertRaises(Refused):
            d.step("out")
        d.step("d")
        d.step("out")
        for label in ("s", "d", "out"):
            with self.assertRaises(Refused):
                d.step(label)
        self.compare.assert_called_once_with(self.home, SCOPE, "before", PIN, d.providers)
        self.assertEqual(d.finish()["status"], "HEALTHY")

    def test_ready_capture_and_bgp_use_selected_scope_without_fixture_fallback(self):
        text = CHECK.replace(".compare=", ".snapshot=").replace(
            "out:studio.report:s,d", "b:pyats-routing.bgp:s out:studio.report:s,d,b")
        self.device.return_value = dict(kind="peers", unknown=0, down=1, missing=0, zero=0)
        report = registry.run(self.spec(text), self.home, "native", "run", lambda *_: None)
        self.assertEqual(report["status"], "WARNING")
        self.assertEqual(report["result"]["alerts"], ["b"])
        self.capture.assert_called_once_with(self.home, SCOPE, "before", report["providers"])
        self.device.assert_called_once_with(self.home, SCOPE, "pyats-routing.bgp", report["providers"],
                                            report["observed"], None)
        self.pin.assert_not_called()
        self.compare.assert_not_called()

    def test_wrong_result_kind_or_swamp_omission_cannot_produce_report(self):
        self.compare.return_value = dict(kind="status")
        with self.assertRaises(Refused):
            registry.run(self.spec(), self.home, "native", "run", lambda *_: None)
        self.swamp.return_value = "mock-swamp", "c"*64
        with self.assertRaises(Refused):
            registry.run(self.spec(), self.home, "swamp", "run", lambda *_: None)

    def test_stopped_or_partial_never_reads_devices_or_captures(self):
        for state, count in (("STOPPED", 0), ("STARTED", 1), ("STARTING", 2)):
            self.control.return_value.update(state=state, booted=count)
            for operation in ("compare", "snapshot"):
                text = CHECK.replace(".compare=", "." + operation + "=").replace(
                    "out:studio.report:s,d", "b:pyats-routing.bgp:s out:studio.report:s,d,b")
                with self.subTest(state=state, operation=operation):
                    report = registry.run(self.spec(text), self.home, "native", "run", lambda *_: None)
                    self.assertEqual(report["status"], "INCOMPLETE")
                    self.assertEqual(set(report["result"]["gaps"]), {"d", "b"})
                    self.assertEqual(set(report["result"]["values"]), {"s"})
                    self.assertEqual({x["step"] for x in report["steps"] if x["state"] == "skipped"}, {"d", "b"})
        self.compare.assert_not_called()
        self.capture.assert_not_called()
        self.device.assert_not_called()

    def test_swamp_guard_and_skip_evidence_are_independently_enforced(self):
        self.control.return_value.update(state="STOPPED", booted=0)
        d = registry.OperationDispatch(self.spec(), self.home, lambda *_: None)
        jobs = swamp_graph.compile_workflow(list(d.nodes.values()), "run")["jobs"]
        self.assertIn('!data.latest("netclaw-step", "step-s").attributes.ready', jobs[1]["steps"][0]["guard"])
        d.step("s")
        with self.assertRaises(Refused):
            d.step("d")
        d.step("out")
        self.assertEqual(d.finish()["gaps"], ["d"])
        jobs = [dict(name=k, status="succeeded", steps=[dict(name=k, status="succeeded")]) for k in d.nodes]
        h = dict(id="external", workflowId="run", status="succeeded", inputs={"runRef": "run"}, jobs=jobs)
        skipped = jobs[1]["steps"][0]
        for status in ("succeeded", "skipped"):
            skipped["status"] = status
            with self.assertRaises(Refused):
                swamp_graph.verify(h, "run", "external", d)
        skipped["skipReason"] = dict(kind="guarded", result=True)
        swamp_graph.verify(h, "run", "external", d)
        self.compare.assert_not_called()

    def test_capacity_samples_do_not_change_comparable_result(self):
        self.control.return_value = dict(kind="capacity", healthy=True, eligible=False,
                                         free_mib=4000, cpu_percent=45, load1=0.5)
        spec = self.spec("c:cml-admin.capacity out:studio.report:c")
        first = registry.run(spec, self.home, "native", "run1", lambda *_: None)
        self.control.return_value.update(cpu_percent=53)
        second = registry.run(spec, self.home, "native", "run2", lambda *_: None)
        self.assertEqual(first["status"], "WARNING")
        self.assertEqual(first["result"], second["result"])
        self.assertNotEqual(first["samples"], second["samples"])

    def test_change_and_incomplete_together_preserve_both_signals(self):
        self.compare.return_value.update(changed=1, changes=1, truncated=True)
        result = registry.run(self.spec(), self.home, "native", "run", lambda *_: None)["result"]
        self.assertEqual(result["status"], "INCOMPLETE")
        self.assertEqual(result["alerts"], ["d"])
        self.assertEqual(result["gaps"], ["d"])

    def test_chat_local_save_rerun_with_mock_swamp_and_verified_receipt(self):
        def mock_runner(dispatch, operation, directory):
            dispatch.step("ip")
            dispatch.step("out")
            return "mock-swamp", "c"*64

        self.swamp.side_effect = mock_runner
        draft = self.chat("draft-ops site new native local " + LOCAL)
        review = re.search(r"Review ([a-f0-9]{16})", draft)[1]
        self.assertIn(PIN, draft)
        with self.assertRaises(Refused):
            self.chat("save site " + ("0"*16 if review != "0"*16 else "1"*16))
        self.chat("save site " + review)
        for source in ("", "healthy", "cml", "mcp"):
            with self.subTest(source=source), self.assertRaises(Refused):
                self.chat("run site v1 native " + source)
        self.subnet.assert_not_called()
        native = self.chat("run site v1 native ops")
        swamp = self.chat("rerun site v1 swamp ops")
        self.assertEqual(re.search(r"report ([a-f0-9]{64})", native)[1],
                         re.search(r"report ([a-f0-9]{64})", swamp)[1])
        self.assertIn("Swamp run mock-swamp", self.chat("receipt site"))
        self.assertEqual(self.chat("history site").count(" · ops · HEALTHY"), 2)
        self.scope.assert_not_called()
        self.verify.assert_not_called()
        self.assertEqual(self.subnet.call_count, 2)
        self.binding.return_value = "d"*64
        with self.assertRaises(Refused):
            self.chat("rerun site v1 native ops")
        self.assertEqual(self.subnet.call_count, 2)

    def test_chat_router_scope_and_baseline_drift(self):
        for routers in ("R1,R1", "R1,R2,R3,R4,R5,R6,R7", "../R1"):
            with self.subTest(routers=routers), self.assertRaises(Refused):
                self.chat(f"draft-ops lab new native {routers} {CHECK}")
        self.scope.assert_not_called()
        with self.assertRaisesRegex(Refused, "No verified capture receipt"):
            self.chat("draft-ops lab new native R1,R2 " + CHECK)
        baseline = self.chat("draft-ops baseline new native R1,R2 " + CHECK.replace(".compare=", ".snapshot="))
        self.chat("save baseline " + re.search(r"Review ([a-f0-9]{16})", baseline)[1])
        self.chat("run baseline v1 native ops")
        draft = self.chat("draft-ops lab new native R1,R2 " + CHECK)
        review = re.search(r"Review ([a-f0-9]{16})", draft)[1]
        self.pin.return_value = "d"*64
        with self.assertRaises(Refused):
            self.chat("save lab " + review)
        self.pin.return_value = PIN
        self.chat("save lab " + review)
        self.assertIn(PIN, self.chat("run lab v1 native ops"))
        self.assertIn(PIN, self.chat("receipt lab"))
        self.pin.return_value = "d"*64
        with self.assertRaises(Refused):
            self.chat("rerun lab v1 swamp ops")
        self.swamp.assert_not_called()
        self.compare.assert_called_once()

    def test_failed_swamp_capture_cannot_authorize_comparison(self):
        def after_capture(dispatch, operation, directory):
            dispatch.step("s")
            dispatch.step("d")
            raise Refused("Unverified Swamp run identity or inputs.")

        self.swamp.side_effect = after_capture
        baseline = self.chat("draft-ops baseline new swamp R1,R2 " + CHECK.replace(".compare=", ".snapshot="))
        self.chat("save baseline " + re.search(r"Review ([a-f0-9]{16})", baseline)[1])
        with self.assertRaisesRegex(Refused, "Unverified Swamp run"):
            self.chat("run baseline v1 swamp ops")
        self.capture.assert_called_once()
        with self.assertRaisesRegex(Refused, "No verified capture receipt"):
            self.chat("draft-ops lab new native R1,R2 " + CHECK)
        self.compare.assert_not_called()

    def test_fixture_compositions_cannot_be_upgraded_to_ops_by_run_argument(self):
        draft = self.chat("draft old new native m:pyats-health-check.memory a:studio.assess:m:60 out:studio.report:a")
        self.chat("save old " + re.search(r"Review ([a-f0-9]{16})", draft)[1])
        with self.assertRaises(Refused):
            self.chat("run old v1 native ops")
        self.assertIn("SYNTHETIC healthy", self.chat("run old v1 native healthy"))
        self.control.assert_not_called()
        self.device.assert_not_called()


if __name__ == "__main__":
    unittest.main()
