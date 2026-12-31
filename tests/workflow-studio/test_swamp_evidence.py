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
from workflow_studio import studio, swamp_evidence as evidence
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
        print("Swamp evidence contracts passed on eight fixture runs and detached synthetic controls.")


if __name__ == "__main__":
    if sys.argv[1:] == ["--swamp"]:
        os.umask(0o077)
        live()
    else:
        unittest.main()
