"""Private fixture library only. Add --swamp to exercise the real Swamp CLI."""
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import runpy
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import export_provider, registry, state_mcp, studio, subnet_provider, swamp_evidence as evidence
from workflow_studio.bgp import Refused


def publish(home):
    text = studio.execute(home, "compose draft private-case new native secret-label:pyats-routing.bgp "
                          "a:studio.assess:secret-label:75 r:studio.report:a x:pyats-troubleshoot.explain:r")
    review = re.search(r"Review ([a-f0-9]{16})", text)[1]
    studio.execute(home, "compose save private-case " + review)


def sample(home, engine="native", scenario="healthy", cached=None):
    raw = studio.execute(home, f"compose run private-case v1 {engine} {scenario}")
    rid = raw.split(" · run ")[1].splitlines()[0]
    if cached is None:
        return rid
    # A small synthetic Codex trace exercises the actual usage importer.
    at = raw.split(" · ")[1]
    trace = home / f"agents/main/agent/codex-home/sessions/rollout-{rid}.jsonl"
    trace.parent.mkdir(parents=True, exist_ok=True)
    count = dict(input_tokens=8, cached_input_tokens=cached, output_tokens=2,
                 reasoning_output_tokens=1, total_tokens=10)
    events = [("event_msg", dict(type="task_started", turn_id=rid)),
              ("response_item", dict(type="function_call_output", output=raw)),
              ("event_msg", dict(type="token_count", info=dict(
                  total_token_usage=count, last_token_usage=count))),
              ("event_msg", dict(type="task_complete", turn_id=rid, duration_ms=1234,
                                 last_agent_message="private-trace"))]
    trace.write_text("".join(json.dumps(dict(timestamp=at, type=t, payload=p)) + "\n" for t, p in events))
    runpy.run_path(str(ROOT / "scripts/workflow-usage.py"))["reconcile"](home, rid, trace)
    return rid


