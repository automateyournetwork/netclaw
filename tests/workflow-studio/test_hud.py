"""Exercise HUD projections using temporary private libraries and real GAIT evaluations."""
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
from workflow_studio import delivery, graph, hud, mcp_lab, reports, schedule_run, session, studio
from workflow_studio import subnet_provider, swamp_graph
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish, sample
from test_timeline import scheduled

NAME = "private-case"


class HudTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.db = self.home / "workflow-studio/library.sqlite"
        self.addCleanup(os.umask, os.umask(0o077))
        env = patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True)
        env.start()
        self.addCleanup(env.stop)
        workspace = self.home / "workspace"
        workspace.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(workspace)

    def page(self, limit=10, offset=0):
        return hud.execute(self.home, ["runs", NAME, "1", str(limit), str(offset)])

    def save(self, name, draft):
        output = studio.execute(self.home, "compose " + draft)
        studio.execute(self.home, f"compose save {name} " + re.search(r"Review ([a-f0-9]{16})", output)[1])

    def test_empty_library_drafts_and_never_run_version(self):
        _, db = studio.open_store(self.home)
        db.close()
        self.assertEqual(hud.execute(self.home, ["index"]), {"workflows": []})
        studio.execute(self.home, "compose draft another new native p:pyats-routing.bgp "
                       "a:studio.assess:p:75 r:studio.report:a")
        self.assertEqual(hud.execute(self.home, ["index"]), {"workflows": []})
        publish(self.home)
        item, = hud.execute(self.home, ["index"])["workflows"]
        self.assertEqual((item["name"], item["version"]), (NAME, 1))
        self.assertEqual(set(item), {"name", "version", "definition", "steps"})
        self.assertEqual(item["steps"][1], dict(id="a", op="studio.assess", after=["secret-label"]))
        self.assertEqual(self.page(), dict(name=NAME, version=1, definition=item["definition"],
                                           offset=0, hasMore=False, runs=[], comparisons={}))

    def test_mixed_mcp_ops_and_fixture_index_never_returns_scope_or_step_inputs(self):
        publish(self.home)
        with patch.object(mcp_lab, "scope", return_value=dict(mcp="private-binding", routers=["private-router"])), \
                patch.object(mcp_lab, "verify_runtime"):
            self.save("live", "draft-mcp live new native private-router n:cml-node-operations.booted "
                      "p:pyats-routing.bgp m:pyats-network.management a:studio.assess:n,p,m:75 r:studio.report:a")
        with patch.object(subnet_provider, "binding", return_value="a"*64):
            self.save("ops", "draft-ops ops new native local c:subnet-calculator.summary=192.0.2.0/24 "
                      "out:studio.report:c")
        with patch.object(studio, "execute", side_effect=AssertionError("unexpected workflow execution")), \
                patch.object(studio.gait, "emit", side_effect=AssertionError("unexpected GAIT write")):
            data = hud.execute(self.home, ["index"])
        self.assertEqual([item["name"] for item in data["workflows"]], ["live", "ops", NAME])
        self.assertIn("pyats-network.management", json.dumps(data))
        for private in ("private-binding", "private-router", "192.0.2.0/24", "tokens", "scope", "contract"):
            self.assertNotIn(private, json.dumps(data))

    def test_verified_measured_pair_and_older_page_preserve_order_without_writes(self):
        publish(self.home)
        old = sample(self.home)
        native = sample(self.home, cached=2)
        with patch.object(swamp_graph, "run", side_effect=scheduled):
            swamp = sample(self.home, "swamp", cached=3)
        before = self.db.read_bytes()
        with patch.object(graph, "run", side_effect=AssertionError("unexpected dispatch")), \
                patch.object(studio.gait, "emit", side_effect=AssertionError("unexpected GAIT write")):
            latest, previous = self.page(2), self.page(2, 2)
        self.assertEqual(self.db.read_bytes(), before)
        self.assertEqual([r["run"] for r in latest["runs"]], [swamp, native])
        self.assertEqual([r["trigger"] for r in latest["runs"]], ["assisted", "assisted"])
        self.assertTrue(latest["hasMore"])
        self.assertEqual((previous["offset"], previous["hasMore"]), (2, False))
        self.assertEqual(previous["runs"][0]["run"], old)
        self.assertEqual(previous["runs"][0]["trigger"], "unknown")
        self.assertIsNone(previous["runs"][0]["usage"]["total"])
        self.assertEqual(previous["comparisons"], {})
        expected = reports.execute(self.home, ["compare", NAME, "v1", "--pairs", "1", "--json"])
        self.assertEqual(latest["comparisons"], {"1": json.loads(expected)})
        self.assertNotIn("private-trace", json.dumps(latest))
        self.assertNotIn("observed", json.dumps(latest))

    def test_mixed_source_and_same_engine_never_skip_a_row_to_match(self):
        publish(self.home)
        with patch.object(swamp_graph, "run", side_effect=scheduled):
            sample(self.home, "native")
            sample(self.home, "swamp")
            self.assertIn("1", self.page()["comparisons"])
            sample(self.home, "swamp")
            self.assertEqual(self.page()["comparisons"], {})
            sample(self.home, "native", scenario="down")
            self.assertEqual(self.page()["comparisons"], {})

    def test_verified_schedule_and_manual_command_have_distinct_triggers(self):
        publish(self.home)
        args = [NAME, "v1", "native", "healthy"]
        job, slot = str(uuid.uuid4()), "2027-01-02T00:00:00Z"
        with patch.object(session, "preflight", return_value="local"), patch.object(session, "record"), \
                patch.object(swamp_graph, "run", side_effect=scheduled):
            delivery.command(self.home, args)
            schedule_run.dispatch(self.home, [NAME, "v1", "swamp", "healthy"],
                                  schedule_run.validate(self.home, args), job, slot)
        page = self.page()
        auto, manual = page["runs"]
        self.assertEqual((auto["trigger"], manual["trigger"]), ("scheduled", "direct"))
        self.assertEqual(auto["schedule"], dict(id=job, slot=slot))
        self.assertNotIn("schedule", manual)
        self.assertEqual(page["comparisons"], {})
        for run in page["runs"]:
            self.assertIsNone(run["usage"]["total"])
            self.assertNotIn("command_request", run)

    def test_corrupt_stored_approval_or_unsafe_graph_blocks_index_and_detail(self):
        publish(self.home)
        with closing(sqlite3.connect(self.db)) as db:
            raw, = db.execute("SELECT spec FROM compositions WHERE version=1").fetchone()
            spec = json.loads(raw)
            spec["graph"]["steps"][0]["op"] = "secret path or raw SQL"
            for digest in ("a"*64, studio.digest(spec)):
                db.execute("UPDATE compositions SET spec=?,sha=?", (json.dumps(spec), digest))
                db.commit()
                with self.assertRaises(Refused):
                    hud.execute(self.home, ["index"])
                with self.assertRaises(Refused):
                    self.page()

    def test_changed_evaluation_fails_whole_page_and_missing_gait_never_reinitialized(self):
        publish(self.home)
        sample(self.home)
        sample(self.home)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE runs SET report=json_set(report,'$.engine','swamp') WHERE rowid=1")
        with self.assertRaises(Refused):
            self.page()
        index = self.home / "n2n/gait" / studio.gait_segments.INDEX
        index.rename(index.with_suffix(".backup"))
        with self.assertRaises(Refused):
            self.page()
        self.assertFalse(index.exists())

    def test_disappearing_index_after_preflight_is_never_recreated(self):
        publish(self.home)
        sample(self.home)
        index = self.home / "n2n/gait" / studio.gait_segments.INDEX
        check = hud._check_index

        def remove_after_check(home):
            check(home)
            index.rename(index.with_suffix(".backup"))

        with patch.object(hud, "_check_index", side_effect=remove_after_check), self.assertRaises(Refused):
            self.page()
        self.assertFalse(index.exists())

    def test_nested_receipt_reads_use_read_only_sqlite_and_restore_normal_access(self):
        publish(self.home)
        sample(self.home, cached=3)
        segments = studio.gait_segments
        directory = self.home / "n2n/gait"
        original = segments.trail_at

        def inspect(gait_dir, commit):
            with segments.index(gait_dir) as db, self.assertRaises(sqlite3.OperationalError):
                db.execute("CREATE TABLE unexpected_write (id INTEGER)")
            return original(gait_dir, commit)

        with patch.object(segments, "trail_at", side_effect=inspect) as lookup:
            self.assertEqual(self.page()["runs"][0]["usage"]["cached"], 3)
        self.assertGreaterEqual(lookup.call_count, 2)
        with segments.index(directory) as db:
            self.assertFalse(db.execute("SELECT 1 FROM sqlite_master WHERE name='unexpected_write'").fetchone())
            db.execute("BEGIN IMMEDIATE")
            db.rollback()

    def test_protected_profile_and_malformed_or_unbounded_queries(self):
        publish(self.home)
        with patch.dict(os.environ, NETCLAW_R17_NAMED_EXECUTION="1"), self.assertRaises(Refused):
            hud.execute(self.home, ["index"])
        with patch.object(delivery, "library", side_effect=AssertionError("unexpected store access")):
            for args in ([], ["index", "path"], ["run", NAME, "1", "10", "0"],
                         ["runs", "../other", "1", "10", "0"], ["runs", NAME, "latest", "2", "0"],
                         ["runs", NAME, "1", "3", "0"], ["runs", NAME, "1", "10", "5"],
                         ["runs", NAME, "01", "2", "0"], ["runs", NAME, "1", "40", "240"]):
                with self.subTest(args=args), self.assertRaises(Refused):
                    hud.execute(self.home, args)


if __name__ == "__main__":
    unittest.main()
