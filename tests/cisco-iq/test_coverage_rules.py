"""Spec 223 (#442, F4): coverage in force and entitlement tier, from the published asset schema.

Offline: synthetic asset records shaped like a `query` result with coverages and their source
expanded. Mock-tested, not live-validated.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import cisco_iq  # noqa: E402

DAY = "2026-12-15"
BASIC, STANDARD, SIGNATURE = ({"name": n, "ordinal": o} for n, o in (("Basic", 1), ("Standard", 2), ("Signature", 3)))


def src(line="ACTIVE", status="ACTIVE", stype="CONTRACT", start=None, end=None):
    return {"coverageTemplate": {"serviceBrand": "CISCO_BRANDED"}, "coverageLineStatus": line, "status": status, "sourceType": stype, "startDate": start, "endDate": end}


def row(rid, status="ACTIVE", line="ACTIVE", start="2026-01-01", end="2027-01-01", type_="SUPPORT", tier=None, **s):
    return {"id": rid, "type": type_, "status": status, "startDate": start, "endDate": end,
            "entitlementTier": tier, "source": src(line=line, **s)}


def run(*rows, eff=STANDARD):
    return cisco_iq.coverage_assessment({"id": "a1", "coverages": list(rows), "effectiveEntitlementTier": eff}, DAY)


class InForce(unittest.TestCase):
    def test_line_governs_under_live_agreement(self):
        r = run(row("c1", line="EXPIRED"))["rows"][0]
        self.assertEqual(r["in_force"], "no")
        self.assertIn("source line EXPIRED governs", r["reasons"][0])

    def test_active_row_active_line_in_dates(self):
        self.assertEqual(run(row("c1"))["rows"][0]["in_force"], "yes")

    def test_end_date_is_inclusive_and_start_too(self):
        self.assertEqual(run(row("c1", end=DAY))["rows"][0]["in_force"], "yes")
        self.assertEqual(run(row("c1", start=DAY))["rows"][0]["in_force"], "yes")
        self.assertEqual(run(row("c1", end="2026-12-14"))["rows"][0]["in_force"], "no")

    def test_open_bounds(self):
        self.assertEqual(run(row("c1", start=None, end=None))["rows"][0]["in_force"], "yes")

    def test_negative_and_non_asserting_statuses(self):
        self.assertEqual(run(row("c1", status="TERMINATED"))["rows"][0]["in_force"], "no")
        self.assertEqual(run(row("c1", status="SIGNED"))["rows"][0]["in_force"], "unknown")
        self.assertEqual(run(row("c1", line=None))["rows"][0]["in_force"], "unknown")

    def test_unfamiliar_value_is_unclassified_and_kept(self):
        a = run(row("c1", line="SUSPENDED"), row("c2"))
        self.assertEqual(len(a["rows"]), 2)
        self.assertEqual(a["rows"][0]["in_force"], "unknown")
        self.assertEqual(a["rows"][0]["unclassified"], ["source.coverageLineStatus=SUSPENDED"])
        self.assertFalse(a["rows"][0]["contributes_tier"])
        self.assertEqual(a["rows"][1]["in_force"], "yes")


class Tier(unittest.TestCase):
    def test_highest_ordinal_not_sum(self):
        a = run(row("c1", tier=BASIC), row("c2", tier=STANDARD), row("c3", tier=BASIC))
        self.assertEqual(a["expected_effective_tier"], STANDARD)
        self.assertIn("matches", a["tier_note"])

    def test_warranty_never_contributes(self):
        a = run(row("c1", type_="WARRANTY", tier=SIGNATURE), row("c2", tier=BASIC, stype="WARRANTY"), eff=BASIC)
        self.assertEqual([r["contributes_tier"] for r in a["rows"]], [False, False])
        self.assertIsNone(a["expected_effective_tier"])

    def test_source_window_and_status_gate_the_grant(self):
        a = run(row("c1", tier=SIGNATURE), eff=SIGNATURE)
        self.assertTrue(a["rows"][0]["contributes_tier"])
        b = cisco_iq.coverage_assessment({"id": "a1", "effectiveEntitlementTier": BASIC, "coverages": [
            {**row("c1", tier=SIGNATURE), "source": src(status="EXPIRED")}]}, DAY)
        self.assertFalse(b["rows"][0]["contributes_tier"])
        c = cisco_iq.coverage_assessment({"id": "a1", "effectiveEntitlementTier": BASIC, "coverages": [
            {**row("c1", tier=SIGNATURE), "source": src(end="2026-12-01")}]}, DAY)
        self.assertFalse(c["rows"][0]["contributes_tier"])

    def test_null_effective_tier_hides_findings(self):
        a = run(row("c1", tier=BASIC), eff=None)
        self.assertIn("not No Support", a["tier_note"])
        self.assertIn("hidden", a["tier_note"])

    def test_mismatch_is_reported_not_corrected(self):
        a = run(row("c1", tier=SIGNATURE), eff=BASIC)
        self.assertEqual(a["returned_effective_tier"], BASIC)
        self.assertIn("brand rule", a["tier_note"])


class CollectionEvidence(unittest.TestCase):
    def test_envelope_preserves_visible_rows_and_withholds_global_tier(self):
        good = row("c1", tier=SIGNATURE)
        for extra in ({"next": "p2"}, {"count": 2}, {"truncated": True}, {"next": 0}):
            got = cisco_iq.coverage_assessment(
                {"coverages": {"items": [good], **extra}, "effectiveEntitlementTier": SIGNATURE}, DAY)
            self.assertEqual(got["collection"], "incomplete")
            self.assertEqual(got["rows"][0]["in_force"], "yes")
            self.assertIsNone(got["expected_effective_tier"])
            self.assertNotIn("matches", got["tier_note"])
        for complete in ({"items": [good]}, {"items": [good], "next": None, "count": 1}):
            got = cisco_iq.coverage_assessment(
                {"coverages": complete, "effectiveEntitlementTier": SIGNATURE}, DAY)
            self.assertEqual(got["collection"], "complete")
            self.assertEqual(got["expected_effective_tier"], SIGNATURE)

    def test_missing_empty_unexpanded_and_malformed_are_distinct(self):
        self.assertEqual(cisco_iq.coverage_assessment({}, DAY)["collection"], "unavailable")
        for value, want in (([], "empty"), ({"items": []}, "empty"), (None, "unavailable"),
                            ({"href": "/other"}, "unavailable"), ({"items": ["/uri"]}, "incomplete"),
                            ("not-rows", "incomplete"), ([None], "incomplete"),
                            ([row("c1"), row("c1")], "incomplete")):
            got = cisco_iq.coverage_assessment({"coverages": value}, DAY)
            self.assertEqual(got["collection"], want)
            self.assertNotIn("hidden", got["tier_note"])
            self.assertIsNone(got["expected_effective_tier"])

    def test_unknown_grant_dates_and_ordinal_are_not_authoritative(self):
        for change in ({"endDate": "not-a-date"}, {"entitlementTier": {"ordinal": True}},
                       {"entitlementTier": "/unexpanded"}, {"source": {}}, {"status": []}):
            got = run({**row("c1", tier=SIGNATURE), **change}, row("c2", tier=BASIC))
            self.assertIsNone(got["expected_effective_tier"])
            self.assertNotIn("matches", got["tier_note"])

    def test_aggregate_requires_matching_source_brand_where_known(self):
        grant = row("c1", tier=SIGNATURE)
        grant["source"]["coverageTemplate"] = {"serviceBrand": "PARTNER_BRANDED"}
        for kind, allowed in (("CUSTOMER", False), ("PARTNER", True)):
            got = cisco_iq.coverage_assessment({"account": {"kind": kind}, "coverages": [grant],
                                               "effectiveEntitlementTier": SIGNATURE}, DAY)
            self.assertEqual(got["rows"][0]["contributes_tier"], allowed)


class Cli(unittest.TestCase):
    def test_cli_reads_query_response_offline(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "asset.json"
            f.write_text(json.dumps({"items": [{"id": "a1", "coverages": [row("c1", line="EXPIRED")],
                                                "effectiveEntitlementTier": None}]}))
            p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/cisco_iq.py"), "explain-coverage",
                                "--file", str(f), "--as-of", DAY, "--json"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            out = json.loads(p.stdout)
            self.assertEqual(out[0]["rows"][0]["in_force"], "no")

    def test_cli_unreadable_file(self):
        p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/cisco_iq.py"), "explain-coverage",
                            "--file", "/nonexistent/x.json"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
