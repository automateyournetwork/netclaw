"""Schedule review and claimed-slot execution use private fixture and GAIT stores."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import controller, delivery, graph, mcp_lab, reports, schedule_run, session, studio
from workflow_studio import subnet_provider, swamp_graph, timeline
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish
from test_timeline import scheduled

ARGS = ["private-case", "v1", "native", "healthy"]
SLOT = "2026-12-30T07:00:00Z"


class ScheduleRunTests(unittest.TestCase):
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
        self.job = str(uuid.uuid4())
        self.sha = schedule_run.validate(self.home, ARGS)
        self.enter(patch.object(session, "preflight", return_value="local"))
        self.record = self.enter(patch.object(session, "record"))
        self.enter(patch.object(delivery, "deliver", side_effect=AssertionError("unexpected model relay")))

    def enter(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def save(self, name, steps):
        draft = studio.execute(self.home, f"compose draft-ops {name} new native {steps}")
        studio.execute(self.home, f"compose save {name} " + re.search(r"Review ([a-f0-9]{16})", draft)[1])

    def test_both_engines_bind_schedule_to_evaluation_and_reuse_verified_readers(self):
        with patch.object(swamp_graph, "run", side_effect=scheduled) as scheduler:
            for engine in ("native", "swamp"):
                args = [*ARGS[:2], engine, "healthy"]
                job = str(uuid.uuid4())
                report, ref = schedule_run.dispatch(self.home, args, self.sha, job, SLOT)
                rid = report["run"]
                self.assertEqual((report, ref), delivery.original(self.home, ARGS[0], rid))
                self.assertEqual(report["schedule"], {"id": job, "slot": SLOT})
                self.assertEqual(report["engine"], engine)
                self.assertEqual(report["origin"], studio.COMMAND_ORIGIN)
                self.assertNotIn("chat_request", report)
                self.assertIn(ref, reports.execute(self.home, ["report", ARGS[0], rid]))
                self.record.assert_called_with("local", "run", rid, ref, report["status"])
            scheduler.assert_called_once()
        for verb in ("history", "usage"):
            rows = timeline.execute(self.home, [verb, ARGS[0]])
            self.assertEqual(rows.count("scheduled · no model"), 2)
            self.assertIn(f"slot {SLOT} · schedule {job}", rows)
            self.assertNotIn("direct command · no model", rows)
        self.assertIn("swamp · 0 measured · 1 direct · 0 unknown", rows)
        self.assertNotIn("schedule", json.loads(reports.execute(self.home, ["report", ARGS[0], rid, "--json"])))
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE runs SET report=json_remove(report,'$.schedule') WHERE id=?", (rid,))
        with self.assertRaises(Refused):
            delivery.original(self.home, ARGS[0], rid)

    def test_review_is_read_only_and_checks_source_version_and_plan(self):
        before = self.db.read_bytes()
        with patch.object(graph, "run") as dispatch, patch.object(studio.gait, "emit") as audit:
            for args in (ARGS[:-1], [ARGS[0], "latest", *ARGS[2:]], [ARGS[0], "v2", *ARGS[2:]],
                         [*ARGS[:2], "default", "healthy"], [*ARGS[:3], "ops"], [*ARGS[:3], "cml"],
                         [*ARGS[:3], "mcp"]):
                with self.subTest(args=args), self.assertRaises(Refused):
                    schedule_run.validate(self.home, args)
            with patch.object(graph, "compile_plan", return_value={}), self.assertRaises(Refused):
                schedule_run.validate(self.home, ARGS)
            self.assertEqual(schedule_run.validate(self.home, ARGS), self.sha)
            dispatch.assert_not_called()
            audit.assert_not_called()
        self.assertEqual(before, self.db.read_bytes())

    def test_reviewed_operations_check_pins_and_support_compact_direct_execution(self):
        args = ["summary", "v1", "native", "ops"]
        value = dict(kind="subnet", cidr="192.0.2.0/24")
        with patch.object(subnet_provider, "binding", return_value="a"*64) as binding, \
                patch.object(subnet_provider, "read", return_value=value) as read:
            self.save(args[0], "local ip:subnet-calculator.summary=192.0.2.0/24 out:studio.report:ip")
            sha = schedule_run.validate(self.home, args)
            with self.assertRaises(Refused):
                schedule_run.validate(self.home, [*args[:3], "healthy"])
            read.assert_not_called()
            report, _ = schedule_run.dispatch(self.home, args, sha, self.job, SLOT)
            self.assertEqual(report["chat_format"], "compact-v1")
            self.assertEqual(report["schedule"], {"id": self.job, "slot": SLOT})
            binding.return_value = "b"*64
            with self.assertRaises(Refused):
                schedule_run.dispatch(self.home, args, sha, self.job, "2026-12-31T07:00:00Z")
            read.assert_called_once()

    def test_one_use_snapshot_is_ineligible_even_when_saved(self):
        with patch.object(mcp_lab, "scope", return_value={"routers": ["R1"], "mcp": "a"*64}), \
                patch.object(controller, "verify"):
            self.save("baseline", "R1 s:cml-lab-lifecycle.status x:pyats-state-compare.snapshot=first:s "
                      "out:studio.report:s,x")
            with self.assertRaisesRegex(Refused, "snapshot"):
                schedule_run.validate(self.home, ["baseline", "v1", "native", "ops"])

    def test_invalid_occurrence_and_changed_approval_refused_before_execution(self):
        with patch.object(studio, "execute") as dispatch:
            for job, slot in (("not-an-id", SLOT), (self.job, "2026-02-30T07:00:00Z"),
                              (self.job, "2026-12-30T07:00:00"), (self.job, SLOT + "\n")):
                with self.subTest(job=job, slot=slot), self.assertRaises(Refused):
                    schedule_run.dispatch(self.home, ARGS, self.sha, job, slot)
            with self.assertRaises(Refused):
                schedule_run.dispatch(self.home, ARGS, "0"*64, self.job, SLOT)
            dispatch.assert_not_called()

    def test_definition_is_rechecked_under_the_execution_lock(self):
        original = studio.execute

        def changed(*args, **kwargs):
            with closing(sqlite3.connect(self.db)) as db, db:
                raw, = db.execute("SELECT spec FROM compositions WHERE version=1").fetchone()
                spec = dict(json.loads(raw), engine="swamp")
                db.execute("UPDATE compositions SET spec=?,sha=? WHERE version=1",
                           (json.dumps(spec), studio.digest(spec)))
            return original(*args, **kwargs)

        with patch.object(studio, "execute", side_effect=changed), patch.object(graph, "run") as dispatch:
            with self.assertRaisesRegex(Refused, "definition"):
                schedule_run.dispatch(self.home, ARGS, self.sha, self.job, SLOT)
            dispatch.assert_not_called()

    def test_old_receipt_cannot_answer_a_new_slot(self):
        report, _ = schedule_run.dispatch(self.home, ARGS, self.sha, self.job, SLOT)
        old = delivery.receipt(self.home, ARGS[0], report["run"])
        with patch.object(studio, "execute", return_value=old) as dispatch, self.assertRaises(Refused):
            schedule_run.dispatch(self.home, ARGS, self.sha, self.job, "2026-12-31T07:00:00Z")
        dispatch.assert_called_once()

    def test_unconfirmed_gait_logging_does_not_retry(self):
        self.record.side_effect = Refused("Branch changed")
        with self.assertRaisesRegex(Refused, "committed.*Check history"):
            schedule_run.dispatch(self.home, ARGS, self.sha, self.job, SLOT)
        self.record.assert_called_once()
        with delivery.library(self.home) as (_, db):
            (rid,), = db.execute("SELECT id FROM runs").fetchall()
        report, _ = delivery.original(self.home, ARGS[0], rid)
        self.assertEqual(report["schedule"], {"id": self.job, "slot": SLOT})


if __name__ == "__main__":
    unittest.main()
