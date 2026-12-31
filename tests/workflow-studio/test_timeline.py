"""Verified command timelines over temporary SQLite libraries and Git audit trails."""
from contextlib import closing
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
from workflow_studio import delivery, graph, studio, swamp_graph, timeline
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish, sample


def scheduled(dispatch, run, directory):
    """Simulate the scheduler only. Use the actual graph, report and receipts."""
    for label, node in dispatch.nodes.items():
        if not dispatch.skipped(node):
            dispatch.step(label)
    return str(uuid.uuid4()), "a" * 64


class TimelineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.db = self.home / "workflow-studio/library.sqlite"
        env = patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))
        publish(self.home)

    def query(self, action, *flags):
        return timeline.execute(self.home, [action, "private-case", *flags])

    def tamper(self, sql):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute(sql)
        for action in ("history", "usage"):
            with self.subTest(action=action), self.assertRaises(Refused):
                self.query(action)

    def test_latest_first_including_older_versions_and_filter_before_limit(self):
        first, second = sample(self.home), sample(self.home, scenario="down")
        draft = studio.execute(self.home, "compose draft private-case v1 native x:pyats-routing.bgp "
                               "a:studio.assess:x:75 r:studio.report:a")
        studio.execute(self.home, "compose save private-case " + re.search(r"Review ([a-f0-9]{16})", draft)[1])
        third = studio.execute(self.home, "compose run private-case v2 native healthy").rsplit(" · operation ", 1)[1]
        before = self.db.read_bytes()
        with patch.object(studio.gait, "emit", side_effect=AssertionError("unexpected write")), \
                patch.object(studio, "execute", side_effect=AssertionError("unexpected execution")):
            for action in ("history", "usage"):
                text = self.query(action)
                self.assertEqual(text.splitlines()[0], f"Studio {action} · private-case")
                self.assertIn("All versions · 3 runs · newest first · GAIT verified", text)
                self.assertIn(f"{third} · v2 · native · healthy · HEALTHY", text)
                self.assertIn(f"{second} · v1 · native · down · CRITICAL", text)
                self.assertEqual(re.findall(delivery.ID, text), [third, second, first])
                self.assertEqual(re.findall(delivery.ID, self.query(action, "v1", "1")), [second])
                self.assertEqual(re.findall(delivery.ID, self.query(action, "2")), [third, second])
                self.assertEqual(re.findall(delivery.ID, self.query(action, "v2")), [third])
        self.assertEqual(self.db.read_bytes(), before)

    def test_reconciled_counters_are_grouped_by_engine_and_unknowns_stay_unknown(self):
        with patch.object(swamp_graph, "run", side_effect=scheduled):
            sample(self.home, cached=0)
            sample(self.home, engine="swamp", cached=2)
            sample(self.home, cached=3)
            sample(self.home, engine="swamp")
        text = self.query("usage", "v1")
        self.assertIn("0 / 8 / 2 / 10 · 1 call · workflow", text)
        self.assertEqual(text.count("turn 1234 ms"), 3)
        self.assertIn("— / — / — / — · usage unknown", text)
        self.assertIn("native · 2 measured · 0 direct · 0 unknown\n3 / 13 / 4 / 20", text)
        self.assertIn("swamp · 1 measured · 0 direct · 1 unknown\n2 / 6 / 2 / 10", text)
        history = self.query("history")
        self.assertEqual(history.count("10 tokens"), 3)
        self.assertEqual(history.count("usage unknown"), 1)
        for private in ("private-trace", "secret-label", "pyats-routing.bgp", str(self.home)):
            self.assertNotIn(private, text + history)

    def test_model_free_origin_is_verified_and_never_counted_as_measured_zero(self):
        run = graph.run

        def direct(*args, **kwargs):
            return dict(run(*args, **kwargs), origin="studio-command-v1")

        with patch.object(graph, "run", side_effect=direct):
            key = sample(self.home)
        self.assertIn(key, self.query("history"))
        self.assertIn("direct command · no model", self.query("history"))
        output = self.query("usage")
        self.assertIn("— / — / — / — · direct command · no model", output)
        self.assertIn("native · 0 measured · 1 direct · 0 unknown\n— / — / — / —", output)
        self.tamper("UPDATE runs SET report=json_remove(report,'$.origin')")

    def test_changed_older_evaluation_refuses_entire_window(self):
        sample(self.home)
        newest = sample(self.home, cached=1)
        self.tamper("UPDATE runs SET report=json_set(report,'$.engine','swamp') WHERE rowid=1")
        self.assertIn(newest, self.query("history", "1"))

    def test_changed_usage_receipt_refuses_history_as_well_as_totals(self):
        sample(self.home, cached=1)
        self.tamper("UPDATE turn_usage SET counters=json_set(counters,'$.cached_input_tokens',2)")

    def test_protected_operators_and_changed_definitions_cannot_read(self):
        with self.assertRaises(Refused):
            self.query("usage")
        sample(self.home)
        with patch.dict(os.environ, N2N_PROTECTED_OPERATIONS="1"), self.assertRaises(Refused):
            self.query("history")
        self.tamper("UPDATE compositions SET spec=json_set(spec,'$.engine','swamp')")

    def test_strict_grammar_and_window_bounds_before_storage_access(self):
        self.assertEqual(timeline._parse(["usage", "n"]), ("usage", "n", None, 10))
        self.assertEqual(timeline._parse(["history", "n", "v9", "20"]), ("history", "n", 9, 20))
        with patch.object(delivery, "library", side_effect=AssertionError("unexpected lookup")):
            for flags in (["0"], ["-1"], ["21"], ["00"], ["v0"], ["v01"], ["v100000000"], ["v1", "0"],
                          ["1", "1"], ["2", "v1"], ["v3", "4", "5"], ["latest"], ["--json"], [None]):
                with self.subTest(flags=flags), self.assertRaises(Refused):
                    self.query("history", *flags)
            for args in ([], ["usage"], ["usage", "../x"], ["usage", "A"], ["run", "n"]):
                with self.subTest(args=args), self.assertRaises(Refused):
                    timeline.execute(self.home, args)


if __name__ == "__main__":
    unittest.main()
