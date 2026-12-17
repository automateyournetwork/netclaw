"""Spec 223 (#442): planning rules, equivalent-path recovery, identity joins and the route matrix.

Offline. The reference planner runs the written rules against a synthetic contract; nothing here
was sent to Cisco IQ (mock-tested, not live-validated).
"""
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import reference_planner as rp  # noqa: E402
import render_read_routes  # noqa: E402

ROOT = HERE.parent.parent
SKILL_DIR = ROOT / "workspace/skills/cisco-iq"
SKILL = (SKILL_DIR / "SKILL.md").read_text()
PLANNING = (SKILL_DIR / "references/query-planning.md").read_text()
ROUTES = json.loads((HERE / "fixtures/api-read-routes.json").read_text())

A, F = "entity:assessment.finding", "entity:system.procedureDef"


def contract(**paths):
    records = {
        A: {"f1": {"id": "f1", "procedure": ["p1"]}, "f2": {"id": "f2", "procedure": ["p2"]},
            "f3": {"id": "f3", "procedure": []}},
        F: {"p1": {"id": "p1", "finding": "f1"}, "p2": {"id": "p2", "finding": "f2"}},
    }
    return rp.SyntheticContract(records=records, references={(A, "procedure"): F},
                                back_refs={(F, "procedure"): "finding"}, **paths)


ALL = {(A, "procedure")}


class EquivalentPaths(unittest.TestCase):
    def test_fallback_matches_preferred_path(self):
        """Issue #442 reproduction: remove the preferred expansion, keep a reference-based route."""
        original = rp.resolve_related(contract(expandable=ALL, reference_readable=ALL), A, ["f1", "f2", "f3"], "procedure")
        fallback = rp.resolve_related(contract(reference_readable=ALL), A, ["f1", "f2", "f3"], "procedure")
        self.assertEqual(original.paths_tried["procedure"], ["expand"])
        self.assertEqual(fallback.paths_tried["procedure"], ["expand", "reference_read"])
        self.assertEqual(original.facts, fallback.facts)
        self.assertEqual([s.split(" -[")[0] + s.split("]-> ")[1] for v in original.sources.values() for s in v],
                         [s.split(" -[")[0] + s.split("]-> ")[1] for v in fallback.sources.values() for s in v])
        self.assertEqual(fallback.unresolved, {})

    def test_inverse_filter_is_third_choice(self):
        led = rp.resolve_related(contract(inverse_filterable=ALL), A, ["f1", "f2"], "procedure")
        self.assertEqual(led.paths_tried["procedure"], ["expand", "reference_read", "inverse_filter"])
        self.assertEqual(led.facts, {"f1": ["p1"], "f2": ["p2"]})

    def test_no_path_gives_qualified_partial_answer(self):
        led = rp.resolve_related(contract(), A, ["f1", "f2", "f3"], "procedure")
        self.assertEqual(led.covered, [])
        self.assertEqual(led.unresolved, {"f1": "no_path", "f2": "no_path", "f3": "no_path"})
        self.assertEqual(len(led.requested), 3)  # the denominator stays the requested set
        self.assertEqual(led.freshness, "unknown")
        self.assertTrue(led.retrieved_at)

    def test_attempts_are_bounded_and_never_repeat(self):
        c = contract()
        led = rp.resolve_related(c, A, ["f1"], "procedure",
                                 order=("expand", "expand", "reference_read", "inverse_filter", "expand"))
        self.assertLessEqual(len(led.paths_tried["procedure"]), rp.MAX_PATHS)
        self.assertEqual(len(set(led.paths_tried["procedure"])), len(led.paths_tried["procedure"]))

    def test_forbidden_is_terminal(self):
        c = contract(expandable=ALL, reference_readable=ALL, inverse_filterable=ALL, forbidden={F})
        led = rp.resolve_related(c, A, ["f1", "f2"], "procedure")
        self.assertEqual(led.paths_tried["procedure"], ["expand"])
        self.assertEqual(set(led.unresolved.values()), {"forbidden"})
        self.assertFalse(any(call[0] == F for call in c.calls))  # no read of the denied root

    def test_duplicates_do_not_inflate_the_denominator(self):
        led = rp.resolve_related(contract(expandable=ALL), A, ["f1", "f1", "f2"], "procedure")
        self.assertEqual(led.requested, ["f1", "f2"])

    def test_invisible_record_is_not_visible_not_absent(self):
        led = rp.resolve_related(contract(expandable=ALL), A, ["f1", "f9"], "procedure")
        self.assertEqual(led.unresolved, {"f9": "not_visible"})
        self.assertEqual(led.covered, ["f1"])


