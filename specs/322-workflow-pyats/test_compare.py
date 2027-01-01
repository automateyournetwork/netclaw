"""Synthetic ledger tests only. No workflow execution, chat traces, secrets or network."""
import csv
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import tempfile
import unittest

spec = spec_from_file_location("fleet_compare", Path(__file__).with_name("compare.py"))
compare = module_from_spec(spec)
spec.loader.exec_module(compare)


def measurements():
    rows = []
    for pair in range(1, 21):
        engines = ["native", "swamp"] if pair % 2 else ["swamp", "native"]
        for order, engine in enumerate(engines, 1):
            is_swamp = engine == "swamp"
            # Constant timing gap, opposing order effects on tokens and one reply typo.
            adjustment = (5 if order == 2 else -3) if is_swamp else 0
            rows.append(dict(
                pair=pair, order=order, engine=engine, attempt=1, matched=True, reason="",
                status="HEALTHY", workflow_ms="1125.125" if is_swamp else "1000.125",
                chat_ms=2500, turn_ms=2400, wall_ms=2700, pyats_ms=730, cml_ms=180,
                calls=3, mcp_calls=10, device_reads=24, cached_input=80,
                uncached_input=20+adjustment, output=10, reasoning=2, total=110+adjustment,
                gait=True, usage_verified=True, reply_exact=not (pair == 3 and is_swamp),
                ids_exact=not (pair == 3 and is_swamp), values_exact=True, receipt_exact=True))
    return rows


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.rows = measurements()

    def write(self, rows):
        with (self.root / "measurements.csv").open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=list(self.rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def test_known_differences_intervals_order_ties_and_transcription(self):
        self.write(self.rows)
        result = compare.analyze(self.root)
        json.dumps(result, allow_nan=False)
        self.assertFalse(result["swampCrosschecked"])
        self.assertEqual(result["cachedShare"]["native"], .8)
        self.assertEqual(result["accuracy"]["reply_exact"],
                         dict(native=20, swamp=19, exact=39, evaluated=40, both=19, neither=0))
        self.assertEqual(result["accuracy"]["ids_exact"]["exact"], 39)
        self.assertEqual(result["accuracy"]["values_exact"]["exact"], 40)
        self.assertEqual(result["accuracy"]["receipt_exact"]["exact"], 40)
        metrics = result["metrics"]
        self.assertEqual(metrics["calls"]["equal"], 20)
        timing = metrics["workflow_ms"]
        self.assertAlmostEqual(timing["nativeTotal"], 20.0025)
        self.assertEqual(timing["nativeLower"], 20)
        for key in ("delta", "low", "high", "medianDelta"):
            self.assertEqual(timing[key], .125)
        tokens = metrics["total"]
        self.assertEqual(tokens["nativeTotal"], 2200)
        self.assertEqual(tokens["swampTotal"], 2220)
        self.assertEqual(tokens["swampMedian"], 111)
        self.assertEqual(tokens["delta"], 1)
        self.assertLess(tokens["low"], 0)
        self.assertGreater(tokens["high"], 0)
        self.assertEqual((tokens["nativeLower"], tokens["swampLower"], tokens["equal"]), (10, 10, 0))
        self.assertEqual((tokens["nativeFirst"], tokens["swampFirst"]), (5, -3))

    def test_exclusions_keep_unknowns_separate_and_swamp_uses_attempt_positions(self):
        failed = dict(pair=1, order=1, attempt=1, engine="native", matched=False, reason="timeout")
        counterpart = dict(self.rows[1], matched=False, reason="unmatched counterpart")
        self.rows[0]["attempt"] = self.rows[1]["attempt"] = 2
        self.write([failed, counterpart] + self.rows)
        sample = dict(
            pairCount=20, scenario="ops", version=1, nativeFirst=10, swampFirst=10,
            pairs=[[i, i+1] for i in range(3, 43, 2)],
            native=dict(cached=1600, uncached=400, output=200, total=2200, calls=60, workflowMs=20002.5),
            swamp=dict(cached=1600, uncached=420, output=200, total=2220, calls=60, workflowMs=22502.5),
            swampMinusNative=dict(cached=0, uncached=20, output=0, total=20, calls=0, workflowMs=2500))
        benchmark = self.root / "swamp-benchmark.json"
        benchmark.write_text(json.dumps(sample))
        result = compare.analyze(self.root)
        self.assertTrue(result["swampCrosschecked"])
        self.assertEqual(result["excluded"], 2)
        self.assertEqual(result["excludedUnknownUsage"], 1)
        self.assertEqual(result["excludedVerifiedTokens"], 115)
        self.assertEqual(result["metrics"]["total"]["swampTotal"], 2220)
        for group, key in (("native", "cached"), ("swamp", "workflowMs"), ("swampMinusNative", "calls")):
            bad = {**sample, group: {**sample[group], key: sample[group][key] + 1}}
            benchmark.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, "aggregate mismatch"):
                compare.read(self.root)
        sample["pairs"][0] = [1, 2]
        benchmark.write_text(json.dumps(sample))
        with self.assertRaisesRegex(ValueError, "selection mismatch"):
            compare.read(self.root)

    def test_reject_missing_or_unverified_evidence_and_impossible_counters(self):
        for key, bad in (
            ("matched", False), ("reason", "stray"), ("status", "INCOMPLETE"), ("gait", False),
            ("usage_verified", False), ("receipt_exact", ""), ("reply_exact", "unknown"),
            ("workflow_ms", "nan"), ("pyats_ms", "-1"), ("chat_ms", "inf"),
            ("device_reads", 0), ("device_reads", 23), ("device_reads", 18), ("mcp_calls", 8),
            ("cached_input", "80.0"), ("uncached_input", ""), ("output", -1),
            ("reasoning", 11), ("calls", 0), ("total", 112), ("order", 2), ("pair", 3),
            ("attempt", 2), ("engine", "swamp")):
            with self.subTest(key=key, bad=bad):
                self.write([dict(self.rows[0], **{key: bad})] + self.rows[1:])
                with self.assertRaises(ValueError):
                    compare.read(self.root)

    def test_reject_duplicates_reordering_and_unexplained_retries(self):
        for rows in (self.rows[:-1], self.rows[::-1], self.rows + self.rows[:1],
                     [dict(self.rows[0], matched=False)] + self.rows,
                     [dict(self.rows[0], matched=False, reason="attempt collision")] + self.rows):
            self.write(rows)
            with self.assertRaises(ValueError):
                compare.read(self.root)

    def test_transcript_checks_and_equal_call_subset(self):
        self.write(self.rows)
        audit = [dict(pair=row["pair"], engine=row["engine"], order=row["order"], attempt=row["attempt"],
                      identifiers=row["ids_exact"], values=True, verified_receipt=True, verbatim=row["reply_exact"],
                      usage_trace=True, command_order="peers-images",
                      external=True if row["engine"] == "swamp" else "") for row in self.rows]

        def write_audit():
            with (self.root / "chat-accuracy.csv").open("w", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=list(audit[0]))
                writer.writeheader()
                writer.writerows(audit)

        write_audit()
        result = compare.analyze(self.root)
        self.assertTrue(result["transcriptCrosschecked"])
        self.assertEqual(result["equalCallPairs"], 20)
        self.assertEqual(result["equalCallDelta"]["total"], 1)
        audit[1]["identifiers"] = False
        write_audit()
        with self.assertRaisesRegex(ValueError, "Transcript cross-check"):
            compare.read(self.root)


if __name__ == "__main__":
    unittest.main()
