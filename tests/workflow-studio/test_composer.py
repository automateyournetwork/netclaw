"""Synthetic composition contracts. No Swamp, network or live agent needed."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import bgp, cml, graph, studio, swamp_graph
from workflow_studio.bgp import Refused

EDGE = ("p:pyats-routing.bgp c:pyats-health-check.cpu a:studio.assess:p,c:75 "
        "r:studio.report:a x:pyats-troubleshoot.explain:r")
MEMORY = "m:pyats-health-check.memory a:studio.assess:m:60 r:studio.report:a"
LAB = ("n:cml-node-operations.booted p:pyats-routing.bgp a:studio.assess:n,p:75 "
       "r:studio.report:a x:pyats-troubleshoot.explain:r")


class GraphTests(unittest.TestCase):
    def test_chat_threshold_forms_compile_identically(self):
        self.assertEqual(graph.compile_plan(EDGE.split()),
                         graph.compile_plan(EDGE.replace("p,c:75", "p,c=75").split()))
        with self.assertRaises(Refused):
            graph.compile_plan(EDGE.replace("p,c:75", "p,c=75=80").split())

    def test_catalog_selectable(self):
        for key in graph.catalog():
            with self.subTest(skill=key):
                plan = graph.compile_plan(["s:" + key])
                self.assertIn(key, plan["pins"])
                self.assertTrue(plan["blockers"])
        self.assertIn("pyats-routing.bgp", graph.search("pyats-routing"))

    def test_invalid_compositions(self):
        for tokens in ("a:fake.run", "a:pyats-routing.sh", "bad;cmd:pyats-routing.bgp",
                       EDGE.replace("p,c", "c,c"), EDGE.replace("p,c", "p,x"),
                       EDGE.replace(":75", ":101"), EDGE.replace("report:a", "report:p"),
                       EDGE.replace("c:pyats", "p:pyats"), EDGE.replace("p,c", "p"),
                       EDGE.replace("explain:r", "explain:a"), " ".join([EDGE]*4)):
            with self.subTest(tokens=tokens), self.assertRaises(Refused):
                graph.compile_plan(tokens.split())

    def test_dependency_order_and_guard(self):
        plan = graph.compile_plan(EDGE.split())
        d = graph.Dispatch(plan, "healthy", lambda *_: None)
        with self.assertRaises(Refused):
            d.step("a")
        for step in ["c", "p", "a", "r"]:
            d.step(step)
        for step in ["r", "x", "bogus"]:
            with self.assertRaises(Refused):
                d.step(step)
        self.assertEqual(d.finish()["status"], "HEALTHY")
        self.assertEqual(d.trace[-1]["state"], "skipped")

    def test_bridge_rejects_foreign_runs_and_extra_arguments(self):
        dispatcher = graph.Dispatch(graph.compile_plan(EDGE.split()), "healthy", lambda *_: None)
        for message in (dict(runRef="foreign", step="p"),
                        dict(runRef="current", step="p", command="anything"),
                        dict(runRef="current", step="a")):
            client, server = socket.socketpair()
            with client, server, self.assertRaises(Refused):
                client.sendall((json.dumps(message) + "\n").encode())
                swamp_graph.send_step(server, dispatcher, "current")
        self.assertEqual(dispatcher.outputs, {})

    def test_untrusted_extension_never_launches(self):
        with patch.object(swamp_graph.shutil, "which", return_value="swamp"), patch.object(
                swamp_graph, "EXT_SHA256", "0"*64), patch.object(swamp_graph.subprocess, "run") as worker:
            with self.assertRaisesRegex(Refused, "changed Swamp extension"):
                swamp_graph.run(None, str(uuid.uuid4()), None)
            worker.assert_not_called()

    def test_failure_before_completion(self):
        d = graph.Dispatch(graph.compile_plan(EDGE.split()), "down", lambda *_: None)
        with self.assertRaises(Refused):
            d.finish()

    def test_compiled_edges_and_guards(self):
        nodes = graph.compile_plan(EDGE.split())["steps"]
        wf = swamp_graph.compile_workflow(nodes, str(uuid.uuid4()))
        self.assertEqual(len(wf["jobs"]), 5)
        for job, node in zip(wf["jobs"], nodes):
            self.assertEqual([dep["job"] for dep in job["dependsOn"]], node["after"])
            self.assertEqual(job["steps"][0]["task"]["inputs"]["step"], node["id"])
            if node["id"] != "x":
                self.assertNotIn("guard", job["steps"][0])
        self.assertIn('!data.latest("netclaw-step", "step-r")', wf["jobs"][-1]["steps"][0]["guard"])

    def test_external_evidence(self):
        d = graph.Dispatch(graph.compile_plan(MEMORY.split()), "healthy", lambda *_: None)
        for key in d.nodes:
            d.step(key)
        jobs = [dict(name=k, status="succeeded", steps=[dict(name=k, status="succeeded")]) for k in d.nodes]
        h = dict(id="external", workflowId="run", status="succeeded", inputs={"runRef": "run"}, jobs=jobs)
        swamp_graph.verify(h, "run", "external", d)
        for change in (dict(jobs=jobs[:-1]), dict(id="other"), dict(inputs={}), dict(status="failed")):
            with self.assertRaises(Refused):
                swamp_graph.verify(dict(h, **change), "run", "external", d)
        jobs[0]["steps"][0]["status"] = "skipped"
        with self.assertRaises(Refused):
            swamp_graph.verify(h, "run", "external", d)


class CompositionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = patch.dict(os.environ, {"HOME": str(self.home), "PATH": os.environ["PATH"]}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))

    def ask(self, text):
        return studio.execute(self.home, "compose " + text)

    def draft(self, base="new", tokens=EDGE, engine="native"):
        reply = self.ask(f"draft demo {base} {engine} {tokens}")
        return re.search(r"Review ([a-f0-9]{16})", reply)[1]

    def publish(self):
        self.ask("save demo " + self.draft())

    def test_revision_and_reopen(self):
        old = self.draft()
        new = self.draft(old, MEMORY)
        with self.assertRaises(Refused):
            self.ask("save demo " + old)
        self.ask("save demo " + new)
        update = self.draft("v1")
        self.assertIn("-m:pyats-health-check.memory", self.ask("diff demo v1 draft"))
        self.ask("save demo " + update)
        self.assertIn("+p:pyats-routing.bgp", self.ask("diff demo v1 v2"))
        self.assertIn("3 fixture-bound skills", self.ask("coverage"))
        self.assertIn(MEMORY, self.ask("show demo v1"))
        self.assertIn(EDGE, self.ask("show demo latest"))
        self.assertIn("WARNING", self.ask("run demo v1"))
        self.assertIn("HEALTHY", self.ask("rerun demo v2"))
        with self.assertRaises(Refused):
            self.draft("v1")

    def test_blockers_and_review(self):
        with patch.object(graph, "run") as runner:
            code = self.draft(tokens="msg:slack-report-delivery")
            self.assertIn("Blocked", self.ask("show demo draft"))
            with self.assertRaises(Refused):
                self.ask("save demo " + code)
            with self.assertRaises(Refused):
                self.ask("run demo")
            runner.assert_not_called()

    def test_engines_cannot_fall_back(self):
        self.publish()
        with patch.object(swamp_graph.shutil, "which", return_value=None), patch.object(graph, "evaluate") as step:
            with self.assertRaisesRegex(Refused, "Swamp CLI"):
                self.ask("run demo v1 swamp healthy")
            step.assert_not_called()
        self.assertIn("No runs", self.ask("history demo"))
        self.assertIn("native", self.ask("run demo"))

    def test_receipts_and_legacy(self):
        studio.execute(self.home, "create demo demo")
        studio.execute(self.home, "save demo")
        self.publish()
        reply = self.ask("run demo latest default down")
        self.assertIn("Check peer", reply)
        self.assertIn(reply, self.ask("receipt demo"))
        self.assertIn("unknown usage", self.ask("usage demo"))
        self.assertIn("No runs", studio.execute(self.home, "history demo"))
        self.assertIn("CRITICAL", studio.execute(self.home, "run demo"))
        with closing(sqlite3.connect(self.home / "workflow-studio/library.sqlite")) as db, db:
            db.execute("UPDATE runs SET report='{}' WHERE name='@demo'")
        with self.assertRaises(Refused):
            self.ask("receipt demo")

    def test_fixture_branches(self):
        self.publish()
        for source, status in [("down", "CRITICAL"), ("busy", "WARNING"), ("healthy", "HEALTHY"),
                               ("missing", "CRITICAL"), ("gap", "INCOMPLETE")]:
            value = self.ask("run demo v1 native " + source)
            self.assertIn(status, value)
            self.assertIn("x=skipped" if source in ("gap", "healthy") else "x=succeeded", value)

    def test_changed_pin_stops_run(self):
        self.publish()
        with patch.dict(graph.catalog()["pyats-routing"], {"sha256": "a"*64}):
            with self.assertRaisesRegex(Refused, "content changed"):
                self.ask("run demo")

    def test_no_unknown_source_or_engine(self):
        self.publish()
        with self.assertRaisesRegex(Refused, "compose run"):
            studio.execute(self.home, "run demo v1 swamp healthy")
        for command in ("run demo v0", "run demo v1 other", "run demo v1 native live", "draft demo new"):
            with self.assertRaises(Refused):
                self.ask(command)

    def lab_draft(self):
        with patch.object(cml, "scope", return_value={"test": True}), patch.object(cml, "request") as api:
            reply = self.ask("draft-cml demo new native R1,R2 " + LAB)
            code = re.search(r"Review ([a-f0-9]{16})", reply)[1]
            self.ask("save demo " + code)
            api.assert_not_called()

    def test_cml_separation(self):
        self.lab_draft()
        with patch.object(cml, "request") as api:
            for command in ["run demo", "run demo v1 native healthy",
                            "draft-cml demo v1 native R1,R1 " + LAB,
                            "draft-cml demo v1 native R1,R2 " + EDGE, "draft demo v1 native " + LAB]:
                with self.subTest(command=command), self.assertRaises(Refused):
                    self.ask(command)
            with patch.object(cml, "scope", return_value={"test": False}), self.assertRaises(Refused):
                self.ask("run demo v1 native cml")
            api.assert_not_called()

    def test_cml_requires_explicit_run_source(self):
        self.publish()
        with patch.object(cml, "request") as api, self.assertRaises(Refused):
            self.ask("run demo v1 native cml")
        api.assert_not_called()

    def test_cml_baseline_and_partial_reads(self):
        self.lab_draft()
        first = {"R1": bgp.normalize({"192.0.2.1": 4, "192.0.2.2": 5})}
        later = {"R1": bgp.normalize({"192.0.2.1": 4})}
        with patch.object(cml, "capacity", return_value=2), patch.object(
                cml, "collect", side_effect=[(first, {}), ({}, {"R1": "unknown"}), (later, {})]):
            one = self.ask("run demo latest native cml")
            self.assertIn("READ-ONLY CML", one)
            self.assertIn("Baseline unavailable", one)
            self.assertIn("INCOMPLETE", self.ask("run demo latest native cml"))
            three = self.ask("run demo latest native cml")
            self.assertIn("CRITICAL", three)
            self.assertIn("Baseline " + one.split(" · run ")[1].splitlines()[0], three)
            self.assertIn(three, self.ask("receipt demo"))

    def test_capacity_gate_fails_closed(self):
        self.lab_draft()
        for free, cpu, load in [(100, 0, 0), (8000, 60, 0), (8000, 1, 3.5)]:
            stats = dict(memory=dict(free=free*1048576), cpu=dict(percent=cpu, load=[load]))
            with patch.object(cml, "preflight", return_value=({}, "fake", {})), patch.object(
                    cml, "request", side_effect=[dict(valid=True, status="ok"),
                                                dict(computes={"c": dict(stats=stats)})]), patch.object(
                    cml, "collect") as collector, self.assertRaisesRegex(Refused, "capacity"):
                self.ask("run demo v1 native cml")
            collector.assert_not_called()