def operation_case(*, state="compare", ready=True, local=False, analysis=False, fleet=False):
    """Detached synthetic report with private labels unrelated to the operation roles."""
    tokens = ["private-a:subnet-calculator.summary=192.0.2.0/24",
              "private-b:subnet-calculator.summary=::/0"]
    values = {"private-a": dict(kind="subnet", cidr="192.0.2.0/24", address_count="256"),
              "private-b": dict(kind="subnet", cidr="::/0", address_count=str(2**128))}
    markers, skipped = [], []

    def calls(provider, *tools):
        markers.extend(dict(provider=provider, tool=tool, calls=1, ms=1, command="private-command")
                       for tool in tools)

    calls("subnet-calc-mcp", "subnet_calculator", "subnet_calculator_v6")
    if analysis:
        tokens += ["private-data:network-data-analysis.rows=private-export",
                   "private-limits:result-analysis.limits"]
        values["private-data"] = dict(kind="dataset", rows=6, columns=4)
        values["private-limits"] = dict(kind="limits", inline=15000, page=500, scan=2_000_000)
        calls("analysis-mcp", "analysis_status", "analysis_datasets")
        calls("result-analysis-mcp", "result_status")
    scope = None
    baseline = None
    samples = {}
    if not local:
        scope = dict(routers=["private-r1", "private-r2"])
        tokens += ["private-cap:cml-admin.capacity", "private-lab:cml-lab-lifecycle.status",
                   "private-wire:cml-topology-builder.links", "private-router:pyats-health-check.cpu:private-lab",
                   f"private-key:pyats-state-compare.{state}=private-reference:private-lab"]
        values["private-cap"] = dict(kind="capacity", eligible=True, healthy=True)
        samples["private-cap"] = dict(free_mib=8128, cpu_percent=23, load1=1.25)
        values["private-lab"] = dict(kind="status", routers=2, booted=2 if ready else 0,
                                     state="STARTED" if ready else "STOPPED")
        values["private-wire"] = dict(kind="links", fabric=1, management=2, total=3)
        calls("cml-mcp", "get_cml_status", "get_cml_statistics", "get_nodes_for_cml_lab",
              "get_cml_labs", "get_nodes_for_cml_lab", "get_all_links_for_lab")
        baseline = "f"*64 if state == "compare" else None
        if ready:
            values["private-router"] = dict(kind="cpu", devices=2, maximum=13)
            calls("pyats-mcp", "pyats_list_devices", "pyats_run_show_command", "pyats_run_show_command",
                  "pyats_list_devices", "pyats_state_" + state, "pyats_state_" + state)
            if state == "compare":
                values["private-key"] = dict(kind="comparison", devices=2, changed=0, unknown=0, errors=0,
                                             changes=0, truncated=False, digest="a"*64)
            else:
                values["private-key"] = dict(kind="snapshot", devices=2, digest="a"*64)
        else:
            skipped = ["private-router", "private-key"]
        if fleet:
            tokens += ["private-bgp:pyats-parallel-ops.bgp:private-lab",
                       "private-boot:pyats-upgrade-readiness.images:private-lab",
                       "private-load:pyats-platform-health.resources:private-lab"]
            if ready:
                values["private-bgp"] = dict(kind="fleetbgp", devices=2, established=2, down=0,
                                             zero=0, unknown=0, empty=0)
                values["private-boot"] = dict(kind="images", devices=2, distinct_versions=1,
                                              bundle=0, packages=0, virtual=2, other=0)
                values["private-load"] = dict(kind="resources", devices=2, cpu_max=0, memory_max=26)
                for command in ("show ip bgp summary", "show version", "show processes cpu", "show processes memory"):
                    calls("pyats-mcp", "pyats_list_devices", "pyats_run_show_command_multi")
                    markers[-1].update(command=command, parsed=True)
            else:
                skipped.extend(["private-bgp", "private-boot", "private-load"])
    tokens.append("private-end:studio.report:" + ",".join(t.split(":")[0] for t in tokens))
    with patch.object(registry, "_pin", return_value="b"*64), \
            patch.object(subnet_provider, "binding", return_value="c"*64), \
            patch.object(export_provider, "binding", return_value="e"*64), \
            patch.object(state_mcp, "pin", return_value=baseline):
        plan = registry.compile_plan(tokens, None, scope)
    spec = dict(name="private-workflow", version=1, graph=plan, scope=scope, tokens=tokens)
    result = registry.summarize(values, skipped)
    steps = [dict(step=key, state="succeeded", ms=1) for key in [*values, "private-end"]]
    steps += [dict(step=key, state="skipped") for key in skipped]
    report = dict(schema="composition-v3", scenario="ops", engine="native", name=spec["name"],
                  version=1, definition=studio.digest(spec), steps=steps, status=result["status"],
                  result=result, samples=samples, providers=markers, elapsed_ms=20, baseline=baseline, observed={})
    return report, spec


