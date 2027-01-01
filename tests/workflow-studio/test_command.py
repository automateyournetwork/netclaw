"""Direct Studio commands over a private fixture library and real Git evaluation trail."""
from contextlib import closing
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import delivery, graph, reporting, reports, session, studio, swamp_graph, timeline
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish
from test_timeline import scheduled

NAME = "private-case"
ARGS = [NAME, "v1", "native", "healthy"]


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.db = self.home / "workflow-studio/library.sqlite"
        self.addCleanup(os.umask, os.umask(0o077))
        self.enter(patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True))
        workspace = self.home / "workspace"
        workspace.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(workspace)
        publish(self.home)
        self.preflight = self.enter(patch.object(session, "preflight", return_value="local"))
        self.record = self.enter(patch.object(session, "record"))
        self.enter(patch.object(delivery, "deliver", side_effect=AssertionError("unexpected model relay")))
        self.schedule = self.enter(patch.object(swamp_graph, "run", side_effect=scheduled))

    def enter(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def runs(self):
        with delivery.library(self.home) as (_, db):
            return [r[0] for r in db.execute("SELECT id FROM runs ORDER BY rowid")]

    def test_both_engines_return_their_own_verified_report_without_a_model(self):
        bindings = set()
        for engine in ("native", "swamp"):
            with self.subTest(engine=engine):
                text = delivery.command(self.home, [NAME, "v1", engine, "healthy"])
                rid = self.runs()[-1]
                report, receipt = delivery.original(self.home, NAME, rid)
                self.assertEqual(report["engine"], engine)
                self.assertEqual(report["origin"], studio.COMMAND_ORIGIN)
                self.assertNotIn("chat_request", report)
                self.assertRegex(report["command_request"], r"^[a-f0-9]{64}$")
                bindings.add(report["command_request"])
                self.assertEqual(text, reports.execute(self.home, ["report", NAME, rid, "--markdown"]))
                self.assertIn("Direct Studio command. No model turn to measure.", text)
                self.record.assert_called_with("local", "run", rid, receipt, report["status"])
        self.assertEqual(len(bindings), 2)
        self.assertEqual(len(self.runs()), 2)
        self.schedule.assert_called_once()
        usage = timeline.execute(self.home, ["usage", NAME, "v1", "2"])
        for engine in ("native", "swamp"):
            self.assertIn(engine + " · 0 measured · 1 direct · 0 unknown", usage)

    def test_explicit_saved_target_local_workspace_and_operator_required(self):
        with patch.object(studio, "execute") as execute:
            for args in (ARGS[:-1], ARGS + ["extra"], [NAME, "latest", "native", "healthy"],
                         [NAME, "v2", "native", "healthy"], [NAME, "v1", "native", "auto"]):
                with self.subTest(args=args), self.assertRaises(Refused):
                    delivery.command(self.home, args)
            with patch.dict(os.environ, N2N_PROTECTED_OPERATIONS="1"), self.assertRaises(Refused):
                delivery.command(self.home, ARGS)
            os.chdir(self.home)
            with self.assertRaisesRegex(Refused, "workspace"):
                delivery.command(self.home, ARGS)
            execute.assert_not_called()

    def test_definition_changed_after_selection_is_refused_before_dispatch(self):
        selected = delivery.target(self.home, ["run", *ARGS])
        with closing(sqlite3.connect(self.db)) as db, db:
            raw, = db.execute("SELECT spec FROM compositions WHERE version=1").fetchone()
            changed = dict(json.loads(raw), engine="swamp")
            db.execute("UPDATE compositions SET spec=?,sha=? WHERE version=1",
                       (json.dumps(changed), studio.digest(changed)))
        with patch.object(delivery, "target", return_value=selected), self.assertRaisesRegex(Refused, "definition"):
            delivery.command(self.home, ARGS)
        self.preflight.assert_not_called()
        self.assertEqual(self.runs(), [])

    def test_old_same_target_receipt_cannot_answer_a_fresh_command(self):
        delivery.command(self.home, ARGS)
        rid, = self.runs()
        old = delivery.receipt(self.home, NAME, rid)
        with patch.object(studio, "execute", return_value=old) as execute, self.assertRaises(Refused):
            delivery.command(self.home, ARGS)
        execute.assert_called_once()
        self.assertEqual(self.runs(), [rid])

    def test_wrong_commit_with_current_operation_is_refused_without_retry(self):
        execute = studio.execute

        def mismatched(*args, **kwargs):
            output = execute(*args, **kwargs)
            return output.rsplit("GAIT commit ", 1)[0] + studio.receipt_line("0" * 40, self.runs()[0])

        with patch.object(studio, "execute", side_effect=mismatched) as dispatch, self.assertRaises(Refused):
            delivery.command(self.home, ARGS)
        dispatch.assert_called_once()
        self.assertEqual(len(self.runs()), 1)

    def test_failed_gait_preflight_prevents_dispatch(self):
        self.preflight.side_effect = Refused("No active GAIT session")
        with patch.object(graph, "run") as dispatch, self.assertRaises(Refused):
            delivery.command(self.home, ARGS)
        dispatch.assert_not_called()
        self.record.assert_not_called()
        self.assertEqual(self.runs(), [])

    def test_postcommit_gait_failure_keeps_one_recoverable_run(self):
        self.record.side_effect = Refused("Branch changed")
        with self.assertRaisesRegex(Refused, "committed.*Check history"):
            delivery.command(self.home, ARGS)
        self.record.assert_called_once()
        rid, = self.runs()
        self.assertIn(rid, timeline.execute(self.home, ["history", NAME]))
        self.assertIn(rid, reports.execute(self.home, ["report", NAME, rid]))

    def test_direct_evaluation_rejects_import_and_conflicting_chat_measurements(self):
        delivery.command(self.home, ARGS)
        rid, = self.runs()
        trace = self.home / "agents/main/agent/codex-home/sessions/rollout-private.jsonl"
        trace.parent.mkdir(parents=True)
        trace.touch()
        reconcile = runpy.run_path(str(ROOT / "scripts/workflow-usage.py"))["reconcile"]
        with self.assertRaisesRegex(Refused, "no model turn"):
            reconcile(self.home, rid, trace)
        for source, counters in ((reports.usage, dict.fromkeys(reporting.USAGE, 1)),
                                 (reports.fidelity, dict.fromkeys(reporting.CHAT, True))):
            with self.subTest(source=source), patch.object(source, "verified", return_value=counters), \
                    self.assertRaisesRegex(Refused, "cannot carry model measurements"):
                reports.execute(self.home, ["report", NAME, rid])


if __name__ == "__main__":
    unittest.main()
