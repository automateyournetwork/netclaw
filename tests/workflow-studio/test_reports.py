"""Parallel projections of real temporary Studio and GAIT archives, no gateway or devices."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import delivery, reporting, reports, studio, subnet_provider
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish, sample


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.library = self.home / "workflow-studio/library.sqlite"
        env = patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))
        publish(self.home)

    def batch(self, *flags):
        return reports.execute(self.home, ["reports", "private-case", "v1", *flags])

    def single(self, rid, *flags):
        return reports.execute(self.home, ["report", "private-case", rid, *flags])

    def mutate(self, sql, *params):
        with closing(sqlite3.connect(self.library)) as db, db:
            db.execute(sql, params)

    def test_identical_order_and_verified_usage_even_when_last_finishes_first(self):
        sample(self.home)
        with patch.object(studio.gait_segments, "ROTATE_EVENTS", 8):
            first = sample(self.home, scenario="down", cached=3)
            second = sample(self.home)
        before = self.library.read_bytes()
        serial = self.batch("--limit", "2", "--json", "--workers", "1")
        rendered = self.batch("--workers", "1", "--markdown", "--limit", "2")
        complete = Event()
        project = reporting.project

        def reverse(name, version, spec, report, commit, counts):
            if report["run"] == first:
                self.assertTrue(complete.wait(10), "report lookup was serialized")
            result = project(name, version, spec, report, commit, counts)
            if report["run"] == second:
                complete.set()
            return result

        with patch.object(reporting, "project", side_effect=reverse), \
                patch.object(studio.gait, "emit", side_effect=AssertionError("unexpected audit write")), \
                patch.object(studio, "execute", side_effect=AssertionError("unexpected workflow execution")):
            self.assertEqual(serial, self.batch("--json", "--limit", "2", "--workers", "4"))
            complete.clear()
            self.assertEqual(rendered, self.batch("--limit", "2"))
        self.assertEqual(before, self.library.read_bytes())
        self.assertEqual(json.loads(serial), [json.loads(self.single(rid, "--json")) for rid in (first, second)])
        self.assertEqual(rendered, "\n\n---\n\n".join(self.single(rid) for rid in (first, second)))
        views = json.loads(serial)
        self.assertEqual([v["run"] for v in views], [first, second])
        self.assertEqual((views[0]["usage"]["cached"], views[0]["usage"]["uncached"]), (3, 5))
        self.assertEqual(json.loads(self.batch("--limit", "1", "--json")), [views[1]])
        self.assertNotIn("private-trace", serial + rendered)

    def test_read_only_operation_view_never_reopens_provider(self):
        with patch.object(subnet_provider, "binding", return_value="a" * 64), \
                patch.object(subnet_provider, "read", return_value=dict(
                    kind="subnet", cidr="192.0.2.0/24", address_count="256")) as read:
            draft = studio.execute(self.home, "compose draft-ops local-site new native local "
                                   "ip:subnet-calculator.summary=192.0.2.0/24 out:studio.report:ip")
            studio.execute(self.home, "compose save local-site " + re.search(r"Review ([a-f0-9]{16})", draft)[1])
            text = studio.execute(self.home, "compose run local-site v1 native ops")
            rid = text.rsplit(" · operation ", 1)[1]
            view = json.loads(reports.execute(self.home, ["report", "local-site", rid, "--json"]))
            read.assert_called_once()
        self.assertEqual((view["schema"], view["run"], view["scenario"]), ("netclaw.report.v1", rid, "ops"))
        self.assertEqual(delivery.receipt(self.home, "local-site", rid), text)
        with self.assertRaises(Refused):
            self.single(rid)

    def test_changed_usage_or_evaluation_fails_entire_window(self):
        sample(self.home)
        rid = sample(self.home, cached=2)
        self.mutate("UPDATE turn_usage SET counters=json_set(counters,'$.cached_input_tokens',3)")
        with self.assertRaises(Refused):
            self.batch("--json")
        with self.assertRaises(Refused):
            self.single(rid)
        self.mutate("UPDATE turn_usage SET counters=json_set(counters,'$.cached_input_tokens',2)")
        self.mutate("UPDATE runs SET report=json_set(report,'$.status','CRITICAL') WHERE id<>?", rid)
        with self.assertRaises(Refused):
            self.batch()

    def test_concurrent_usage_change_requires_fresh_selection(self):
        rid = sample(self.home, cached=3)
        original = delivery.original

        def remove_usage(*args):
            self.mutate("DELETE FROM turn_usage WHERE run=?", rid)
            return original(*args)

        with patch.object(delivery, "original", side_effect=remove_usage), \
                self.assertRaisesRegex(Refused, "Usage changed"):
            self.batch()

    def test_a_later_run_cannot_shift_the_window_mid_batch(self):
        expected = [sample(self.home), sample(self.home)]
        select = reports._select

        def append_run(*args):
            rows = select(*args)
            sample(self.home)
            return rows

        with patch.object(reports, "_select", side_effect=append_run):
            selected = json.loads(self.batch("--limit", "2", "--json"))
        self.assertEqual([view["run"] for view in selected], expected)
        self.assertEqual(len(json.loads(self.batch("--json"))), 3)

    def test_bad_arguments_are_refused_before_lookup(self):
        with patch.object(delivery, "library", side_effect=AssertionError("unexpected lookup")):
            for flags in [("--limit", "0"), ("--limit", "101"), ("--limit", "1", "--limit", "3"),
                          ("--workers", "5"), ("--workers", "-1"), ("--workers", "0"),
                          ("--workers",), ("--markdown", "--json"), ("--json", "--json"), ("--path", "x")]:
                with self.subTest(flags=flags), self.assertRaises(Refused):
                    self.batch(*flags)
            for args in [[], ["reports", "private-case", "latest"], ["reports", "private-case", "v0"],
                         ["report", "private-case", "v1"], ["reports", "../private-case", "v1"],
                         ["report", "private-case", "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee", "--workers", "2"]]:
                with self.subTest(args=args), self.assertRaises(Refused):
                    reports.execute(self.home, args)

    def test_private_library_and_saved_definition_are_required(self):
        with self.assertRaises(Refused):
            self.batch()
        rid = sample(self.home)
        with patch.dict(os.environ, N2N_PROTECTED_OPERATIONS="1"), self.assertRaises(Refused):
            self.batch()
        self.library.chmod(0o644)
        with self.assertRaises(Refused):
            self.single(rid)
        self.library.chmod(0o600)
        self.mutate("UPDATE compositions SET spec=json_set(spec,'$.engine','swamp')")
        with self.assertRaises(Refused):
            self.batch()


if __name__ == "__main__":
    unittest.main()
