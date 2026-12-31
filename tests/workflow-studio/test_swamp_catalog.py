"""Offline contracts. Direct --swamp mode also exercises a fresh local Swamp repo."""
from collections import Counter
from dataclasses import asdict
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
from workflow_studio import controller, export_provider, graph, onboarding, registry, state_mcp, subnet_provider, swamp_catalog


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
            info = onboarding.catalog_entry(row["id"], graph.catalog()[row["id"]])
            self.assertEqual({field: row[field] for field in ("state", "group", "reason", "prerequisites")}, info)
            self.assertEqual(row["state"], "bound" if row["operations"] else "candidate")
            self.assertEqual(row["blocker"], "" if row["operations"] else info["reason"])
            self.assertEqual(bool(row["blocker"]), not row["operations"])
            for op in row["operations"]:
                self.assertEqual(op["operation"].split(".")[0], row["id"])
                if op["source"] not in ("mcp", "ops") or op["operation"] == graph.ADVICE:
                    self.assertEqual(op["tools"], [])

    def test_public_contract_projection(self):
        with patch.object(state_mcp, "pin", side_effect=AssertionError("private baseline")), \
                patch.object(export_provider, "binding", side_effect=AssertionError("private export")), \
                patch.object(subnet_provider, "binding", side_effect=AssertionError("local binding")), \
                patch.object(controller, "verify", side_effect=AssertionError("installed runtime")):
            records = {op["operation"]: op for row in swamp_catalog.snapshot()
                       for op in row["operations"] if op["source"] == "ops"}
        self.assertEqual(records.keys(), registry.OPERATIONS.keys())
        for key, rule in registry.OPERATIONS.items():
            item = records[key]
            self.assertEqual(item, dict(operation=key, source="ops", tools=item["tools"], **asdict(rule)))
        for key, names in controller.TOOLS.items():
            self.assertEqual(records[key]["tools"], list(names))
        self.assertEqual(records[registry.SUBNET]["tools"], list(subnet_provider.TOOLS.values()))
        self.assertEqual(records[registry.ROWS]["tools"], ["analysis_status", "analysis_datasets"])
        self.assertEqual(records[registry.LIMITS]["tools"], ["result_status"])
        for op, provider in export_provider.PROVIDERS.items():
            self.assertEqual(records[op]["provider"], provider)
            self.assertEqual(records[op]["dependency"], "none")
            self.assertEqual(records[op]["effect"], "read")
        self.assertEqual(records[registry.CAPTURE]["tools"], ["pyats_list_devices", "pyats_state_snapshot"])
        self.assertEqual(records[registry.COMPARE]["tools"], ["pyats_list_devices", "pyats_state_compare"])
        for name, output in ((registry.FLEET, "fleetbgp"), (registry.IMAGES, "images"),
                             (registry.RESOURCES, "resources")):
            self.assertEqual(records[name], dict(operation=name, output=output, source="ops",
                provider="pyats-mcp", dependency="status", effect="read", version=1, argument="none",
                tools=["pyats_list_devices", "pyats_run_show_command_multi"]))
        with patch.dict(controller.TOOLS, {"unreviewed.read": ("unexpected",)}):
            with self.assertRaisesRegex(ValueError, "tool mapping"):
                swamp_catalog.snapshot()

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
                        "operations", "blocker", "state", "group", "reason", "prerequisites"}
            self.assertEqual(set(entry), expected)

    def test_refuse_inconsistent_or_unsafe_onboarding(self):
        original = onboarding.catalog_entry

        for bad in (dict(state="bound"), dict(group=""), dict(reason=""),
                    dict(reason="${{ env.UNTRUSTED }}"), dict(prerequisites=["private\nvalue"])):
            def invalid(name, entry):
                info = original(name, entry)
                return {**info, **bad} if name == "slack-report-delivery" else info

            with self.subTest(fields=bad), patch.object(onboarding, "catalog_entry", side_effect=invalid):
                with self.assertRaisesRegex(ValueError, "onboarding"):
                    swamp_catalog.snapshot()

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
        reasons = Counter((r["group"], r["reason"]) for r in rows if not r["operations"])
        check.assertCountEqual(overview["unboundReasons"], [
            dict(group=group, reason=reason, count=n) for (group, reason), n in reasons.items()])
        check.assertEqual(counts["external"], sum(r["availability"] == "external" for r in rows))
        expected = [r for r in rows if any(op["source"] == "mcp" for op in r["operations"])]
        check.assertEqual(lookup("search", source="mcp")["skills"], expected[:10])
        registered = [r for r in rows if any(op["source"] == "ops" for op in r["operations"])]
        check.assertEqual(counts["ops"], len(registered))
        check.assertEqual(lookup("search", source="ops")["skills"], registered[:10])
        check.assertEqual(lookup("search", term="get_all_links_for_lab")["skills"][0]["id"],
                          "cml-topology-builder")
        check.assertEqual(lookup("search", page=2)["skills"], rows[10:20])
        expected_show = {row["id"] for row in rows if any(
            op["source"] == "mcp" and "pyats_run_show_command" in op["tools"] for op in row["operations"])}
        check.assertTrue({"pyats-network", "pyats-routing", "pyats-health-check", "pyats-topology"}
                         <= expected_show)
        matches = lookup("search", term="pyats_run_show_command", source="mcp")["skills"]
        check.assertTrue(expected_show <= {row["id"] for row in matches})
        fleet = [registry.FLEET, registry.IMAGES, registry.RESOURCES]
        matches = lookup("search", term="pyats_run_show_command_multi", source="ops")["skills"]
        check.assertCountEqual([row["id"] for row in matches], [op.split(".")[0] for op in fleet])
        check.assertEqual(lookup("search", term="no-such-catalog-item")["skills"], [])
        for name in ("pyats-network", "pyats-routing", "network-data-analysis", "result-analysis",
                     "slack-report-delivery"):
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
        check.assertEqual(route["ops"]["missingReads"], ["status"])
        check.assertTrue(compare("cml-lab-lifecycle", "pyats-state-compare")["ops"]["compatible"])
        supported = compare("cml-lab-lifecycle", *(op.split(".")[0] for op in fleet))
        check.assertEqual([key for key, row in supported.items() if row["compatible"]], ["ops"])
        check.assertTrue(compare("subnet-calculator")["ops"]["compatible"])
        check.assertTrue(compare("network-data-analysis", "result-analysis")["ops"]["compatible"])
        for source in ("mcp", "cml"):
            check.assertFalse(route[source]["compatible"])
            check.assertEqual(route[source]["missingReads"], ["nodes"])
        blocked = compare("pyats-troubleshoot", "slack-report-delivery")
        check.assertEqual(set(blocked), {"fixture", "cml", "mcp", "ops"})
        for source, entry in blocked.items():
            check.assertFalse(entry["compatible"])
            # Only v2 supports the local advice step. Neither requested skill
            # contributes a registered operation to a v3 graph.
            expected = ["pyats-troubleshoot", "slack-report-delivery"] if source == "ops" else ["slack-report-delivery"]
            check.assertEqual(entry["unboundSkills"], expected)
            check.assertEqual([op["operation"] for op in entry["operations"]],
                              [] if source == "ops" else [graph.ADVICE])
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

        def operations(ids, params=None):
            options = {} if params is None else dict(params=params)
            result = lookup("plan", source="ops", operations=ids, **options)
            check.assertTrue(result["compatible"], result["blockers"])
            check.assertIsNone(result["threshold"])
            check.assertEqual(result["digest"], overview["digest"])
            tokens = result["tokens"]
            # Exercise the actual registry compiler without accessing any private
            # device data, calculator host, CSV exports or snapshot files.
            scope = {"routers": ["offline"]} if set(ids) - registry.LOCAL else None
            with patch.object(subnet_provider, "binding", return_value="a"*64), \
                    patch.object(export_provider, "binding", return_value="c"*64), \
                    patch.object(state_mcp, "pin", return_value="b"*64):
                graph_data = registry.compile_plan(tokens, repo, scope)
            steps = graph_data["steps"]
            check.assertEqual([s["op"] for s in steps], ids + [graph.REPORT])
            check.assertEqual(steps[-1]["after"], [s["id"] for s in steps[:-1]])
            for step in steps[:-1]:
                if registry.OPERATIONS[step["op"]].dependency == "status":
                    check.assertEqual(step["when"], "ready")
                    check.assertEqual(step["after"], ["power"])
                else:
                    check.assertEqual(step["after"], [])
            return tokens

        net, power = registry.SUBNET, registry.STATUS
        capture, delta = registry.CAPTURE, registry.COMPARE
        dataset, limits = registry.ROWS, registry.LIMITS
        export = dict(at=1, export="cml-run")
        addr = dict(at=1, cidr="192.0.2.0/24")
        ref = dict(at=3, reference="bref")
        check.assertEqual(operations([net, power, delta], [addr, ref]), [
            "net:subnet-calculator.summary=192.0.2.0/24", "power:cml-lab-lifecycle.status",
            "delta:pyats-state-compare.compare=bref:power", "r:studio.report:net,power,delta"])
        operations([power, registry.CAPACITY, registry.LINKS, *full])
        operations([power, "pyats-config-mgmt.prechange-bgp", "pyats-config-mgmt.prechange-management"])
        check.assertEqual(operations([power, *fleet]), [
            "power:cml-lab-lifecycle.status", "fleetbgp:pyats-parallel-ops.bgp:power",
            "images:pyats-upgrade-readiness.images:power", "resources:pyats-platform-health.resources:power",
            "r:studio.report:power,fleetbgp,images,resources"])
        operations([power, capture], [dict(at=2, reference="capture-1")])
        operations([registry.CAPACITY])
        check.assertEqual(operations([dataset, limits], [export]), [
            "dataset:network-data-analysis.rows=cml-run", "limits:result-analysis.limits",
            "r:studio.report:dataset,limits"])
        operations([limits])
        operations([dataset, net, power, peers, limits], [export, dict(addr, at=2)])
        operations([net] * 15, [dict(at=i, cidr=f"2001:db8:{i}::/48") for i in range(1, 16)])
        candidate = next(r for r in rows if r["id"] == "slack-report-delivery")
        for source in ("ops", "mcp"):
            blocked = lookup("plan", source=source, operations=[candidate["id"] + ".send"])
            check.assertIn(candidate["id"] + " - " + candidate["reason"], blocked["blockers"])
            check.assertEqual(blocked["tokens"], [])
        for ids, options in (
            ([dataset], {}),
            ([dataset], dict(params=[dict(export, export="../bad")])),
            ([dataset], dict(params=[dict(export, reference="bref")])),
            ([dataset], dict(params=[addr])),
            ([dataset, dataset], dict(params=[export, dict(export, at=2)])),
            ([limits, limits], {}),
            ([limits], dict(params=[export])),
            ([net], dict(params=[dict(addr, export="cml-run")])),
            ([power, delta], dict(params=[dict(export, at=2, reference="bref")])),
            ([delta], dict(params=[dict(at=1, reference="first")])),
            ([peers, power], {}),
            ([*fleet, power], {}),
            ([power, registry.IMAGES], dict(params=[dict(addr, at=2)])),
            ([power, registry.FLEET, registry.FLEET], {}),
            ([power, power], {}),
            ([power, graph.ADVICE], {}),
            ([power, capture, delta], dict(params=[dict(at=2, reference="first"), ref])),
            ([power, capture], {}),
            ([power, delta], dict(params=[dict(at=2, reference="../bad")])),
            ([net], dict(params=[dict(at=1, reference="wrong")])),
            ([net], dict(params=[addr, addr])),
            ([net], dict(params=[dict(addr, at=2)])),
            ([power], dict(params=[addr])),
            ([power, cpu], dict(threshold=80)),
            ([net], {}),
            *[([net], dict(params=[dict(at=1, cidr=value)])) for value in
              ["192.0.2.1/24", "192.0.2.256/32", "::ffff:192.0.2.1/128", "2001:db8::1/64", "::/129"]],
        ):
            blocked = lookup("plan", source="ops", operations=ids, **options)
            check.assertFalse(blocked["compatible"])
            check.assertTrue(blocked["blockers"])
            check.assertEqual(blocked["tokens"], [])
            check.assertNotIn("../bad", json.dumps(blocked))

        for source, ops, options in (
            ("mcp", full + ["slack-report-delivery"], {}),
            ("mcp", [peers, nodes, registry.FLEET], {}),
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
            ("ops", [net] * 16, []),
            ("fixture", [cpu], ["--input", 'params:json=[{"at":1,"reference":"wrong"}]']),
            ("ops", [net], ["--input", 'params:json=[{"at":1,"command":"unreviewed"}]']),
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
