"""Synthetic evidence only. No network, harness, Swamp account or device required."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import studio, bgp, engine, session

HEADER = "Neighbor        V AS MsgRcvd MsgSent TblVer InQ OutQ Up/Down State/PfxRcd\n"
ROW = "192.0.2.1       4 65000 251 243 1 0 0 00:43:11 312"
GOOD = {"vrf": {"default": {"neighbor": {"192.0.2.1": {"address_family": {
    "ipv4 unicast": {"state_pfxrcd": "312"}}}}}}}


class StudioTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.folder = self.home / "workflow-studio"
        env = patch.dict(os.environ, {"HOME": str(self.home), "PATH": os.environ["PATH"]}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)

    def ask(self, text):
        return studio.execute(self.home, text)

    def create(self, scope="demo"):
        self.ask("create daily-bgp " + scope)
        self.ask("save daily-bgp")

    def allow(self, *devices):
        path = self.folder / "lab-devices.json"
        path.write_text(json.dumps(devices))
        path.chmod(0o600)

    def test_separate_processes_and_runtime_selection(self):
        for runtime, variable in (("hermes", "HERMES_HOME"), ("openclaw", "OPENCLAW_STATE_DIR")):
            env = dict(os.environ, NETCLAW_RUNTIME=runtime)
            env[variable] = str(self.home / runtime)
            def chat(line):
                return subprocess.check_output([sys.executable, "-I", str(ROOT / "scripts/workflow-studio.py"),
                                                *line.split()], text=True, env=env)
            self.assertIn("No workflows", chat("list"))
            self.assertIn("draft", chat("create daily-bgp demo"))
            self.assertIn("saved", chat("save daily-bgp"))
            first = chat("run daily-bgp")
            second = chat("rerun daily-bgp")
            self.assertIn("SYNTHETIC DEMO", first)
            self.assertIn("1 down", first)
            self.assertIn("1 zero-prefix", first)
            self.assertIn("Compared with " + first.split(" · run ")[1].splitlines()[0], second)
            self.assertIn("unchanged", second)
            self.assertIn("Run GAIT", chat("report daily-bgp"))
            self.assertEqual(chat("history daily-bgp").count("CRITICAL"), 2)
            self.assertEqual((self.home / runtime / "workflow-studio/library.sqlite").stat().st_mode & 0o777, 0o600)

    def test_closed_grammar(self):
        for text in ("create test on R1,R1", "create test on *", "create ../bad demo",
                     "run x;echo", "create test demo using shell", "run --help",
                     "create test on " + ",".join(f"r{i}" for i in range(17))):
            with self.assertRaises(bgp.Refused):
                studio.parse(text)

    def test_draft_and_overwrite(self):
        self.ask("create sample demo")
        with self.assertRaises(bgp.Refused):
            self.ask("run sample")
        self.ask("save sample")
        with self.assertRaises(bgp.Refused):
            self.ask("create sample on R1")
        self.assertIn("SYNTHETIC DEMO", self.ask("show sample"))

    def test_gait_receipt_and_redaction(self):
        self.create()
        text = self.ask("run daily-bgp")
        trail = self.home / "n2n/gait"
        line = text.splitlines()[-1]
        self.assertTrue(line.startswith("GAIT commit "))
        receipt, operation = line.removeprefix("GAIT commit ").split(" · operation ")
        self.assertEqual(subprocess.check_output(["git", "-C", str(trail), "rev-parse", "HEAD"],
                                                 text=True).strip(), receipt)
        records = (trail / studio.gait.TRAIL_FILE).read_text()
        self.assertNotIn("192.0.2", records)
        self.assertNotIn("demo-edge", records)
        events = [json.loads(line) for line in records.splitlines()]
        phases = [json.loads(e["target"])["phase"] for e in events if e["subject"] == operation]
        self.assertEqual(phases, ["requested", "evaluated"])
        with closing(sqlite3.connect(self.folder / "library.sqlite")) as db, db:
            report = json.loads(db.execute("SELECT report FROM runs WHERE id=?", (operation,)).fetchone()[0])
        self.assertEqual(studio.digest(report), json.loads(events[-1]["target"])["report"])

    def test_gait_failure(self):
        self.create()
        with patch.object(studio.gait, "emit", return_value=None), patch.object(bgp, "collect") as collect:
            with self.assertRaisesRegex(bgp.Refused, "GAIT unavailable"):
                self.ask("run daily-bgp")
            collect.assert_not_called()
        with patch.object(studio.gait, "emit", side_effect=["a" * 40, None]):
            with self.assertRaisesRegex(bgp.Refused, "GAIT unavailable"):
                self.ask("run daily-bgp")
        self.assertIn("No runs", self.ask("history daily-bgp"))

    def test_scope_preflight_and_revocation(self):
        self.create("on R1,R2")
        with patch.object(bgp, "mcp") as mcp:
            self.allow("R1")
            with self.assertRaisesRegex(bgp.Refused, "Lab scope"):
                self.ask("run daily-bgp")
            mcp.assert_not_called()
            self.allow("R1", "R2")
            mcp.return_value = {"devices": {"R1": {"os": "iosxe"}, "R2": {"os": "linux"}}}
            with self.assertRaisesRegex(bgp.Refused, "inventory"):
                self.ask("run daily-bgp")
            mcp.assert_called_once_with("pyats_list_devices")

    def test_partial_read_and_identity(self):
        self.create("on R1,R2")
        self.allow("R1", "R2")
        inventory = {"devices": {"R1": {"os": "iosxe"}, "R2": {"os": "iosxe"}}}
        reply = {"device": "R1", "command": bgp.COMMAND, "output": GOOD}
        with patch.object(bgp, "mcp", side_effect=[inventory, reply, reply]) as mcp:
            result = self.ask("run daily-bgp")
        self.assertIn("INCOMPLETE", result)
        self.assertIn("312", result)
        self.assertNotIn("HEALTHY", result)
        self.assertEqual([c.kwargs["command"] for c in mcp.call_args_list[1:]], [bgp.COMMAND] * 2)

    def test_mcp_envelope(self):
        payload = {"status": "completed", "output": GOOD}
        content = json.dumps({"content": [{"type": "text", "text": json.dumps(payload)}]}).encode()
        with patch.object(subprocess, "run", return_value=Mock(stdout=content)) as call:
            self.assertEqual(bgp.mcp("pyats_run_show_command", command=bgp.COMMAND), payload)
            self.assertEqual(call.call_args.args[0][2:4], ["--component", "pyats"])
            call.return_value.stdout = json.dumps({"structuredContent": payload}).encode()
            self.assertEqual(bgp.mcp("pyats_run_show_command", command=bgp.COMMAND), payload)
            call.return_value.stdout = json.dumps({"isError": True, "structuredContent": payload}).encode()
            with self.assertRaises(ValueError):
                bgp.mcp("pyats_run_show_command", command=bgp.COMMAND)

    def test_raw_and_genie(self):
        self.assertEqual(bgp.parse(HEADER + ROW), bgp.parse(GOOD))
        implicit = json.loads(json.dumps(GOOD).replace("ipv4 unicast", ""))
        self.assertEqual(bgp.parse(implicit), bgp.parse(GOOD))
        with self.assertRaises(ValueError):
            bgp.parse(json.loads(json.dumps(GOOD).replace("ipv4 unicast", "vpnv4")))
        for raw in ("", HEADER, HEADER + ROW + "\ntruncated", HEADER + ROW + "\n" + ROW,
                    HEADER + ROW[:-3] + "unknown"):
            with self.assertRaises(ValueError):
                bgp.normalize(bgp.parse(raw))

    def test_missing_peer_remains_critical_across_reruns(self):
        self.create()
        self.ask("run daily-bgp")
        with patch.dict(bgp.DEMO["demo-edge-1"], {"192.0.2.1": "140"}, clear=True):
            for verb in ("run", "rerun"):
                report = self.ask(verb + " daily-bgp")
                self.assertIn("1 missing", report)
                self.assertIn("-3 prefixes", report)
                self.assertIn("CRITICAL", report)

    def test_health_policy(self):
        for key, status in (("zero", "WARNING"), ("missing", "CRITICAL"), ("down", "CRITICAL"),
                            ("unknown", "INCOMPLETE"), (None, "HEALTHY")):
            counts = {k: int(k == key) for k in ("zero", "down", "missing", "unknown")}
            self.assertEqual(engine.evaluate(counts, None), (status, None))

    def test_swamp_no_fallback(self):
        self.create("demo using swamp")
        with patch.object(engine.shutil, "which", return_value=None), patch.object(bgp, "collect") as collect:
            with self.assertRaisesRegex(bgp.Refused, "Swamp CLI"):
                self.ask("run daily-bgp")
            collect.assert_not_called()
        self.assertIn("No runs", self.ask("history daily-bgp"))

    def test_swamp_workflow_pin(self):
        repo = self.folder / "swamp"
        workflow = repo / "workflows" / engine.TEMPLATE.name
        workflow.parent.mkdir(parents=True)
        (repo / ".swamp.yaml").write_text("{}")
        workflow.write_bytes(engine.TEMPLATE.read_bytes())
        with patch.object(engine.shutil, "which", return_value="/usr/bin/swamp"):
            command, directory = engine.prepare(self.folder)
            self.assertEqual(directory, repo)
            self.assertEqual(command[1:], ["workflow", "run", engine.WORKFLOW_ID, "--stdin", "--json"])
            workflow.write_text("unreviewed")
            with self.assertRaises(bgp.Refused):
                engine.prepare(self.folder)

    def test_swamp_counts_only_and_verification(self):
        counts = {"down": 1, "missing": 0, "zero": 0, "unknown": 0}
        run_id = str(uuid.uuid4())
        def response():
            return Mock(stdout=json.dumps({"runId": run_id, "steps": steps}))
        steps = [{"assertResult": {"message": "netclaw-" + k, "expr": f"inputs.{k} == 0",
                                   "passed": v == 0}} for k, v in counts.items()]
        os.environ["NETCLAW_PASSWORD"] = "not-forwarded"
        with patch.object(subprocess, "run", return_value=response()) as call:
            self.assertEqual(engine.evaluate(counts, (["swamp"], self.home)), ("CRITICAL", run_id))
            self.assertEqual(json.loads(call.call_args.kwargs["input"]), counts)
            self.assertNotIn("NETCLAW_PASSWORD", call.call_args.kwargs["env"])
            steps[0]["assertResult"]["passed"] = True
            call.return_value = response()
            with self.assertRaises(bgp.Refused):
                engine.evaluate(counts, (["swamp"], self.home))

    def test_swamp_formatted_run(self):
        counts = dict(down=1, missing=0, unknown=0, zero=1)
        steps = [{"assertResult": {"message": f"netclaw-{k}", "expr": f"inputs.{k} == 0",
                                   "passed": v == 0}} for k, v in counts.items()]
        run = dict(id=str(uuid.uuid4()), workflowId=engine.WORKFLOW_ID, inputs=counts,
                   status="succeeded", jobs=[dict(name="health", steps=steps)])
        command = (["swamp"], self.home)
        with patch.object(subprocess, "run") as call:
            call.return_value.stdout = json.dumps(run, indent=2)
            self.assertEqual(engine.evaluate(counts, command), ("CRITICAL", run["id"]))
            for change in (dict(inputs={}), dict(status="failed"), dict(id=""),
                           dict(workflowId=str(uuid.uuid4())), dict(jobs=[])):
                call.return_value.stdout = json.dumps({**run, **change}, indent=2)
                with self.assertRaises(bgp.Refused):
                    engine.evaluate(counts, command)

    def test_protected_home_refused(self):
        os.environ["NETCLAW_PROTECTED_ROLE_CONTRACT"] = "protected"
        with self.assertRaises(bgp.Refused):
            self.ask("create daily-bgp demo")
        self.assertFalse(self.folder.exists())

    def test_all_sixteen_health_combinations(self):
        from itertools import product
        for d, m, u, z in product((0, 1), repeat=4):
            status = ("CRITICAL" if d or m else "INCOMPLETE" if u else
                      "WARNING" if z else "HEALTHY")
            with self.subTest(down=d, missing=m, unknown=u, zero=z):
                self.assertEqual(engine.evaluate(dict(down=d, missing=m, unknown=u, zero=z), None),
                                 (status, None))

    def test_router_read_failure_is_not_a_missing_peer(self):
        original = {"R1": bgp.normalize({"192.0.2.2": "50"})}
        rows, counts = bgp.summarize({}, {"R1": "timeout"}, original)
        self.assertEqual(rows, [])
        self.assertEqual(counts, dict(down=0, missing=0, zero=0, unknown=1))
        self.assertEqual(engine.evaluate(counts, None)[0], "INCOMPLETE")

    def test_incomplete_run_does_not_advance_baseline(self):
        self.create()
        first = self.ask("run daily-bgp").split(" · run ")[1].splitlines()[0]
        with patch.object(bgp, "collect", return_value=({}, {"demo-edge-1": "timeout"})):
            self.assertIn("INCOMPLETE", self.ask("rerun daily-bgp"))
        self.assertIn("Compared with " + first, self.ask("rerun daily-bgp"))

    def test_state_change_and_new_peer(self):
        old = {"R1": bgp.normalize({"192.0.2.2": "Active"})}
        new = {"R1": bgp.normalize({"192.0.2.2": "12", "192.0.2.3": "50"})}
        rows, counts = bgp.summarize(new, {}, old)
        self.assertEqual({r["change"] for r in rows}, {"from Active", "new"})
        self.assertEqual(engine.evaluate(counts, None)[0], "HEALTHY")

    def test_saved_definition_corruption_refused_before_reads(self):
        self.create()
        with closing(sqlite3.connect(self.folder / "library.sqlite")) as db, db:
            db.execute("UPDATE workflows SET sha='invalid'")
        with patch.object(bgp, "collect") as collect:
            with self.assertRaisesRegex(bgp.Refused, "Definition changed"):
                self.ask("run daily-bgp")
            collect.assert_not_called()

    def test_read_only_lookups_leave_history_intact(self):
        self.create()
        run = self.ask("run daily-bgp")
        receipt = run.split("GAIT commit ")[1].split()[0]
        with patch.object(bgp, "collect") as collect:
            self.assertIn("Run GAIT " + receipt, self.ask("report daily-bgp"))
            self.assertEqual(self.ask("history daily-bgp").count("CRITICAL"), 1)
            self.ask("list")
            self.ask("show daily-bgp")
            collect.assert_not_called()
        with closing(sqlite3.connect(self.folder / "library.sqlite")) as db, db:
            self.assertEqual(db.execute("SELECT count(*) FROM runs").fetchone()[0], 1)

    def test_empty_router_and_unsupported_peer_evidence(self):
        for peers in ({}, {"::1": "0"}, {"192.0.2.9": "-1"}, {"192.0.2.1": "restricted"}):
            with self.assertRaises(ValueError):
                bgp.normalize(peers)

    def test_revocation_after_successful_run_stops_future_reads(self):
        self.create("on R1")
        self.allow("R1")
        with patch.object(bgp, "mcp", side_effect=[
                {"devices": {"R1": {"os": "iosxe"}}},
                {"device": "R1", "command": bgp.COMMAND, "output": GOOD}]) as mcp:
            self.assertIn("HEALTHY", self.ask("run daily-bgp"))
            self.allow()
            with self.assertRaisesRegex(bgp.Refused, "Lab scope"):
                self.ask("rerun daily-bgp")
            self.assertEqual(mcp.call_count, 2)

    def test_reject_shared_or_linked_allowlist(self):
        self.create("on R1")
        self.allow("R1")
        path = self.folder / "lab-devices.json"
        path.chmod(0o644)
        with patch.object(bgp, "mcp") as mcp:
            with self.assertRaises(bgp.Refused):
                self.ask("run daily-bgp")
            path.chmod(0o600)
            real = path.rename(self.folder / "other.json")
            path.symlink_to(real)
            with self.assertRaises(bgp.Refused):
                self.ask("run daily-bgp")
            mcp.assert_not_called()

    def test_swamp_timeout_does_not_insert_report(self):
        self.create("demo using swamp")
        with patch.object(engine, "prepare", return_value=(["swamp"], self.folder)), \
             patch.object(engine, "swamp_checks", side_effect=bgp.Refused("Swamp timeout")):
            with self.assertRaisesRegex(bgp.Refused, "Swamp timeout"):
                self.ask("run daily-bgp")
        self.assertIn("No runs yet", self.ask("history daily-bgp"))

    def test_swamp_stream_rejects_ambiguous_run_ids(self):
        counts = dict(down=0, missing=0, unknown=0, zero=0)
        steps = [{"assertResult": {"message": f"netclaw-{k}", "expr": f"inputs.{k} == 0",
                                   "passed": True}} for k in counts]
        stream = [dict(runId=str(uuid.uuid4())), dict(steps=steps)]
        with patch.object(subprocess, "run") as call:
            call.return_value.stdout = "\n".join(map(json.dumps, stream))
            self.assertEqual(engine.evaluate(counts, (["swamp"], self.home))[0], "HEALTHY")
            stream.append(dict(runId=str(uuid.uuid4())))
            call.return_value.stdout = "\n".join(map(json.dumps, stream))
            with self.assertRaises(bgp.Refused):
                engine.evaluate(counts, (["swamp"], self.home))

    def test_parallel_submission_refuses_before_collection(self):
        self.create()
        with closing(sqlite3.connect(self.folder / "library.sqlite")) as lock, patch.object(bgp, "collect") as collect:
            lock.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError):
                self.ask("run daily-bgp")
            collect.assert_not_called()
        self.assertIn("No runs", self.ask("history daily-bgp"))

    def test_unknown_turn_usage_does_not_appear_as_zero(self):
        self.create()
        self.ask("run daily-bgp")
        self.assertIn("unknown usage", self.ask("usage daily-bgp"))

    def test_receipt_for_older_run_is_independent_of_lookup_commit(self):
        self.create()
        first = self.ask("run daily-bgp")
        rid = first.split(" · run ")[1].splitlines()[0]
        second = self.ask("rerun daily-bgp")
        with patch.object(bgp, "collect") as collect:
            self.assertIn(first + "\nLookup GAIT commit ", self.ask("receipt daily-bgp " + rid))
            self.assertIn(second + "\nLookup GAIT commit ", self.ask("receipt daily-bgp"))
            with self.assertRaises(bgp.Refused):
                self.ask("receipt daily-bgp " + rid[:-1])
            collect.assert_not_called()

    def test_receipt_rejects_altered_report(self):
        self.create()
        self.ask("run daily-bgp")
        with closing(sqlite3.connect(self.folder / "library.sqlite")) as db, db:
            db.execute("UPDATE runs SET report=replace(report, 'CRITICAL', 'HEALTHY')")
        with self.assertRaisesRegex(bgp.Refused, "Cannot verify"):
            self.ask("receipt daily-bgp")

    def test_chat_blocks_reads_without_session(self):
        self.create()
        with patch.object(session, "call", return_value={}), patch.object(bgp, "collect") as collect:
            with self.assertRaisesRegex(bgp.Refused, "GAIT session"):
                studio.execute(self.home, "run daily-bgp", chat=True)
            collect.assert_not_called()

    def test_chat_refuses_other_workspace_before_swamp_or_collection(self):
        self.create("demo using swamp")
        status = {"root": str(self.home / "other"), "branch": "active"}
        with patch.object(session, "call", return_value=status) as call, \
                patch.object(engine, "prepare") as prepare, patch.object(bgp, "collect") as collect:
            with self.assertRaisesRegex(bgp.Refused, "workspace root") as error:
                studio.execute(self.home, "rerun daily-bgp", chat=True)
            call.assert_called_once_with("gait_status")
            prepare.assert_not_called()
            collect.assert_not_called()
        trail = self.home / "n2n/gait"
        commit = str(error.exception).splitlines()[-1].split()[2]
        event = json.loads(studio.gait_segments.trail_at(trail, commit).splitlines()[-1])
        self.assertEqual(json.loads(event["target"])["phase"], "refused")
        self.assertIn("No runs yet", self.ask("history daily-bgp"))

    def test_chat_records_sanitized_session_and_checks_readback(self):
        self.create()
        log = []

        def call(tool, **params):
            log.append((tool, params))
            if tool == "gait_status":
                return {"root": str(Path.cwd()), "branch": "test"}
            if tool == "gait_record_turn":
                return {"commit": "12345678"}
            self.assertEqual(tool, "gait_log")
            return {"branch": "test", "commits": [
                {"id": "12345678" + "a"*56, "message": log[-2][1]["note"]}]}

        with patch.object(session, "call", side_effect=call):
            reply = studio.execute(self.home, "run daily-bgp", chat=True)
        receipt = reply.splitlines()[-1].split()[2]
        self.assertIn(receipt, log[-2][1]["assistant_text"])
        self.assertNotIn("demo-edge", str(log))
        self.assertNotIn("daily-bgp", str(log))
        self.assertFalse(log[-2][1]["use_memory_snapshot"])
        self.assertEqual([t for t, _ in log], ["gait_status", "gait_status", "gait_record_turn", "gait_log"])

    def test_session_log_mismatch_keeps_committed_run_without_retry(self):
        self.create()
        with patch.object(session, "preflight", return_value="branch"), patch.object(
                session, "call", side_effect=[{"commit": "abcdef12"}, {"branch": "other", "commits": []}]):
            with self.assertRaisesRegex(bgp.Refused, "operation committed"):
                studio.execute(self.home, "run daily-bgp", chat=True)
        self.assertEqual(self.ask("history daily-bgp").count("CRITICAL"), 1)

    def test_usage_import_uses_tool_and_ignores_wrong_chat_ids(self):
        import runpy
        reconcile = runpy.run_path(str(ROOT / "scripts/workflow-usage.py"))["reconcile"]
        self.create()
        self.ask("run daily-bgp")
        actual = self.ask("rerun daily-bgp")
        rid = actual.split(" · run ")[1].splitlines()[0]
        at = actual.split("**CRITICAL** · ")[1].split(" · ")[0]
        trace = self.home / "agents/main/agent/codex-home/sessions/rollout-test.jsonl"
        trace.parent.mkdir(parents=True)
        count = dict(input_tokens=8, cached_input_tokens=3, output_tokens=2,
                     reasoning_output_tokens=1, total_tokens=10)
        events = [("event_msg", dict(type="task_started", turn_id="t")),
                  ("response_item", dict(type="function_call_output", output=[
                      dict(type="input_text", text=json.dumps(dict(exit_code=0, output=actual+"\r\n")))])),
                  ("event_msg", dict(type="token_count", info=dict(
                      total_token_usage=count, last_token_usage=count))),
                  ("event_msg", dict(type="task_complete", turn_id="t",
                                     last_agent_message="Wrong baseline and GAIT commit"))]
        trace.write_text("".join(json.dumps(dict(timestamp=at, type=t, payload=p))+"\n" for t,p in events))
        first = reconcile(self.home, rid, trace)
        self.assertEqual(reconcile(self.home, rid, trace), first)
        self.assertIn("3 cached, 5 uncached", self.ask("usage daily-bgp"))
        self.assertNotIn("Wrong baseline", str(first))


class TokenTests(unittest.TestCase):
    def setUp(self):
        self.start = "2026-12-31T00:22:15Z"
        self.count = dict(input_tokens=1000, cached_input_tokens=400, output_tokens=200,
                          reasoning_output_tokens=50, total_tokens=1200)
        self.events = [dict(type="task_started", turn_id="t"),
                       dict(type="token_count", info=dict(last_token_usage=self.count,
                                                         total_token_usage=self.count)),
                       dict(type="task_complete", turn_id="t", last_agent_message="private run-123 sha-xyz")]

    def result(self, copies=1, altered=False):
        from workflow_studio.usage import measured_turn
        lines = [json.dumps(dict(type="event_msg", payload=e, timestamp=self.start)) for e in self.events]
        rendered = "**HEALTHY** · time · run run-123"
        output = rendered + "\nGAIT commit " + ("wrong" if altered else "sha-xyz") + " · operation run-123"
        for _ in range(copies):
            lines.insert(next(i for i, e in enumerate(self.events) if e["type"] == "task_started")+1,
                         json.dumps(dict(type="response_item", timestamp=self.start,
                                         payload=dict(type="custom_tool_call_output", output=output))))
        return measured_turn(lines, "run-123", "sha-xyz", self.start, rendered=rendered)

    def test_cache_and_reasoning_counted_once(self):
        measured = self.result()
        self.assertEqual(measured["total_tokens"], 1200)
        self.assertNotIn("private", str(measured))

    def test_duplicate_counter_update(self):
        self.events.insert(2, self.events[1])
        self.assertEqual(self.result()["calls"], 1)

    def test_missing_final_event(self):
        self.events.pop()
        with self.assertRaises(bgp.Refused):
            self.result()

    def test_invalid_cache_count(self):
        self.count["cached_input_tokens"] = 1001
        with self.assertRaises(ValueError):
            self.result()

    def test_counter_gap_rejected(self):
        self.events[1]["info"]["total_token_usage"] = {k: 2*v for k,v in self.count.items()}
        with self.assertRaises(bgp.Refused):
            self.result()

    def test_chat_text_alone_is_not_evidence(self):
        with self.assertRaises(bgp.Refused):
            self.result(copies=0)

    def test_wrong_tool_receipt_excluded(self):
        with self.assertRaises(bgp.Refused):
            self.result(altered=True)

    def test_multiple_reports_excluded(self):
        with self.assertRaises(bgp.Refused):
            self.result(copies=2)

    def test_second_turn_uses_delta(self):
        self.events.insert(0, self.events[1])
        self.events[2] = dict(type="token_count", info=dict(last_token_usage=self.count,
                              total_token_usage={k:2*v for k,v in self.count.items()}))
        self.assertEqual(self.result()["total_tokens"], 1200)


class CMLTests(unittest.TestCase):
    def setUp(self):
        from workflow_studio import cml
        self.cml = cml
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.config = dict(host="192.0.2.10", certificate_sha256="a" * 64, lab=str(uuid.uuid4()),
                           nodes={"R1": str(uuid.uuid4()), "R2": str(uuid.uuid4())})
        self.file = self.folder / "cml-devices.json"
        self.file.write_text(json.dumps(self.config))
        self.file.chmod(0o600)
        token = self.folder / "cml-session"
        token.write_text("dummy")
        token.chmod(0o600)
        self.spec = studio.parse("create test cml on R1,R2 using swamp")[2]
        self.spec["binding"] = cml.scope(self.folder, self.spec["routers"])
        self.nodes = [dict(label=n, id=k, lab_id=self.config["lab"], node_definition="iol-xe",
                           state="BOOTED") for n,k in self.config["nodes"].items()]

    def test_cml_preflight_all_then_read(self):
        with patch.object(self.cml, "request", side_effect=self.nodes + [HEADER+ROW]*2) as call:
            observed, unknown = self.cml.collect(self.spec, self.folder)
            self.assertEqual(len(observed), 2)
            self.assertEqual(unknown, {})
            self.assertEqual([v.kwargs.get("summary",False) for v in call.call_args_list],
                             [False,False,True,True])

    def test_cml_wrong_node_stops_before_cli(self):
        self.nodes[1]["id"] = str(uuid.uuid4())
        with patch.object(self.cml, "request", side_effect=self.nodes) as call:
            with self.assertRaises(bgp.Refused):
                self.cml.collect(self.spec,self.folder)
            self.assertEqual(call.call_count, 2)

    def test_cml_mapping_changed_blocks_dispatch(self):
        self.config["lab"] = str(uuid.uuid4())
        self.file.write_text(json.dumps(self.config))
        with patch.object(self.cml, "request") as call, self.assertRaises(bgp.Refused):
            self.cml.collect(self.spec,self.folder)
        call.assert_not_called()

    def test_cml_stopped_device(self):
        self.nodes[0]["state"] = "STOPPED"
        with patch.object(self.cml, "request", side_effect=self.nodes) as call, self.assertRaises(bgp.Refused):
            self.cml.collect(self.spec,self.folder)
        self.assertEqual(call.call_count, 1)

    def test_cml_read_failure_incomplete(self):
        with patch.object(self.cml, "request", side_effect=self.nodes+[HEADER+ROW,TimeoutError()]):
            observed,unknown=self.cml.collect(self.spec,self.folder)
            self.assertEqual(list(unknown),["R2"])
            self.assertEqual(list(observed),["R1"])

    def test_cml_tls_change_before_token(self):
        with patch.object(self.cml.http.client, "HTTPSConnection") as con, self.assertRaises(bgp.Refused):
            con.return_value.sock.getpeercert.return_value=b"other certificate"
            self.cml.request(self.config, "labs", "dummy")
        con.return_value.request.assert_not_called()

    def test_cml_payload_is_fixed_exec_only(self):
        import hashlib
        self.config["certificate_sha256"]=hashlib.sha256(b"server").hexdigest()
        with patch.object(self.cml.http.client, "HTTPSConnection") as con:
            client=con.return_value
            client.sock.getpeercert.return_value=b"server"
            client.getresponse.return_value.status=200
            client.getresponse.return_value.read.return_value=b'"ok"'
            self.cml.request(self.config, "labs/id/nodes/router/cli", "dummy", summary=True)
            self.assertEqual(json.loads(client.request.call_args.kwargs["body"]),
                             dict(command="show ip bgp summary", config_command=False, serial_port=0, timeout=25))

    def test_second_lab_preserves_original_binding(self):
        other=dict(lab=str(uuid.uuid4()), nodes={"LEAF1":str(uuid.uuid4())})
        self.config["additional_labs"]=[other]
        self.file.write_text(json.dumps(self.config))
        self.assertEqual(self.cml.scope(self.folder, ["R1","R2"]), self.spec["binding"])
        self.assertEqual(self.cml.scope(self.folder, ["LEAF1"])["lab"],other["lab"])
        with self.assertRaises(bgp.Refused):
            self.cml.scope(self.folder, ["R1","LEAF1"])

    def test_ambiguous_cml_alias_refused(self):
        self.config["additional_labs"]=[dict(lab=str(uuid.uuid4()),nodes={"R1":str(uuid.uuid4())})]
        self.file.write_text(json.dumps(self.config))
        with self.assertRaises(bgp.Refused):
            self.cml.scope(self.folder, ["R1"])