class IdentityJoins(unittest.TestCase):
    ASSETS = [{"id": "a1", "serial": "FOC1", "model": "model-A", "vendor": "Cisco", "hostname": "rtr-1"},
              {"id": "a2", "serial": "FOC2", "vendor": "Cisco", "hostname": "rtr-2"},
              {"id": "a3", "serial": "FOC2", "vendor": "Cisco", "hostname": "rtr-2b"}]

    def test_physical_natural_key_join(self):
        got = rp.join_population([{"name": "R1", "serial": "foc1", "model": "model-A", "vendor": "cisco"}], self.ASSETS)
        self.assertEqual(got, {"R1": "a1"})

    def test_serial_candidates_and_virtual_identity(self):
        assets = self.ASSETS + [{"id": "v1", "deviceIdentifier": "vm-A", "serial": None}]
        records = [{"name": "physical", "serial": "FOC1", "vendor": "Cisco"},
                   {"name": "wrong", "serial": "FOC1", "model": "model-B", "vendor": "Cisco"},
                   {"name": "virtual", "deviceIdentifier": "vm-A"}]
        self.assertEqual(rp.join_population(records, assets),
                         {"physical": "ambiguous", "wrong": "ambiguous", "virtual": "v1"})

    def test_hostname_alone_never_joins(self):
        got = rp.join_population([{"name": "R1", "hostname": "rtr-1"}], self.ASSETS)
        self.assertEqual(got, {"R1": "ambiguous"})

    def test_two_candidates_are_ambiguous(self):
        got = rp.join_population([{"name": "R2", "serial": "FOC2", "vendor": "Cisco"}], self.ASSETS)
        self.assertEqual(got, {"R2": "ambiguous"})

    def test_no_match_is_not_found(self):
        got = rp.join_population([{"name": "R9", "serial": "X", "vendor": "Cisco"}], self.ASSETS)
        self.assertEqual(got, {"R9": "not_found"})


class SkillText(unittest.TestCase):
    def test_no_mandatory_asset_first_start(self):
        self.assertIn("no fixed starting entity", SKILL)
        self.assertIn("regression material, not an allowlist", SKILL)

    def test_planning_rules_stated(self):
        for phrase in ("At most **3 paths per fact**", "`FORBIDDEN` ends the fact", "Never join on hostname alone",
                       "qualified partial answer", "freshness is **unknown**", "**requested**",
                       "Discovery never grants permission"):
            self.assertIn(phrase, PLANNING)
        self.assertIn("references/query-planning.md", SKILL)
        self.assertIn("references/coverage-entitlement.md", SKILL)

    def test_planner_bound_matches_text(self):
        self.assertEqual(rp.MAX_PATHS, 3)


class RouteMatrix(unittest.TestCase):
    def test_matrix_matches_fixture(self):
        text = (SKILL_DIR / "references/api-coverage.md").read_text()
        self.assertEqual(text, render_read_routes.render(ROUTES))

    def test_current_namespaces_and_every_gap_named(self):
        self.assertEqual({r["namespace"] for r in ROUTES["routes"]},
                         {"assessment", "asset", "iam", "product", "system"})
        text = (SKILL_DIR / "references/api-coverage.md").read_text()
        for r in ROUTES["routes"]:
            if r["route"] == "gap":
                self.assertIn(f"`{r['method']} {r['path']}`", text)

    def test_no_products_list_root(self):
        roots = {r["target"] for r in ROUTES["routes"] if r["route"] == "root"}
        self.assertIn("entity:product.securityAdvisory", roots)
        self.assertNotIn("entity:product.product", roots)

    def test_current_and_historical_totals(self):
        from collections import Counter
        rows = ROUTES["routes"]
        delta = ROUTES["comparison"]
        self.assertEqual(Counter(r["route"] for r in rows), dict(root=64, expand=28, record=64, gap=10))
        self.assertEqual(len({(r["namespace"], r["method"], r["path"]) for r in rows}), 166)
        self.assertEqual(len(delta["added"]), 8)
        self.assertEqual(len(delta["historical_only"]), 13)
        prior = [r for r in rows if [r["namespace"], r["method"], r["path"]] not in delta["added"]]
        prior += delta["historical_only"]
        self.assertEqual(len(prior), 171)
        self.assertEqual(Counter(r["route"] for r in prior), dict(root=66, expand=29, record=66, gap=10))

    def test_hyphenated_namespace_is_a_historical_root(self):
        roots = {r["target"] for r in ROUTES["comparison"]["historical_only"] if r["route"] == "root"}
        self.assertIn("entity:service-delivery.workspace", roots)
        self.assertIn("entity:automation.testcase", roots)

    def test_matrix_is_labelled_unverified(self):
        self.assertIn("Documented, not live-verified", (SKILL_DIR / "references/api-coverage.md").read_text())


if __name__ == "__main__":
    unittest.main()
