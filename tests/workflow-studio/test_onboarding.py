"""Offline onboarding contracts. No provider processes, model turns or network calls."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import re
import runpy
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, call, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import composer, controller, export_provider, graph, mcp_lab, onboarding
from workflow_studio import registry, state_mcp, studio, subnet_provider, swamp_graph
from workflow_studio.bgp import Refused

PRIVATE = "private-example-do-not-retain"


def listing(provider="analysis-mcp"):
    return dict(name=provider, version="1.2.3+test", tools=[
        dict(name="analysis_status", inputSchema=dict(type="object")),
        dict(name="analysis_query", description=PRIVATE, annotations=dict(title=PRIVATE),
             inputSchema=dict(type="object", properties={PRIVATE: dict(type="string", default=PRIVATE)},
                              required=[PRIVATE]),
             outputSchema=dict(type="object", examples=[PRIVATE])),
    ])


class DiscoveryTests(unittest.TestCase):
    def test_projection_fingerprints_every_tool_without_persisting_private_fields(self):
        raw = listing()
        projected = onboarding.schema(raw)
        self.assertNotIn(PRIVATE, json.dumps(projected))
        self.assertEqual(list(projected["tools"]), ["analysis_query", "analysis_status"])
        query = projected["tools"]["analysis_query"]
        self.assertEqual((query["parameters"], query["required"]), (1, 1))
        for key in ("inputHash", "outputHash", "annotationsHash"):
            self.assertRegex(query[key], r"^[a-f0-9]{64}$")
        self.assertIsNone(projected["tools"]["analysis_status"]["outputHash"])
        raw["tools"].reverse()
        self.assertEqual(onboarding.schema(raw), projected)

    def test_duplicate_malformed_partial_and_oversized_inventory_refused(self):
        raw = listing()
        tool = raw["tools"][0]
        for snapshot in (
            dict(raw, tools=[]), dict(raw, tools=[tool, tool]), dict(raw, nextCursor="more"),
            dict(raw, tools=[dict(tool, name=f"tool-{i}") for i in range(65)]),
            dict(raw, name="../provider"), dict(raw, version="unknown version"),
            dict(raw, tools=[dict(tool, name="unsafe;tool")]),
            dict(raw, tools=[dict(tool, outputSchema="text")]),
            dict(raw, tools=[dict(tool, inputSchema={"type": "array"})]),
            dict(raw, tools=[dict(tool, inputSchema=dict(type="object", required=["missing"]))]),
            dict(raw, tools=[dict(tool, inputSchema=dict(type="object", properties={"x": {}},
                                                       required=["x", "x"]))]),
        ):
            with self.subTest(snapshot=snapshot), self.assertRaises(Refused):
                onboarding.schema(snapshot)

    def test_project_only_after_final_page_and_reject_cross_page_duplicate(self):
        raw = listing()
        meta = dict(protocolVersion="2025-06-18", capabilities={"tools": {}},
                    serverInfo=dict(name=raw["name"], version=raw["version"]))
        for last in (1, 0):
            rpc = AsyncMock(side_effect=[meta, None, dict(tools=raw["tools"][:1], nextCursor="more"),
                                         dict(tools=[raw["tools"][last]])])
            found = asyncio.run(export_provider._listing(rpc, raw["name"]))
            self.assertEqual(rpc.await_args_list[2:], [call("tools/list"), call("tools/list", cursor="more")])
            if last:
                self.assertEqual(onboarding.schema(found), onboarding.schema(raw))
            else:
                with self.assertRaises(Refused):
                    onboarding.schema(found)

    def test_dynamic_review_detects_changes_even_in_undispatched_tools(self):
        raw = listing()
        proposal = onboarding.candidate("network-data-analysis", snapshot=raw)
        self.assertEqual(proposal["existing"], [registry.ROWS])
        self.assertNotIn(PRIVATE, json.dumps(proposal))
        self.assertTrue(onboarding.review(proposal, raw)["verified"])
        with self.assertRaises(Refused):
            onboarding.review(proposal)
        for key, value in (("inputSchema", dict(type="object")), ("outputSchema", None),
                           ("annotations", dict(readOnlyHint=True)), ("name", "renamed_query")):
            changed = deepcopy(raw)
            changed["tools"][1][key] = value
            with self.subTest(field=key), self.assertRaises(Refused):
                onboarding.review(proposal, changed)
        with self.assertRaises(Refused):
            onboarding.review(proposal, dict(raw, version="1.3.0"))


class ProposalTests(unittest.TestCase):
    def test_provider_queue_counts_multiple_dependencies_without_promoting_any(self):
        queue = runpy.run_path(str(ROOT / "scripts/workflow-onboard.py"))["provider_queue"]
        rows = onboarding.inventory()
        groups = queue(rows)
        self.assertEqual(len(groups), len({g["provider"] for g in groups}))
        self.assertEqual(sum(g["pending"] for g in groups),
                         sum(len(row["servers"]) for row in rows if row["state"] == "candidate"))
        for group in groups:
            matches = [row for row in rows if row["state"] == "candidate" and group["provider"] in row["servers"]]
            self.assertEqual([row["skill"] for row in matches], group["skills"])
            self.assertEqual(sum(group[k] for k in ("single", "multiple", "external")), group["pending"])
        self.assertEqual(queue([dict(state="bound", servers=["already-reviewed"])]), [])

    def test_inventory_exhaustively_distinguishes_candidates_and_reviewed_operations(self):
        rows = onboarding.inventory()
        catalog = graph.catalog()
        self.assertEqual([row["skill"] for row in rows], sorted(catalog))
        reviewed = set(registry.OPERATIONS) | set(graph.READS) | {graph.ADVICE}
        self.assertEqual({op for row in rows for op in row["operations"]}, reviewed)
        for row in rows:
            skill = row["skill"]
            self.assertEqual(row["skillHash"], catalog[skill]["sha256"])
            self.assertEqual(row["operations"], sorted(op for op in reviewed if op.startswith(skill + ".")))
            self.assertEqual(row["state"], "bound" if row["operations"] else "candidate")
            self.assertEqual(bool(row["reason"]), not row["operations"])
        by_name = {row["skill"]: row["group"] for row in rows}
        for skill, expected in (("anta-validation", "single"), ("aap-automation", "multiple"),
                                ("aci-fabric-audit", "component"), ("token-tracker", "local"),
                                ("eve-lab-topology-build", "external"), ("network-data-analysis", "bound")):
            self.assertEqual(by_name[skill], expected)

    def test_ops_bindings_cover_only_reviewed_tools(self):
        bindings = onboarding.bindings()
        ops = {entry["operation"]: entry for group in bindings.values()
               for entry in group if entry["source"] == "ops"}
        self.assertEqual(set(ops), set(registry.OPERATIONS))
        self.assertEqual(ops[registry.ROWS]["tools"], ["analysis_status", "analysis_datasets"])
        self.assertEqual(ops[registry.LIMITS]["tools"], ["result_status"])
        self.assertNotIn("anta-validation", bindings)
        with patch.dict(export_provider.TOOLS, {registry.ROWS: ("analysis_status", "analysis_status")}):
            with self.assertRaises(ValueError):
                onboarding.bindings()

    def test_multiserver_selection_requires_a_declared_matching_provider(self):
        proposal = onboarding.candidate("aap-automation")
        self.assertIsNone(proposal["selected"])
        self.assertGreater(len(proposal["providers"]), 1)
        first, second = proposal["providers"][:2]
        raw = listing(first)
        for choice in (None, second, "undeclared"):
            with self.subTest(provider=choice), self.assertRaises(Refused):
                onboarding.candidate("aap-automation", choice, raw)
        selected = onboarding.candidate("aap-automation", first, raw)
        self.assertEqual(selected["selected"], first)
        self.assertFalse(onboarding.review(selected, raw)["enabled"])
        row = graph.catalog()["aap-automation"]
        with self.assertRaises(Refused):
            onboarding.catalog_entry("aap-automation", dict(row, servers=[first, first]))

    def test_even_refingerprinted_proposal_cannot_grant_execution(self):
        proposal = onboarding.candidate("anta-validation")
        self.assertEqual(proposal["selected"], "anta-mcp")
        self.assertEqual(proposal["state"], "disabled")
        self.assertIs(proposal["enabled"], False)
        self.assertEqual(proposal["engines"], ["native", "swamp"])
        self.assertEqual(onboarding.review(proposal)["fingerprint"], proposal["fingerprint"])
        for change in (dict(enabled=True), dict(state="bound"), dict(checks=[]),
                       dict(review=dict(proposal["review"], tools=["arbitrary"]))):
            forged = dict(proposal, **change)
            del forged["fingerprint"]
            forged["fingerprint"] = studio.digest(forged)
            with self.subTest(change=change), self.assertRaises(Refused):
                onboarding.review(forged)

    def test_changed_skill_hash_blocks_inventory_description_proposal_and_review(self):
        skill = "anta-validation"
        original = onboarding.candidate(skill)
        catalog = graph.catalog()
        changed = {**catalog, skill: dict(catalog[skill], sha256="0"*64)}
        with patch.object(graph, "catalog", return_value=changed):
            for action, args in ((onboarding.inventory, ()), (onboarding.describe, (skill,)),
                                 (onboarding.candidate, (skill,)), (onboarding.review, (original,))):
                with self.subTest(action=action.__name__), self.assertRaises(Refused):
                    action(*args)


class ChatAdmissionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name).resolve()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.calls = []
        for module, name in ((mcp_lab, "scope"), (controller, "verify"), (state_mcp, "pin"),
                             (subnet_provider, "binding"), (export_provider, "binding"),
                             (export_provider, "discover"), (graph, "run"), (registry, "run"),
                             (swamp_graph, "run")):
            guard = patch.object(module, name, side_effect=AssertionError("Unexpected call to " + name))
            self.addCleanup(guard.stop)
            self.calls.append(guard.start())

    def tearDown(self):
        for guard in self.calls:
            guard.assert_not_called()

    def chat(self, command):
        args = composer.parse("compose " + command)
        message, report = composer.perform(self.db, self.directory, "offline", *args, {}, lambda *_: None)
        self.assertIsNone(report)
        return message

    def test_coverage_and_search_explain_readiness_without_binding(self):
        summary = self.chat("coverage")
        self.assertIn(f"{len(graph.catalog())} selectable skills", summary)
        self.assertIn(onboarding.summary(), summary)
        self.assertIn("Review queue", summary)
        self.assertIn("aap-ansible-mcp", self.chat("coverage aap-automation"))
        self.assertIn("Verified private snapshot", self.chat("coverage pyats-state-compare"))
        self.assertIn("Reviewed CSV export alias", self.chat("coverage network-data-analysis"))
        why = onboarding.catalog_entry("anta-validation", graph.catalog()["anta-validation"])["reason"]
        self.assertIn(why, self.chat("coverage anta-validation"))
        self.assertIn(why, self.chat("skills anta-validation"))
        for text in ("coverage missing-skill", "coverage ../path", "coverage token-tracker extra"):
            with self.subTest(text=text), self.assertRaises(Refused):
                self.chat(text)

    def test_both_engines_can_preview_but_never_publish_or_execute_unbound_skill(self):
        for engine in ("native", "swamp"):
            name = "trial-" + engine
            draft = self.chat(f"draft {name} new {engine} step:anta-validation")
            self.assertIn("Blocked", draft)
            review = re.search(r"Review ([a-f0-9]{16})", draft)[1]
            for command in (f"save {name} {review}", f"run {name} v1 {engine} ops"):
                with self.subTest(command=command), self.assertRaises(Refused):
                    self.chat(command)

    def test_every_pending_skill_is_disabled_before_provider_access_in_both_engines(self):
        for row in onboarding.inventory():
            if row["state"] != "candidate":
                continue
            name = row["skill"]
            proposal = onboarding.candidate(name)
            self.assertFalse(onboarding.review(proposal)["enabled"])
            for engine in proposal["engines"]:
                with self.subTest(skill=name, engine=engine):
                    with self.assertRaises(Refused) as refusal:
                        self.chat(f"draft-ops trial new {engine} R1 x:{name} r:studio.report:x")
                    self.assertEqual(str(refusal.exception), row["reason"])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM compositions").fetchone()[0], 0)

    def test_unknown_later_step_is_refused_before_local_or_lab_binding_in_both_engines(self):
        reason = onboarding.catalog_entry("anta-validation", graph.catalog()["anta-validation"])["reason"]
        for scope, first in (("local", "x:subnet-calculator.summary=192.0.2.0/24"),
                             ("local", "x:network-data-analysis.rows=sample"),
                             ("R1,R2", "x:cml-lab-lifecycle.status")):
            for engine in ("native", "swamp"):
                with self.subTest(scope=scope, first=first, engine=engine):
                    with self.assertRaises(Refused) as refused:
                        self.chat(f"draft-ops trial new {engine} {scope} {first} y:anta-validation r:studio.report:x,y")
                    self.assertEqual(str(refused.exception), reason)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM compositions").fetchone()[0], 0)

    def test_discovery_of_a_tool_does_not_authorize_it_on_a_bound_skill(self):
        snapshot = listing()
        proposal = onboarding.candidate("network-data-analysis", snapshot=snapshot)
        self.assertTrue(onboarding.review(proposal, snapshot)["verified"])
        for engine in ("native", "swamp"):
            with self.subTest(engine=engine), self.assertRaisesRegex(Refused, "compose coverage network-data-analysis"):
                self.chat(f"draft-ops trial new {engine} local x:network-data-analysis.analysis_query r:studio.report:x")


if __name__ == "__main__":
    unittest.main()
