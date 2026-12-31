"""Offline contracts. Direct --swamp mode also exercises a fresh local Swamp repo."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from workflow_studio import graph, swamp_catalog


class CatalogTests(unittest.TestCase):
    def test_inventory_and_coverage(self):
        rows = swamp_catalog.snapshot()
        self.assertEqual([row["id"] for row in rows], sorted(graph.catalog()))
        for source, routes in (("fixture", graph.READS), ("cml", graph.LIVE),
                               ("mcp", graph.MCP_LIVE)):
            ops = {op["operation"] for row in rows for op in row["operations"]
                   if op["source"] == source}
            self.assertEqual(ops, {*routes, graph.ADVICE})
        for row in rows:
            self.assertEqual(bool(row["blocker"]), not row["operations"])
            for op in row["operations"]:
                self.assertEqual(op["operation"].split(".")[0], row["id"])
                if op["source"] != "mcp" or op["operation"] == graph.ADVICE:
                    self.assertEqual(op["tools"], [])

    def test_only_reviewed_tools(self):
        routes = {op["operation"]: op for row in swamp_catalog.snapshot()
                  for op in row["operations"] if op["source"] == "mcp"}
        for name in ("pyats-routing.bgp", "pyats-network.management", "pyats-health-check.cpu",
                     "pyats-health-check.memory", "pyats-health-check.version", "pyats-topology.cdp"):
            self.assertEqual(routes[name]["tools"], ["pyats_list_devices", "pyats_run_show_command"])
            self.assertEqual(routes[name]["provider"], "pyats-mcp")
        nodes = routes["cml-node-operations.booted"]
        self.assertEqual(nodes["tools"], ["get_nodes_for_cml_lab"])
        self.assertEqual(nodes["provider"], "cml-mcp")
        with patch.dict(graph.MCP_LIVE, {"unreviewed.change": "changes"}):
            with self.assertRaisesRegex(ValueError, "Review MCP"):
                swamp_catalog.snapshot()

    def test_skill_pin_and_fields(self):
        skill = graph.catalog()["pyats-routing"]
        for fields in (dict(sha256="0" * 64), dict(path="../unexpected"),
                       dict(description="${{ env.UNTRUSTED }}"), dict(servers=["../../server"]),
                       dict(availability="approved")):
            with self.subTest(fields=fields), patch.dict(skill, fields):
                with self.assertRaises(ValueError):
                    swamp_catalog.snapshot()

    def test_metadata_stays_data(self):
        description = 'Quote " and `backtick` with ) and an untrusted suffix //'
        fields = dict(description=description, settings="private-sentinel", instructions="private-sentinel")
        with patch.dict(graph.catalog()["pyats-routing"], fields):
            rendered = swamp_catalog.render().decode()
            self.assertNotIn("private-sentinel", rendered)
            encoded = re.search(r"^const embedded = (.*);$", rendered, re.M)[1]
            value = json.loads(json.loads(encoded))
            payload = json.dumps(value["skills"], sort_keys=True, separators=(",", ":")).encode()
            self.assertEqual(value["digest"], hashlib.sha256(payload).hexdigest())
            entry = next(s for s in value["skills"] if s["id"] == "pyats-routing")
            self.assertEqual(entry["description"], description)
            expected = {"id", "sha256", "description", "availability", "components", "servers",
                        "operations", "blocker"}
            self.assertEqual(set(entry), expected)

    def test_immutable_staging(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            path = swamp_catalog.stage(repo)
            self.assertEqual(path, swamp_catalog.stage(repo, check=True))
            with self.assertRaises(FileExistsError):
                swamp_catalog.stage(repo)
            path.write_text("different")
            with self.assertRaisesRegex(ValueError, "Stale"):
                swamp_catalog.stage(repo, check=True)
            self.assertEqual(path.read_text(), "different")

    def test_symlink_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "extensions").symlink_to(repo)
            with self.assertRaisesRegex(ValueError, "local behaviors"):
                swamp_catalog.stage(repo)
            self.assertFalse((repo / "behaviors").exists())


def live():
    """Opt-in verification. No device, agent, or Studio run needed."""
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)

        def cli(*args, success=True):
            proc = subprocess.run(["swamp", *args, "--json", "--no-telemetry"], cwd=repo,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            if success:
                proc.check_returncode()
            elif proc.returncode == 0:
                raise AssertionError("Swamp accepted an invalid discovery request")
            return proc.stdout

        def lookup(method, **params):
            inputs = []
            for key, val in params.items():
                spec = f"{key}:json={json.dumps(val)}" if isinstance(val, list) else f"{key}={val}"
                inputs.extend(["--input", spec])
            cli("behavior", "run", "index", method, *inputs)
            raw = cli("data", "query", f'behaviorName == "index" && name == "{method}" && isLatest',
                      "--single", "--select", "content")
            result = json.loads(raw)
            return result.get("content", result)

        cli("repo", "init", ".", "--tool", "none")
        swamp_catalog.stage(repo)
        cli("behavior", "create", "@calcuttin/netclaw-catalog", "index")
        check = unittest.TestCase()
        rows = swamp_catalog.snapshot()
        overview = lookup("coverage")
        counts = overview["stats"]
        check.assertEqual(counts["matched"], len(rows))
        check.assertEqual(counts["draftOnly"], sum(not r["operations"] for r in rows))
        check.assertEqual(counts["external"], sum(r["availability"] == "external" for r in rows))
        expected = [r for r in rows if any(op["source"] == "mcp" for op in r["operations"])]
        check.assertEqual(lookup("search", source="mcp")["skills"], expected[:10])
        check.assertEqual(lookup("search", page=2)["skills"], rows[10:20])
        expected_show = {row["id"] for row in rows if any(
            "pyats_run_show_command" in op["tools"] for op in row["operations"])}
        check.assertTrue({"pyats-network", "pyats-routing", "pyats-health-check", "pyats-topology"}
                         <= expected_show)
        matches = lookup("search", term="pyats_run_show_command", source="mcp")["skills"]
        check.assertTrue(expected_show <= {row["id"] for row in matches})
        check.assertEqual(lookup("search", term="no-such-catalog-item")["skills"], [])
        for name in ("pyats-network", "pyats-routing", "slack-report-delivery"):
            row = next(r for r in rows if r["id"] == name)
            check.assertEqual(lookup("describe", skill=name)["skills"], [row])

        def compare(*names):
            comparison = lookup("compare", skills=list(names))
            check.assertEqual(comparison["skills"], list(names))
            check.assertEqual(comparison["digest"], overview["digest"])
            return {entry["source"]: entry for entry in comparison["sources"]}

        lab = compare("cml-node-operations", "pyats-routing", "pyats-network")
        check.assertEqual({k for k, v in lab.items() if v["compatible"]}, {"mcp"})
        check.assertEqual(lab["cml"]["unboundSkills"], ["pyats-network"])
        check.assertEqual({op["operation"] for op in lab["mcp"]["operations"]},
                          {"cml-node-operations.booted", "pyats-routing.bgp", "pyats-network.management"})
        route = compare("pyats-routing")
        check.assertTrue(route["fixture"]["compatible"])
        for source in ("mcp", "cml"):
            check.assertFalse(route[source]["compatible"])
            check.assertEqual(route[source]["missingReads"], ["nodes"])
        blocked = compare("pyats-troubleshoot", "slack-report-delivery")
        for entry in blocked.values():
            check.assertFalse(entry["compatible"])
            check.assertEqual(entry["unboundSkills"], ["slack-report-delivery"])
            check.assertTrue(entry["missingReads"])

        def compiled(source, reads, *, advice=False, threshold=None):
            ops = reads + ([graph.ADVICE] if advice else [])
            options = {} if threshold is None else {"threshold": threshold}
            draft = lookup("plan", source=source, operations=ops, **options)
            check.assertEqual(draft["source"], source)
            check.assertEqual(draft["digest"], overview["digest"])
            check.assertTrue(draft["compatible"])
            check.assertEqual(draft["blockers"], [])
            result = graph.compile_plan(draft["tokens"], live=source != "fixture", mcp=source == "mcp")
            check.assertEqual(result["blockers"], [])
            steps = result["steps"]
            expected = reads + [graph.ASSESS, graph.REPORT] + ([graph.ADVICE] if advice else [])
            check.assertEqual([step["op"] for step in steps], expected)
            join = steps[len(reads)]
            check.assertEqual(join["after"], [step["id"] for step in steps[:len(reads)]])
            check.assertEqual(join["threshold"], 75 if threshold is None else threshold)
            if advice:
                check.assertEqual(steps[-1]["when"], "exception")
            return draft

        nodes, peers = "cml-node-operations.booted", "pyats-routing.bgp"
        cpu, ram = "pyats-health-check.cpu", "pyats-health-check.memory"
        check.assertEqual(compiled("fixture", [ram, peers], threshold=0)["threshold"], 0)
        check.assertEqual(compiled("fixture", [cpu], advice=True)["threshold"], 75)
        check.assertIsNone(compiled("cml", [peers, nodes])["threshold"])
        full = [nodes, "pyats-network.management", peers, cpu, ram,
                "pyats-health-check.version", "pyats-topology.cdp"]
        check.assertEqual(compiled("mcp", full, advice=True, threshold=100)["threshold"], 100)

        for source, ops, options in (
            ("mcp", full + ["slack-report-delivery"], {}),
            ("mcp", [nodes, peers, "pyats-health-check"], {}),
            ("cml", [nodes, peers, cpu], {}),
            ("mcp", [peers], {}),
            ("fixture", [graph.ADVICE], {}),
            ("fixture", [cpu, cpu], {}),
            ("fixture", [graph.ADVICE, cpu], {}),
            ("fixture", [peers, "pyats-routing.unknown"], {}),
            ("fixture", ["unknown-private-selection", peers], {}),
            ("mcp", [nodes, peers], {"threshold": 75}),
        ):
            draft = lookup("plan", source=source, operations=ops, **options)
            check.assertFalse(draft["compatible"])
            check.assertTrue(draft["blockers"])
            check.assertEqual(draft["tokens"], [])
            check.assertNotIn("unknown-private-selection", json.dumps(draft))
            with check.assertRaises(graph.Refused):
                graph.compile_plan(draft["tokens"], live=source != "fixture", mcp=source == "mcp")

        for source, ops, extra in (
            ("fixture", [], []),
            ("mcp", [nodes] * 15, []),
            ("other", [peers], []),
            ("fixture", [cpu + ":extra"], []),
            ("fixture", [cpu], ["--input", "threshold=-1"]),
            ("fixture", [cpu], ["--input", "threshold=101"]),
            ("fixture", [cpu], ["--input", "threshold=1.5"]),
        ):
            cli("behavior", "run", "index", "plan", "--input", "source=" + source, "--input",
                "operations:json=" + json.dumps(ops), *extra, success=False)

        for method, arg in (("describe", "skill=no-such-catalog-item"), ("search", "page=0"),
                            ("search", "source=unsupported"), ("compare", 'skills:json=[]'),
                            ("compare", 'skills:json=["pyats-routing","pyats-routing"]'),
                            ("compare", 'skills:json=["no-such-catalog-item"]')):
            cli("behavior", "run", "index", method, "--input", arg, success=False)
        print("Swamp catalog contracts passed", counts)


if __name__ == "__main__":
    if sys.argv[1:] == ["--swamp"]:
        live()
    else:
        unittest.main()