class OperationProjectionTests(unittest.TestCase):
    def test_private_aggregates_and_timing_independent_result(self):
        report, spec = operation_case()
        row = evidence._project(report, spec, 1, None)
        for secret in ("private-", "192.0.2.0", "::/0", str(2**128), "a"*64, "f"*64, "free_mib", "8128"):
            self.assertNotIn(secret, json.dumps(row))
        self.assertTrue(row["hasBaseline"])
        self.assertIsNone(row["observedDigest"])
        self.assertEqual(row["guard"], "succeeded")
        self.assertEqual(row["providers"], dict(ipv4Calculations=1, ipv6Calculations=1, nodeReads=2,
                         healthReads=1, statisticsReads=1, labReads=1, linkReads=1, inventories=2,
                         showReads=2, snapshots=0, comparisons=2, analysisStatus=0, analysisDatasets=0,
                         resultStatus=0, fleetReads=0))
        self.assertIn(dict(metric="cpu.maximum", value=13), row["metrics"])
        self.assertIn(dict(metric="links.total", value=3), row["metrics"])
        self.assertIn(dict(metric="comparison.devices", value=2), row["metrics"])
        report["samples"]["private-cap"]["free_mib"] += 3
        report["engine"] = "swamp"
        report["steps"][0]["ms"] = 50
        self.assertEqual(row["resultDigest"], evidence._project(report, spec, 2, None)["resultDigest"])
        report["result"]["values"]["private-key"]["digest"] = "d"*64
        self.assertNotEqual(row["resultDigest"], evidence._project(report, spec, 2, None)["resultDigest"])

    def test_local_analysis_projection_and_guard_independence(self):
        for kwargs in (dict(local=True), dict(ready=False), dict(ready=True)):
            report, spec = operation_case(analysis=True, **kwargs)
            row = evidence._project(report, spec, 1, None)
            self.assertNotIn("private-", json.dumps(row))
            for key in ("analysisStatus", "analysisDatasets", "resultStatus"):
                self.assertEqual(row["providers"][key], 1)
            self.assertEqual({m["metric"]: m["value"] for m in row["metrics"]
                              if m["metric"].startswith(("dataset.", "limits."))}, {
                "dataset.rows": 6, "dataset.columns": 4, "limits.inline": 15000,
                "limits.page": 500, "limits.scan": 2_000_000})
            self.assertEqual([s["state"] for s in row["steps"] if s["role"] in ("dataset", "limits")],
                             ["succeeded", "succeeded"])

    def test_refuse_malformed_analysis(self):
        for mutate in (lambda values: values["private-data"].update(rows=True),
                       lambda values: values["private-data"].update(rows=export_provider.MAX_ROWS+1),
                       lambda values: values["private-data"].update(columns=0),
                       lambda values: values["private-data"].update(columns=export_provider.MAX_COLUMNS+1),
                       lambda values: values["private-data"].update(header=["private"]),
                       lambda values: values["private-limits"].update(scan=-1),
                       lambda values: values["private-limits"].update(scan=export_provider.MAX_LIMITS[2]+1),
                       lambda values: values["private-limits"].pop("page")):
            report, spec = operation_case(local=True, analysis=True)
            mutate(report["result"]["values"])
            with self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)
        for mutate in (lambda p: p.pop(), lambda p: p.append(p[-2]),
                       lambda p: p[-2].update(tool="analysis_query"),
                       lambda p: p[-1].update(tool="result_list")):
            report, spec = operation_case(local=True, analysis=True)
            mutate(report["providers"])
            with self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)
        for mutate in (lambda g: g["steps"][2].update(argument="../bad"),
                       lambda g: g["steps"][3].update(argument="private"),
                       lambda g: g["inputs"].pop("private-data")):
            report, spec = operation_case(local=True, analysis=True)
            mutate(spec["graph"])
            report["definition"] = studio.digest(spec)
            with self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)

    def test_ready_guard_and_baseline(self):
        report, spec = operation_case(ready=False)
        row = evidence._project(report, spec, 1, None)
        self.assertEqual((row["guard"], row["status"], row["gaps"]), ("skipped", "INCOMPLETE", 2))
        self.assertEqual(row["providers"]["inventories"], 0)
        self.assertTrue(row["hasBaseline"])
        self.assertIsNone(row["steps"][-1]["ms"])
        report["steps"][-1].update(state="succeeded", ms=2)
        with self.assertRaises(Refused):
            evidence._project(report, spec, 1, None)
        for kwargs in (dict(state="snapshot"), dict(local=True)):
            report, spec = operation_case(**kwargs)
            row = evidence._project(report, spec, 1, None)
            self.assertFalse(row["hasBaseline"])
            self.assertEqual(row["providers"]["snapshots"], 0 if kwargs.get("local") else 2)
            report["baseline"] = "f"*64
            with self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)

    def test_fleet_projection_counts_batches_and_suppresses_private_fields(self):
        for ready in (True, False):
            report, spec = operation_case(ready=ready, fleet=True, analysis=True)
            row = evidence._project(report, spec, 1, None)
            self.assertNotIn("private-", json.dumps(row))
            self.assertNotIn("show processes", json.dumps(row))
            self.assertIsNone(row["observedDigest"])
            self.assertEqual(row["providers"]["fleetReads"], 4 if ready else 0)
            self.assertEqual(row["providers"]["inventories"], 6 if ready else 0)
            self.assertEqual(row["providers"]["showReads"], 2 if ready else 0)
            self.assertEqual(row["guard"], "succeeded" if ready else "skipped")
            metrics = {m["metric"]: m["value"] for m in row["metrics"]
                       if m["metric"].startswith(("fleetbgp.", "images.", "resources."))}
            expected = {"fleetbgp.devices": 2, "fleetbgp.established": 2, "fleetbgp.down": 0,
                        "fleetbgp.zero": 0, "fleetbgp.unknown": 0, "fleetbgp.empty": 0,
                        "images.devices": 2, "images.distinct_versions": 1, "images.bundle": 0,
                        "images.packages": 0, "images.virtual": 2, "images.other": 0, "resources.devices": 2,
                        "resources.cpu_max": 0, "resources.memory_max": 26}
            self.assertEqual(metrics, expected if ready else {})

    def test_fleet_requires_matching_verdict_for_metrics(self):
        for key, change, verdict in (
                ("private-bgp", dict(zero=1), "WARNING"), ("private-bgp", dict(down=1), "WARNING"),
                ("private-bgp", dict(empty=1), "INCOMPLETE"), ("private-bgp", dict(unknown=1), "INCOMPLETE"),
                ("private-boot", dict(virtual=1, other=1), "INCOMPLETE"),
                ("private-boot", dict(distinct_versions=2), "WARNING"),
                ("private-load", dict(cpu_max=76), "WARNING"), ("private-load", dict(memory_max=76), "WARNING")):
            with self.subTest(key=key, change=change):
                report, spec = operation_case(fleet=True)
                values = report["result"]["values"]
                values[key].update(change)
                with self.assertRaises(Refused):
                    evidence._project(report, spec, 1, None)
                report.update(result=registry.summarize(values, []), status=verdict)
                row = evidence._project(report, spec, 1, None)
                self.assertEqual(row["status"], verdict)
                self.assertEqual(row["alerts"], int(verdict == "WARNING"))
                self.assertEqual(row["gaps"], int(verdict == "INCOMPLETE"))

    def test_fleet_rejects_inconsistent_scope_metrics_and_commands(self):
        for key, change in (("private-boot", dict(devices=1)), ("private-boot", dict(distinct_versions=0)),
                            ("private-boot", dict(bundle=1)), ("private-boot", dict(image="private")),
                            ("private-bgp", dict(zero=3)), ("private-bgp", dict(empty=3)),
                            ("private-bgp", dict(unknown=1, empty=1)), ("private-bgp", dict(established=1)),
                            ("private-bgp", dict(unknown=False)), ("private-load", dict(cpu_max=101)),
                            ("private-load", dict(memory_max=-1))):
            report, spec = operation_case(fleet=True)
            report["result"]["values"][key].update(change)
            with self.subTest(key=key, change=change), self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)
        for mutate in (lambda p: p.pop(), lambda p: p.pop(-2), lambda p: p[-1].update(parsed=False),
                       lambda p: p[-1].update(parsed=1), lambda p: p[-1].pop("command"),
                       lambda p: p[-1].update(command="show version"),
                       lambda p: p[-1].update(tool="pyats_run_show_command"),
                       lambda p: p[-1].update(command="private"), lambda p: p[-1].update(calls=2)):
            report, spec = operation_case(fleet=True)
            mutate(report["providers"])
            with self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)
        report, spec = operation_case(fleet=True, ready=False)
        spec["graph"]["steps"][-2]["argument"] = "private"
        report["definition"] = studio.digest(spec)
        with self.assertRaises(Refused):
            evidence._project(report, spec, 1, None)

    def test_malformed_operation_evidence(self):
        for mutate in (lambda r: r.update(baseline=None), lambda r: r.update(baseline="0"*64),
                       lambda r: r.update(schema="composition-v2"), lambda r: r.update(scenario="mcp"),
                       lambda r: r["result"]["values"]["private-key"].update(errors=True),
                       lambda r: r["result"]["values"]["private-router"].update(kind="peers"),
                       lambda r: r["result"]["values"]["private-wire"].update(fabric=99),
                       lambda r: r["providers"].pop(), lambda r: r["providers"][0].update(calls=True),
                       lambda r: r["providers"][0].update(tool="subnet_calculator_v6"),
                       lambda r: r["providers"][0].update(provider="pyats-mcp"),
                       lambda r: r["steps"][0].update(step="private-end")):
            report, spec = operation_case()
            mutate(report)
            with self.assertRaises(Refused):
                evidence._project(report, spec, 1, None)


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        env = patch.dict(os.environ, {"HOME": str(self.home), "PATH": os.environ["PATH"]}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))
        self.repo = self.home / "review"
        self.repo.mkdir(mode=0o700)
        publish(self.home)

    def snapshot(self, limit=40):
        return evidence.snapshot(self.home, "private-case", 1, limit)

    def mutate(self, sql):
        with closing(sqlite3.connect(self.home / "workflow-studio/library.sqlite")) as db, db:
            db.execute(sql)

    def test_reconciled_usage_across_segments_and_projection(self):
        with patch.object(studio.gait_segments, "ROTATE_EVENTS", 8):
            rid = sample(self.home, scenario="down", cached=3)
        self.assertGreater(studio.gait_segments.active(self.home / "n2n/gait"), 0)
        self.assertEqual(evidence.stage(self.repo, self.home, "private-case", 1), 1)
        staged = (self.repo / "extensions/behaviors/evidence.ts").read_text()
        encoded = re.search(r"^const embedded = (.*);$", staged, re.M)[1]
        row, = json.loads(json.loads(encoded))
        for private in (rid, "secret-label", "private-case", "private-trace", "Check peer reachability"):
            self.assertNotIn(private, staged)
        self.assertEqual(row["guard"], "succeeded")
        self.assertIsNone(row["observedDigest"])
        self.assertEqual(row["usage"], dict(calls=1, total=10, cached=3, uncached=5, output=2,
                                            reasoning=1, turnMs=1234))
        with self.assertRaises(Refused):
            evidence.stage(self.repo, self.home, "private-case", 1)

    def test_window_and_unknown_usage(self):
        sample(self.home, scenario="down")
        sample(self.home)
        self.assertEqual([r["status"] for r in self.snapshot()], ["CRITICAL", "HEALTHY"])
        row, = self.snapshot(1)
        self.assertEqual(row["index"], 1)
        self.assertIsNone(row["usage"])
        self.assertEqual(row["guard"], "skipped")
        self.assertIsNone(row["steps"][-1]["ms"])
        self.assertEqual(row["providers"]["showReads"], 0)

    def test_provider_redaction(self):
        spec = dict(name="sensitive-name", version=1, scope={"lab": "private-lab"},
                    graph={"steps": [dict(id="private-step", op="pyats-network.management")]})
        values = {"management": dict(verified=5, failed=1, unknown=0, hosts=["private-host"])}
        report = dict(schema="composition-v2", name=spec["name"], version=1,
                      definition=studio.digest(spec), engine="swamp", scenario="mcp",
                      steps=[dict(step="private-step", state="succeeded", ms=3)],
                      providers=[dict(provider="pyats-mcp", tool="pyats_run_show_command",
                                      calls=1, command="private-command")],
                      status="WARNING", result=dict(status="WARNING", values=values, gaps=[],
                                                   alerts=["management"], advice=["private-text"]),
                      elapsed_ms=100, baseline="private-run", observed={"private-host": "private-ip"})
        row = evidence._project(report, spec, 1, None)
        self.assertNotIn("private-", json.dumps(row))
        self.assertNotIn("sensitive-name", json.dumps(row))
        self.assertEqual(row["providers"]["showReads"], 1)
        self.assertEqual(row["observedDigest"], studio.digest(report["observed"]))
        report["observed"]["private-host"] = "new-private-ip"
        revised = evidence._project(report, spec, 1, None)
        self.assertNotEqual(row["observedDigest"], revised["observedDigest"])
        self.assertEqual(row["resultDigest"], revised["resultDigest"])
        self.assertNotIn("new-private-ip", json.dumps(revised))
        self.assertTrue(row["hasBaseline"])
        self.assertIn(dict(metric="management.verified", value=5), row["metrics"])
        values["management"]["failed"] = "private-data"
        with self.assertRaises(Refused):
            evidence._project(report, spec, 1, None)

    def test_invalid_observation_structure(self):
        sample(self.home)
        with closing(sqlite3.connect(self.home / "workflow-studio/library.sqlite")) as db:
            raw = db.execute("SELECT report FROM runs").fetchone()[0]
            spec = db.execute("SELECT spec FROM compositions WHERE version=1").fetchone()[0]
        with self.assertRaisesRegex(Refused, "normalized observations"):
            evidence._project(dict(json.loads(raw), observed=["private"]), json.loads(spec), 1, None)

    def test_changed_run_rejected(self):
        sample(self.home)
        self.mutate("UPDATE runs SET report=json_set(report,'$.status','CRITICAL')")
        with self.assertRaises(Refused):
            self.snapshot()

    def test_changed_counters_rejected(self):
        sample(self.home, cached=3)
        self.mutate("UPDATE turn_usage SET counters=json_set(counters,'$.cached_input_tokens',1)")
        with self.assertRaises(Refused):
            self.snapshot()

    def test_evaluation_cannot_replace_usage_receipt(self):
        sample(self.home, cached=3)
        self.mutate("UPDATE turn_usage SET receipt=(SELECT receipt FROM runs LIMIT 1)")
        with self.assertRaises(Refused):
            self.snapshot()

    def test_selection_and_access(self):
        for limit in (0, 101, True, 1.5):
            with self.assertRaises(Refused):
                self.snapshot(limit)
        for version in (0, 1, 2):
            with self.assertRaises(Refused):
                evidence.snapshot(self.home, "private-case", version)
        sample(self.home)
        with patch.dict(os.environ, {"N2N_PROTECTED_OPERATIONS": "1"}), self.assertRaises(Refused):
            self.snapshot()
        self.repo.chmod(0o755)
        with self.assertRaises(Refused):
            evidence.stage(self.repo, self.home, "private-case", 1)
        self.repo.chmod(0o700)
        (self.repo / "extensions").symlink_to(self.home)
        with self.assertRaises(Refused):
            evidence.stage(self.repo, self.home, "private-case", 1)
        self.assertFalse((self.home / "behaviors").exists())


