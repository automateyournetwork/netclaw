"""Matched benchmark summaries from synthetic, plan-ordered public report fields."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import comparison, reporting, reports, studio
from workflow_studio.bgp import Refused


def view(i, engine, *, rows=6, elapsed=1, usage=True):
    at = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=i)
    nodes = [dict(id="export", op="network-data-analysis.rows", after=[]),
             dict(id="r", op="studio.report", after=["export"])]
    spec = dict(name="audit", version=1, graph=dict(steps=nodes))
    result = dict(status="HEALTHY", values={"export": dict(kind="dataset", rows=rows, columns=4)},
                  alerts=[], gaps=[], advice=[], private=True)
    report = dict(schema="composition-v3", scenario="ops", name="audit", version=1, status=result["status"],
                  run=str(UUID(int=i, version=4)), at=at.isoformat(), definition=studio.digest(spec),
                  result=result, elapsed_ms=elapsed, baseline=None, engine=engine,
                  steps=[dict(step=node["id"], state="succeeded", ms=0.1) for node in nodes],
                  swamp_run=str(UUID(int=i+100, version=4)) if engine == "swamp" else None)
    counts = None
    if usage:
        counts = dict(calls=1, cached=6 if engine == "native" else 3, uncached=4 if engine == "native" else 8,
                      output=2, reasoning=1, total=12 if engine == "native" else 13, turnMs=1500)
    return reporting.project("audit", 1, spec, report, f"{i:040x}", counts)


class ComparisonTests(unittest.TestCase):
    def test_explicit_count_and_matching_serial_parallel_cli(self):
        args = ["compare", "audit", "v1"]
        rows = [view(1, "native"), view(2, "swamp")]
        with patch.object(reports, "_select", return_value=rows) as select, \
                patch.object(reports, "_view", side_effect=lambda home, name, version, row: row):
            for flags in ([], ["--limit", "2"], ["--pairs", "51"], ["--pairs", "0"],
                          ["--pairs", "1", "--pairs", "1"]):
                with self.assertRaises(Refused):
                    reports.execute(None, args + flags)
            select.assert_not_called()
            with self.assertRaises(Refused):
                reports.execute(None, args + ["--pairs", "2"])
            select.assert_called_once_with(None, "audit", 1, 4)
            request = args + ["--pairs", "1"]
            serial = reports.execute(None, request + ["--workers", "1", "--json"])
            self.assertEqual(serial, reports.execute(None, request + ["--workers", "4", "--json"]))
            self.assertEqual(reports.execute(None, request), comparison.markdown(json.loads(serial)))

    def test_alternating_order_complete_pairs_and_reproducible_markdown(self):
        selected = [view(1, "native", elapsed=1.1), view(2, "swamp", elapsed=1.2),
                    view(3, "swamp", elapsed=2.3, rows=8), view(4, "native", elapsed=2.7)]
        original = deepcopy(selected)
        summary = comparison.compare(selected)
        self.assertEqual(selected, original)
        self.assertEqual(summary["schema"], "netclaw.comparison.v1")
        self.assertEqual(summary["first"], dict(native=1, swamp=1))
        self.assertEqual((summary["pairs"], summary["status_matches"], summary["result_matches"]), (2, 2, 1))
        self.assertEqual(summary["different_results"], [2])
        self.assertEqual(set(summary["chat_accuracy"]), {"model_reply_exact", "ids_exact", "values_exact"})
        for check in summary["chat_accuracy"].values():
            self.assertEqual(check, dict(pairs=0, native=None, swamp=None, both=None))
        timings = summary["metrics"]["workflow_ms"]
        self.assertEqual(timings["native"], dict(total=3.8, mean=1.9, median=1.9))
        self.assertEqual(timings["swamp"], dict(total=3.5, mean=1.75, median=1.75))
        self.assertEqual(timings["mean_delta"], -0.15)
        self.assertEqual((timings["native_lower"], timings["swamp_lower"], timings["equal"]), (1, 1, 0))
        self.assertEqual(summary["metrics"]["total"]["mean_delta"], 1)
        self.assertEqual(summary["metrics"]["cached"]["mean_delta"], -3)
        self.assertEqual(summary["metrics"]["uncached"]["mean_delta"], 4)
        self.assertEqual(summary["cached_input_percent"]["native"], 60)
        self.assertAlmostEqual(summary["cached_input_percent"]["swamp"], 300 / 11)
        text = comparison.markdown(summary)
        self.assertEqual(text, comparison.markdown(json.loads(json.dumps(summary, sort_keys=True, allow_nan=False))))
        self.assertIn("Same result digest · 1/2", text)
        self.assertIn("Δ is the mean of Swamp minus native", text)
        self.assertIn("## Chat accuracy", text)
        self.assertIn("| Exact model reply | 0 | — | — | — |", text)
        for key in ("run", "gait_commit", "result_digest"):
            self.assertNotIn(selected[0][key], text + json.dumps(summary))

    def test_unmeasured_pairs_are_absent_from_both_denominators(self):
        selected = [view(1, "native"), view(2, "swamp", usage=False)]
        summary = comparison.compare(selected)
        self.assertEqual(summary["cached_input_percent"], dict(native=None, swamp=None))
        self.assertEqual(summary["metrics"]["workflow_ms"]["pairs"], 1)
        for key, stat in summary["metrics"].items():
            if key != "workflow_ms":
                self.assertEqual(stat["pairs"], 0)
                self.assertIsNone(stat["mean_delta"])
                for engine in ("native", "swamp"):
                    self.assertEqual(stat[engine], dict(total=None, mean=None, median=None))
        self.assertIn("| Total tokens | 0 | — | — |", comparison.markdown(summary))
        selected.extend([view(3, "native"), view(4, "swamp")])
        selected[2]["usage"]["turnMs"] = None
        metrics = comparison.compare(selected)["metrics"]
        self.assertEqual(metrics["workflow_ms"]["pairs"], 2)
        self.assertEqual(metrics["turn_ms"]["pairs"], 0)
        self.assertEqual(metrics["total"]["pairs"], 1)
        self.assertEqual(metrics["total"]["native"]["total"], 12)
        self.assertEqual(metrics["total"]["swamp"]["total"], 13)

    def test_twenty_pairs_no_healthy_filter_and_no_claim_about_chat(self):
        views = [view(i, ("native", "swamp", "swamp", "native")[(i-1) % 4]) for i in range(1, 41)]
        views[-1].update(status="INCOMPLETE", result_digest="9"*64)
        result = comparison.compare(views)
        self.assertEqual(result["pairs"], 20)
        self.assertEqual(result["first"], dict(native=10, swamp=10))
        self.assertEqual(result["different_results"], [20])
        self.assertEqual(result["status_matches"], 19)
        self.assertEqual(result["outcomes"]["native"]["INCOMPLETE"], 1)
        self.assertEqual(result["metrics"]["total"]["swamp"]["total"], 260)
        self.assertIsNone(result["chat_accuracy"]["ids_exact"]["native"])

    def test_audit_checks_and_gateway_have_independent_paired_denominators(self):
        batch = [view(1, "native", usage=False), view(2, "swamp"), view(3, "swamp"), view(4, "native")]
        batch[0]["chat"].update(model_reply_exact=True, ids_exact=True, values_exact=True, gateway_ms=1800)
        batch[1]["chat"].update(model_reply_exact=False, ids_exact=True, values_exact=False, gateway_ms=2200)
        batch[2]["chat"].update(model_reply_exact=False, ids_exact=False, gateway_ms=3300)
        batch[3]["chat"].update(model_reply_exact=False, values_exact=True)
        result = comparison.compare(batch)
        self.assertEqual(result["chat_accuracy"], dict(
            model_reply_exact=dict(pairs=2, native=1, swamp=0, both=0),
            ids_exact=dict(pairs=1, native=1, swamp=1, both=1),
            values_exact=dict(pairs=1, native=1, swamp=0, both=0)))
        gateway = result["metrics"]["gateway_ms"]
        self.assertEqual((gateway["pairs"], gateway["mean_delta"]), (1, 400))
        self.assertEqual(gateway["swamp"]["total"], 2200)
        text = comparison.markdown(result)
        self.assertIn("| Exact model reply | 2 | 1/2 | 0/2 | 0/2 |", text)
        self.assertIn("| All expected identifiers present | 1 | 1/1 | 1/1 | 1/1 |", text)
        self.assertIn("| Gateway (ms) | 1 | 1,800.000 | 2,200.000 | +400.000 |", text)
        for fields in (dict(ids_exact=1), dict(model_reply_exact="true"), dict(values_exact=0),
                       dict(gateway_ms=True), dict(gateway_ms=-1), dict(gateway_ms=0), dict(extra=None)):
            with self.subTest(fields=fields), self.assertRaises(Refused):
                comparison.compare([batch[0], dict(batch[1], chat=dict(batch[1]["chat"], **fields))])

    def test_refuse_incomplete_repeated_reordered_and_mixed_batches(self):
        a, b, c, d = view(1, "native"), view(2, "swamp"), view(3, "swamp"), view(4, "native")
        for selected in ([], [a], [a, b, c], [a, d], [b, c], [b, a], [a, b, c, a],
                         [a, b, dict(c, swamp_run=b["swamp_run"]), d], [a, b]*51):
            with self.assertRaises(Refused):
                comparison.compare(selected)
        for fields in (dict(schema="other"), dict(name="other"), dict(version=True), dict(version=2),
                       dict(scenario="mcp"), dict(definition="f"*64), dict(run=a["run"]),
                       dict(gait_commit=a["gait_commit"]), dict(gait_commit=None), dict(swamp_run=None),
                       dict(status="invalid"), dict(engine="unknown"), dict(result_digest=""),
                       dict(elapsed_ms=-1), dict(elapsed_ms=True), dict(elapsed_ms=float("nan"))):
            with self.subTest(fields=fields), self.assertRaises(Refused):
                comparison.compare([a, dict(b, **fields)])
        for fields in (dict(total=0), dict(uncached=None), dict(reasoning=3), dict(cached=True),
                       dict(turnMs=float("inf")), dict(calls=0), dict(calls=-2), dict(extra=None)):
            with self.subTest(fields=fields), self.assertRaises(Refused):
                comparison.compare([a, dict(b, usage=dict(b["usage"], **fields))])


if __name__ == "__main__":
    unittest.main()
