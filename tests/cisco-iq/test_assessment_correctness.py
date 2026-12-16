"""Spec 224 (#443): evaluation evidence, paging bodies, filter rules and identifier namespaces.

Offline, synthetic, labelled mock-tested (not live-validated).
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
import cisco_iq  # noqa: E402
import reference_assessment as ra  # noqa: E402

SKILL_DIR = ROOT / "workspace/skills/cisco-iq"
SKILL = (SKILL_DIR / "SKILL.md").read_text()
QL = (SKILL_DIR / "references/query-language.md").read_text()
QW = (SKILL_DIR / "references/query-workflows.md").read_text()
EV = (SKILL_DIR / "references/assessment-evidence.md").read_text()

CHECK, OTHER = "p-advisory-1", "p-hardening-9"
RES = {"R1": "a1", "R2": "a2", "R3": "a3"}
DONE = {"a1": True, "a2": True, "a3": True}


class Evidence(unittest.TestCase):
    CASES = [
        # (name, findings for a1, expected state for R1)
        ("null is not assessed", [(None, CHECK)], ("C", "no evaluation evidence for the check")),
        ("empty list is not assessed", [], ("C", "no evaluation evidence for the check")),
        ("ERROR only is incomplete", [("ERROR", CHECK)], ("C", "ERROR only: not evaluated")),
        ("PASS for the check", [("PASS", CHECK)], ("A", "PASS")),
        ("FAIL for the check", [("FAIL", CHECK)], ("A", "FAIL")),
        ("NOT_APPLICABLE counts as evaluated", [("NOT_APPLICABLE", CHECK)], ("A", "NOT_APPLICABLE")),
        ("mixed PASS and ERROR", [("PASS", CHECK), ("ERROR", CHECK)], ("A", "PASS")),
        ("unrelated PASS proves nothing", [("PASS", OTHER)], ("C", "no evaluation evidence for the check")),
        ("WARNING is evaluated", [("WARNING", CHECK)], ("A", "WARNING")),
    ]

    def test_table(self):
        for name, rows, want in self.CASES:
            with self.subTest(name):
                f = [{"asset": "a1", "procedure": p, "result": r} for r, p in rows]
                got, _ = ra.assess(["R1"], RES, f, DONE, CHECK)
                self.assertEqual(got["R1"], want)

    def test_two_of_three_represented(self):
        """A fully paged 200 with a matching count, but one device absent: 2/3, third unresolved."""
        f = [{"asset": "a1", "procedure": CHECK, "result": "PASS"}, {"asset": "a2", "procedure": CHECK, "result": "FAIL"}]
        got, summary = ra.assess(["R1", "R2", "R3"], RES, f, DONE, CHECK)
        self.assertEqual(summary, {"requested": 3, "A": 2, "B": 0, "C": 1})
        self.assertEqual(got["R3"][0], "C")

    def test_denominator_is_requested_set(self):
        res = {"R1": "a1", "R2": "ambiguous", "R4": "not_found"}
        f = [{"asset": "a1", "procedure": CHECK, "result": "PASS"}]
        got, s = ra.assess(["R1", "R1", "R2", "R4", "R5"], res, f, {"a1": True}, CHECK)
        self.assertEqual(s["requested"], 4)
        self.assertEqual(s["A"] + s["B"] + s["C"], s["requested"])
        self.assertEqual(got["R2"], ("B", "ambiguous"))

    def test_incomplete_read_and_hidden_tier(self):
        f = [{"asset": "a1", "procedure": CHECK, "result": "PASS"}]
        self.assertEqual(ra.assess(["R1"], RES, f, {"a1": False}, CHECK)[0]["R1"][0], "C")
        self.assertEqual(ra.assess(["R1"], RES, f, DONE, CHECK, {"a1": None})[0]["R1"],
                         ("C", "effective tier null: findings hidden"))


class Paging(unittest.TestCase):
    ORDINARY = {"from": "entity:asset.physicalAsset", "filter": "serial in ['S1']", "select": ["id"],
                "orderby": "serial asc, id asc", "max": 1, "count": True}

    def test_page_two_body_ordinary(self):
        nxt = cisco_iq.next_page_request(self.ORDINARY, {"items": [{}], "after": "c1", "count": 2})
        self.assertEqual(nxt, {"from": "entity:asset.physicalAsset", "filter": "serial in ['S1']", "select": ["id"],
                               "orderby": "serial asc, id asc", "max": 1, "after": "c1"})
        self.assertEqual(cisco_iq.lint_query(nxt), [])

    def test_grouped_keeps_bucket_count(self):
        g = {"from": "entity:assessment.finding", "groupby": {"sev": "severity"},
             "apply": {"_n": {"fn": "COUNT"}}, "max": 50, "count": True}
        nxt = cisco_iq.next_page_request(g, {"items": [], "after": "g1"})
        self.assertTrue(nxt["count"])
        self.assertEqual(cisco_iq.lint_query(nxt), [])

    def test_null_cursor_ends_paging_even_on_full_page(self):
        self.assertIsNone(cisco_iq.next_page_request(self.ORDINARY, {"items": [{}], "after": None}))

    def test_short_page_with_cursor_continues(self):
        self.assertIsNotNone(cisco_iq.next_page_request(self.ORDINARY, {"items": [], "after": "c2"}))

    def test_missing_invalid_and_repeated_cursor_are_incomplete(self):
        for response in ({"items": []}, {"after": None}, {"after": None, "items": [0]},
                         {"items": [], "after": None, "truncated": True},
                         *({"items": [], "after": c} for c in (False, 2, {}, [], "", " "))):
            with self.subTest(response=response), self.assertRaises(ValueError):
                cisco_iq.next_page_request(self.ORDINARY, response)
        with self.assertRaises(ValueError):
            cisco_iq.next_page_request(dict(self.ORDINARY, after="c"), {"items": [], "after": "c"})
        with self.assertRaises(ValueError):
            cisco_iq.next_page_request(self.ORDINARY, {"items": [], "after": "old"}, seen={"old"})

    def test_single_parent_child_page_preserves_the_approved_request(self):
        req = {**self.ORDINARY, "filter": "id == 'a1'", "select": ["id", "coverages", "other"],
               "expand": {"coverages": {"max": 1, "count": True, "select": ["id"]}, "other": {"max": 2}}}
        parent = {"id": "a1", "coverages": {"items": [{"id": "c1"}], "next": "next-child"},
                  "other": {"items": [{"id": "d1"}], "next": "other-child"}}
        nxt = cisco_iq.next_relationship_request(req, parent, "coverages")
        self.assertEqual(nxt["expand"]["coverages"], {"max": 1, "select": ["id"], "after": "next-child"})
        self.assertEqual(nxt["expand"]["other"], {"max": 2})
        self.assertTrue(nxt["count"])
        self.assertNotIn("after", nxt)
        self.assertNotIn("after", req["expand"]["coverages"])
        with self.assertRaises(ValueError):
            cisco_iq.next_relationship_request(nxt, parent, "coverages")
        for unsafe in (dict(req, max=2), dict(req, filter="id == 'b1'"), dict(req, after="outer")):
            with self.assertRaises(ValueError):
                cisco_iq.next_relationship_request(unsafe, parent, "coverages")

    def test_two_parents_independent_child_cursors(self):
        """Nested continuation is tracked per parent and relationship; never shared."""
        resp = {"items": [{"id": "p1", "coverages": {"items": [{}], "next": "n1"}},
                          {"id": "p2", "coverages": {"items": [{}], "next": None}}], "after": None}
        pending = cisco_iq.relationship_cursors(resp["items"], ("coverages",))
        self.assertEqual(pending, {("p1", "coverages"): "n1"})
        self.assertIn("next", QL)
        self.assertIn("per parent and per relationship", QL)


class Lint(unittest.TestCase):
    BASE = {"from": "entity:asset.physicalAsset", "max": 100, "orderby": "id asc"}

    def lint(self, **kw):
        return cisco_iq.lint_query({**self.BASE, **kw})

    def test_supported_forms_pass(self):
        for f in ("softwareType == 'IOS-XE'", "softwareType != 'NX-OS' || softwareType == null",
                  "hostname.istartsWith('rtr')", "hostname.iendsWith('-core')", "hostname.contains('rtr')",
                  "serial in ['A', 'B']", "\"env\" in tags", "tags.env == 'prod'",
                  "coverages.exists(c, c.status == 'ACTIVE')", "account != null"):
            with self.subTest(f):
                self.assertEqual(self.lint(filter=f), [])

    def test_unsupported_forms_flagged(self):
        for f, part in (("hostname.startsWith('rtr')", "startsWith"), ("hostname.endsWith('x')", "endsWith"),
                        ("hostname.matches('^r')", "matches"), ("tags.env.icontains('pr')", "tag values"),
                        ("softwareType in [null]", "null is not allowed")):
            with self.subTest(f):
                self.assertTrue(any(part in p for p in self.lint(filter=f)), self.lint(filter=f))

    def test_grouped_rules(self):
        g = {"groupby": {"s": "severity"}, "apply": {"_n": {"fn": "COUNT"}}}
        self.assertTrue(any("select" in p for p in self.lint(select=["id"], **g)))
        self.assertTrue(any("max: 0" in p for p in self.lint(**{**g, "max": 0, "count": True})))

    def test_limits(self):
        self.assertTrue(self.lint(max=500))
        self.assertTrue(self.lint(expand={"coverages": {"max": 101}}))
        self.assertTrue(self.lint(expand={"coverages": {"count": True, "after": "x"}}))
        self.assertTrue(self.lint(count=True, after="c"))

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "q.json"
            f.write_text(json.dumps({**self.BASE, "filter": "hostname.startsWith('r')"}))
            p = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/cisco_iq.py"), "lint-query", "--file", str(f)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("startsWith", p.stdout)


class Docs(unittest.TestCase):
    def test_no_case_sensitive_prefix_recommended(self):
        for name, text in (("SKILL", SKILL), ("query-language", QL), ("query-workflows", QW)):
            for bad in (".startsWith(", ".endsWith("):
                self.assertNotIn(bad, text, f"{name} recommends {bad}")
        self.assertIn("not supported", QL)
        self.assertIn("istartsWith", QL)

    def test_references_agree_on_nulls(self):
        self.assertNotIn("never matches a row where the field is null", QL)
        self.assertIn("|| softwareType == null", QL)
        self.assertIn("&& softwareType != null", QL)
        self.assertIn("path-dependent", SKILL)

    def test_count_removed_with_after(self):
        self.assertIn("remove `count` when you add `after`", SKILL)
        self.assertNotIn("change nothing else, and repeat", SKILL)

    def test_w2_reads_all_results_and_severity_not_widened(self):
        self.assertNotIn("&& result == 'FAIL'", QW)
        self.assertIn("do not widen it to unknowns", QW)
        self.assertNotIn("add `|| severity == null`", SKILL)

    def test_assessed_requires_evaluation_evidence(self):
        self.assertIn("**A. Assessed**: visible, complete, and evaluation evidence", SKILL)
        self.assertIn("`ERROR`", EV)
        self.assertIn("advisory-local", EV)
        self.assertIn("advisory-local", QW)


if __name__ == "__main__":
    unittest.main()