def live():
    """Compare direct fixture runs. All token counts here are deliberately synthetic."""
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        repo = home / "review"
        repo.mkdir(mode=0o700)

        def cli(*args, ok=True):
            proc = subprocess.run(["swamp", *args, "--json", "--no-telemetry"], cwd=repo,
                                  stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
            if ok:
                proc.check_returncode()
            elif proc.returncode == 0:
                raise AssertionError("Invalid review selection accepted")
            return proc.stdout

        def lookup(method, **params):
            args = []
            for k, v in params.items():
                spec = f"{k}:json={json.dumps(v)}" if isinstance(v, list) else f"{k}={v}"
                args.extend(["--input", spec])
            cli("behavior", "run", "review", method, *args)
            raw = cli("data", "query", f'behaviorName == "review" && name == "{method}" && isLatest',
                      "--single", "--select", "content")
            result = json.loads(raw)
            return result.get("content", result)

        cli("repo", "init", ".", "--tool", "none")
        with patch.dict(os.environ, {"N2N_GAIT_DIR": str(home / "n2n/gait")}):
            publish(home)
            sample(home, cached=3)
            sample(home, "swamp", cached=5)
            sample(home, scenario="down")
            sample(home)
            sample(home, "swamp", cached=7)
            sample(home, cached=2)
            sample(home, scenario="down", cached=1)
            sample(home, "swamp", scenario="down", cached=2)
            evidence.stage(repo, home, "private-case", 1)
            rows = evidence.snapshot(home, "private-case", 1)
        cli("behavior", "create", "@calcuttin/netclaw-evidence", "review")
        check = unittest.TestCase()
        check.assertEqual(lookup("history")["total"], 8)
        check.assertEqual(lookup("result", index=3)["guard"], "succeeded")
        same = lookup("compare", left=2, right=1)
        check.assertTrue(same["sameVersion"] and same["sameScenario"] and same["sameResult"])
        check.assertEqual(same["swampMinusNative"]["usage"]["cached"], 2)
        check.assertEqual(same["swampMinusNative"]["usage"]["uncached"], -2)
        check.assertIsNone(lookup("compare", left=2, right=3)["swampMinusNative"])
        check.assertIsNone(lookup("compare", left=2, right=4)["swampMinusNative"]["usage"])
        cli("behavior", "run", "review", "compare", "--input", "left=1", "--input", "right=3", ok=False)
        cli("behavior", "run", "review", "result", "--input", "index=9", ok=False)

        def refuse(pairs):
            cli("behavior", "run", "review", "benchmark", "--input",
                "pairs:json=" + json.dumps(pairs), ok=False)

        pairs = [[1, 2], [5, 6]]
        batch = lookup("benchmark", pairs=pairs)
        check.assertEqual(batch["pairs"], pairs)
        check.assertEqual((batch["pairCount"], batch["nativeFirst"], batch["swampFirst"]), (2, 1, 1))
        check.assertEqual((batch["version"], batch["scenario"]), (1, "healthy"))
        native_ms = round(rows[0]["workflowMs"] + rows[5]["workflowMs"], 3)
        swamp_ms = round(rows[1]["workflowMs"] + rows[4]["workflowMs"], 3)
        check.assertEqual(batch["native"], dict(calls=2, cached=5, uncached=11, output=4,
                                                total=20, workflowMs=native_ms))
        check.assertEqual(batch["swamp"], dict(calls=2, cached=12, uncached=4, output=4,
                                               total=20, workflowMs=swamp_ms))
        check.assertEqual(batch["swampMinusNative"], dict(calls=0, cached=7, uncached=-7,
                                                         output=0, total=0,
                                                         workflowMs=round(swamp_ms-native_ms, 3)))
        check.assertEqual(lookup("benchmark", pairs=[[7, 8]])["scenario"], "down")
        for invalid in ([], [[1]], [[1, 2, 3]], [[1, 1]], [[2, 1]], [[1, 6]], [[1, 9]],
                        [[1, 2], [2, 6]], [[5, 6], [1, 2]], [[1, 2], [7, 8]], [[2, 4]],
                        [[1, 2], [5, 7]], [[1, 2]] * 51):
            refuse(invalid)

        # Detached synthetic inputs exercise faults that would require falsifying an
        # audited report or breaking a real lab. Keep them in a separate repository.
        repo = home / "faults"
        repo.mkdir(mode=0o700)
        cli("repo", "init", ".", "--tool", "none")
        controls = []
        for number in range(1, 101):
            row = deepcopy(rows[(number - 1) % 2])
            row.update(index=number, scenario="mcp", hasBaseline=True, observedDigest="0"*64,
                       providers=dict(nodeReads=1, inventories=1, showReads=6))
            controls.append(row)
        with patch.object(evidence, "snapshot", return_value=controls):
            evidence.stage(repo, home, "private-case", 1)
        cli("behavior", "create", "@calcuttin/netclaw-evidence", "review")
        full = lookup("benchmark", pairs=[[i, i+1] for i in range(1, 100, 2)])
        check.assertEqual(full["pairCount"], 50)
        check.assertEqual(full["native"]["calls"], 50)

        repo = home / "rejections"
        repo.mkdir(mode=0o700)
        cli("repo", "init", ".", "--tool", "none")
        controls[3]["observedDigest"] = "1"*64
        controls[5]["resultDigest"] = "2"*64
        controls[7]["guard"] = "succeeded"
        controls[9]["steps"][-1]["state"] = "succeeded"
        controls[11]["providers"]["showReads"] = 5
        controls[13]["definition"] = "3"*64
        controls[15]["hasBaseline"] = False
        controls[17]["gaps"] = 1
        controls[19]["observedDigest"] = None
        controls[21]["usage"]["total"] += 1
        controls[23]["usage"] = None
        with patch.object(evidence, "snapshot", return_value=controls):
            evidence.stage(repo, home, "private-case", 1)
        cli("behavior", "create", "@calcuttin/netclaw-evidence", "review")
        check.assertEqual(lookup("benchmark", pairs=[[1, 2]])["pairCount"], 1)
        for i in range(3, 24, 2):
            refuse([[1, 2], [i, i+1]])
        repo = home / "operations"
        repo.mkdir(mode=0o700)
        cli("repo", "init", ".", "--tool", "none")
        controls = []
        for options in (dict(local=True), {}, dict(ready=False), {}, {}, {},
                        dict(analysis=True), *[dict(local=True, analysis=True)] * 5,
                        *[dict(fleet=True, analysis=True)] * 6, dict(fleet=True, ready=False),
                        dict(fleet=True), dict(fleet=True)):
            report, spec = operation_case(**options)
            for engine in ("native", "swamp"):
                report["engine"] = engine
                controls.append(evidence._project(report, spec, len(controls)+1, rows[0]["usage"]))
        controls[7]["hasBaseline"] = False
        controls[9]["providers"]["comparisons"] = 0
        controls[11]["guard"] = "absent"
        # Break both sides identically. Comparing the two rows alone would miss
        # the shared error in provider counts or the missing metric.
        for i, key in enumerate(("analysisStatus", "analysisDatasets", "resultStatus")):
            for row in controls[16 + 2*i:18 + 2*i]:
                row["providers"][key] = 0
        for row in controls[22:24]:
            row["metrics"].pop()
        for row in controls[26:28]:
            row["providers"]["fleetReads"] -= 1
        for row in controls[28:30]:
            row["providers"]["inventories"] -= 1
        for row in controls[30:32]:
            row["metrics"].pop()
        for row in controls[32:34]:
            next(m for m in row["metrics"] if m["metric"] == "images.devices")["value"] = 1
        for row in controls[34:36]:
            next(m for m in row["metrics"] if m["metric"] == "resources.cpu_max")["value"] = 101
        for row in controls[38:40]:
            next(m for m in row["metrics"] if m["metric"] == "images.virtual")["value"] = 1
            next(m for m in row["metrics"] if m["metric"] == "images.other")["value"] = 1
        for row in controls[40:42]:
            next(m for m in row["metrics"] if m["metric"] == "resources.memory_max")["value"] = 76
        with patch.object(evidence, "snapshot", return_value=controls):
            evidence.stage(repo, home, "private-case", 1)
        cli("behavior", "create", "@calcuttin/netclaw-evidence", "review")
        check.assertEqual(lookup("benchmark", pairs=[[1, 2]])["scenario"], "ops")
        check.assertEqual(lookup("benchmark", pairs=[[3, 4]])["pairCount"], 1)
        check.assertIsNotNone(lookup("compare", left=4, right=3)["swampMinusNative"])
        check.assertIsNone(lookup("compare", left=5, right=6)["swampMinusNative"])
        for i in range(5, 12, 2):
            refuse([[i, i+1]])
        check.assertEqual(lookup("benchmark", pairs=[[13, 14]])["pairCount"], 1)
        check.assertEqual(lookup("benchmark", pairs=[[15, 16]])["pairCount"], 1)
        detail = lookup("result", index=15)
        check.assertEqual(detail["providers"]["analysisDatasets"], 1)
        check.assertIn(dict(metric="dataset.rows", value=6), detail["metrics"])
        check.assertIn(dict(metric="limits.page", value=500), detail["metrics"])
        for i in range(17, 24, 2):
            refuse([[i, i+1]])
        check.assertEqual(lookup("benchmark", pairs=[[25, 26]])["pairCount"], 1)
        detail = lookup("result", index=25)
        check.assertEqual(detail["providers"]["fleetReads"], 4)
        check.assertIn(dict(metric="fleetbgp.zero", value=0), detail["metrics"])
        check.assertEqual(lookup("result", index=37)["providers"]["fleetReads"], 0)
        for i in range(27, 42, 2):
            refuse([[i, i+1]])
        print("Swamp evidence contracts passed on eight fixture runs and detached synthetic controls.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--swamp"]:
        os.umask(0o077)
        live()
    else:
        unittest.main()
