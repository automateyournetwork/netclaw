"""Real private Composer and GAIT stores, fixture OpenClaw cron and provider calls."""
from contextlib import contextmanager
from datetime import timedelta
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import controller, delivery, mcp_lab, registry, scheduling as cron, swamp_graph
from workflow_studio.bgp import Refused
import test_editor as editor
import test_scheduling as scheduler
from test_swamp_evidence import publish
from test_timeline import scheduled

DAILY = scheduler.DAILY[-3:]
ONCE = scheduler.ONCE[-2:]
NOW = scheduler.NOW


class ScheduleEditorTests(unittest.TestCase):
    start = editor.EditorTests.start
    save = editor.EditorTests.save
    gateway = scheduler.ScheduleTests.gateway

    def setUp(self):
        editor.EditorTests.setUp(self)
        os.environ["NETCLAW_STUDIO_SCHEDULES"] = "1"
        self.service = {}
        self.clock = self.start(patch.object(cron, "now", return_value=NOW - timedelta(minutes=2)))
        self.rpc = self.start(patch.object(cron, "gateway", side_effect=self.gateway))
        self.engine = self.start(patch.object(cron, "engine_path"))
        self.root = self.home / "workflow-studio/schedules"
        self.configure()

    def configure(self, **flags):
        cfg = dict(checkout=str(ROOT), workspace=str(Path.cwd()), enableRun=True, enableSchedule=True)
        cfg.update(flags)
        plugins = dict(allow=[cron.PLUGIN], entries={cron.PLUGIN: dict(enabled=True, config=cfg)},
                       load=dict(paths=[str(ROOT / "extensions/openclaw/studio-receipt")]))
        self.config.write_text(json.dumps(dict(plugins=plugins, gateway=dict(bind="loopback", auth=dict(mode="token")))))

    def send(self, action, **body):
        # Each request normally gets its own subprocess. settings() clears the child environment.
        with patch.dict(os.environ):
            return editor.EditorTests.send(self, action, **body)

    def create(self, request):
        return self.send("createSchedule", approve=True, **request)["item"]

    def review(self, item):
        approval = self.send("prepareRemove", id=item["id"], definition=item["definition"])
        self.assertEqual(approval["item"], item)
        self.assertRegex(approval["binding"], "^[0-9a-f]{64}$")
        return approval

    def test_owner_plugin_opt_ins_rechecked_and_untrusted_fields_rejected(self):
        self.assertEqual(self.send("schedules"), {"items": []})
        self.assertFalse(self.root.exists())
        for key in ("NETCLAW_STUDIO_EDITOR", "NETCLAW_STUDIO_SCHEDULES"):
            with patch.dict(os.environ, {key: "0"}):
                self.assertIn("error", self.send("schedules"))
        request = dict(self.save(editor.local()), engine="native", when=DAILY)
        self.assertIn("steps", self.send("prepareSchedule", **request))
        self.assertEqual(self.service, {})
        for key in ("enableSchedule", "enableRun"):
            self.configure(**{key: False})
            self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "disabled"})
        self.configure()
        for approve in (False, "true", 1):
            self.assertEqual(self.send("createSchedule", approve=approve, **request), {"error": "approval"})
            self.assertEqual(self.send("removeSchedule", approve=approve, item={}), {"error": "approval"})
        for extra in (dict(path="/tmp"), dict(source="mcp"), dict(payload="shell"), dict(id=str(uuid.uuid4()))):
            self.assertEqual(self.send("prepareSchedule", **request, **extra), {"error": "invalid"})
        self.assertEqual(self.send("schedule", id=str(uuid.uuid4())), {"error": "unknown"})
        self.assertEqual(self.send("schedule", id="../settings"), {"error": "invalid"})
        self.assertEqual(self.service, {})

    def test_review_and_registration_only_validate_eligible_workflows(self):
        request = dict(self.save(editor.local()), engine="swamp", when=DAILY)
        self.assertEqual(self.send("prepareSchedule", **request),
                         dict(request, routers=[], steps=editor.local()["steps"]))
        self.engine.assert_called_once()
        with patch.object(cron, "engine_path", side_effect=Refused("private program")):
            self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "workflow"})
        with patch.object(cron.schedule_run, "validate", return_value="0"*64):
            self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "stale"})
        self.binding.return_value = "b"*64
        self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "scope"})
        self.assertEqual(self.service, {})
        self.read.assert_not_called()

    def test_metadata_wait_cannot_bypass_plugin_opt_out(self):
        request = dict(self.save(editor.local()), engine="native", when=DAILY)
        locked = cron.locked

        @contextmanager
        def revoked(home):
            with locked(home) as root:
                self.configure(enableSchedule=False)
                yield root

        with patch.object(cron, "locked", revoked):
            self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "disabled"})
        self.rpc.assert_not_called()

    def test_ambiguous_read_is_sanitized_and_will_not_mutate(self):
        item = self.create(dict(self.save(editor.local()), engine="native", when=DAILY))
        approval = self.review(item)
        with patch.object(cron, "gateway", side_effect=TimeoutError("private details")):
            self.assertEqual(self.send("schedules"), {"error": "gateway"})
            self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "gateway"})
        self.assertEqual(cron.records(self.root)[item["id"]]["state"], "active")
        self.assertEqual(len(self.service), 1)

    def test_one_use_capture_refused_even_once(self):
        steps = [editor.node("s", registry.STATUS), editor.node("x", registry.CAPTURE, "s", argument="first"),
                 editor.node("out", "studio.report", "s", "x")]
        with patch.object(mcp_lab, "scope", return_value=dict(routers=["R1"], mcp="a"*64)), \
                patch.object(controller, "verify"):
            saved = self.save(dict(editor.local(), routers=["R1"], steps=steps))
            for when in (ONCE, DAILY):
                request = dict(saved, engine="native", when=when)
                self.assertEqual(self.send("prepareSchedule", **request), {"error": "workflow"})
                self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "workflow"})
        self.assertFalse(self.service)

    def test_invalid_local_time_or_zone_and_too_late_commit(self):
        request = dict(self.save(editor.local()), engine="native")
        for when in ("daily", ["daily", "7:00", "UTC"], ["daily", "07:00", "../tmp"],
                     ["daily", "07:00", "Bad/Zone"], ["once", "2027-02-30T01:00:00Z"]):
            self.assertEqual(self.send("prepareSchedule", when=when, **request), {"error": "time"})
        self.assertIn("steps", self.send("prepareSchedule", when=ONCE, **request))
        self.clock.return_value = NOW - timedelta(seconds=59)
        self.assertEqual(self.send("createSchedule", when=ONCE, approve=True, **request), {"error": "time"})
        self.assertFalse(self.service)

    def test_duplicate_after_missing_reply_must_match_digest_and_respect_limit(self):
        request = dict(self.save(editor.local()), engine="native", when=DAILY)
        item = self.create(request)
        with patch.object(cron, "MAX_JOBS", 1):
            self.assertEqual(self.send("createSchedule", approve=True, **request), dict(status="existing", item=item))
            self.assertEqual(self.send("prepareSchedule", **dict(request, engine="swamp")), {"error": "limit"})
        record = cron.records(self.root)[item["id"]]
        cron.persist(self.root, dict(record, sha="0"*64))
        self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "stale"})
        self.assertEqual(len(self.service), 1)
        self.read.assert_not_called()

    def test_recover_partial_add_and_refuse_gateway_id(self):
        def interrupt(cfg, method, **params):
            result = self.gateway(cfg, method, **params)
            if method == "add":
                raise TimeoutError("private CLI stderr")
            return result

        request = dict(self.save(editor.local()), engine="native", when=DAILY)
        self.rpc.side_effect = interrupt
        self.assertEqual(self.send("createSchedule", approve=True, **request), {"error": "uncertain"})
        item, = self.send("schedules")["items"]
        self.assertEqual(item["state"], "pending")
        job_id, = self.service
        self.assertNotIn(job_id, json.dumps(item))
        self.assertEqual(self.send("schedule", id=job_id), {"error": "unknown"})
        self.assertEqual(self.send("createSchedule", approve=True, **request), dict(status="existing", item=item))
        self.assertEqual(self.send("removeSchedule", approve=True, **self.review(item)), dict(status="removed", id=item["id"]))
        self.assertFalse(self.service)

    def test_pending_removal_cannot_target_a_job_that_arrived_after_review(self):
        item = self.create(dict(self.save(editor.local()), engine="native", when=DAILY))
        record = cron.records(self.root)[item["id"]]
        job = self.service.pop(record.pop("job"))
        cron.persist(self.root, dict(record, state="pending"))
        pending = self.send("schedule", id=item["id"])["item"]
        approval = self.review(pending)
        self.service[job["id"]] = job
        self.assertEqual(self.send("schedule", id=item["id"])["item"], pending)
        self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "changed"})
        self.assertEqual(cron.records(self.root)[item["id"]]["state"], "pending")
        self.assertIn(job["id"], self.service)

    def test_pending_removal_cannot_target_a_different_matching_job(self):
        item = self.create(dict(self.save(editor.local()), engine="native", when=DAILY))
        record = cron.records(self.root)[item["id"]]
        old_id = record.pop("job")
        cron.persist(self.root, dict(record, state="pending"))
        pending = self.send("schedule", id=item["id"])["item"]
        approval = self.review(pending)
        self.assertNotIn(old_id, json.dumps(approval))
        replacement = str(uuid.uuid4())
        self.service[replacement] = dict(self.service.pop(old_id), id=replacement)
        self.assertEqual(self.send("schedule", id=item["id"])["item"], pending)
        self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "changed"})
        self.assertIn(replacement, self.service)
        self.assertEqual(cron.records(self.root)[item["id"]]["state"], "pending")

    def test_reconcile_changed_unlinked_or_ambiguous_jobs_before_revoke(self):
        item = self.create(dict(self.save(editor.local()), engine="native", when=DAILY))
        selected = dict(id=item["id"], definition=item["definition"])
        approval = self.review(item)
        self.assertEqual(self.send("removeSchedule", approve=True, item=item), {"error": "invalid"})
        self.assertEqual(self.send("removeSchedule", approve=True, item=item, binding="0"*64), {"error": "changed"})
        self.assertEqual(self.send("prepareRemove", **dict(selected, definition="0"*64)), {"error": "stale"})
        job, = self.service.values()
        for jobs in ([], [dict(job, name="renamed")], [dict(job, payload={"kind": "agentTurn"})],
                     [job, dict(job, id=str(uuid.uuid4()))]):
            with patch.object(cron, "jobs", return_value=jobs):
                self.assertEqual(self.send("prepareRemove", **selected), {"error": "changed"})
                self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "changed"})
        altered = dict(approval, item=dict(item, version=True))
        self.assertEqual(self.send("removeSchedule", approve=True, **altered), {"error": "changed"})
        self.assertEqual(cron.records(self.root)[item["id"]]["state"], "active")
        self.assertEqual(len(self.service), 1)

    def test_unconfirmed_remove_stops_future_starts(self):
        item = self.create(dict(self.save(editor.local()), engine="native", when=DAILY))
        approval = self.review(item)

        def interrupt(cfg, method, **params):
            if method == "remove":
                raise TimeoutError("private gateway details")
            return self.gateway(cfg, method, **params)

        self.rpc.side_effect = interrupt
        self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "uncertain"})
        self.assertEqual(self.send("schedule", id=item["id"])["item"]["state"], "removing")
        with self.assertRaises(Refused):
            cron.fire(self.home, {}, item["id"])
        self.read.assert_not_called()

    def test_gateway_removed_job_but_lost_reply_needs_reconciliation(self):
        item = self.create(dict(self.save(editor.local()), engine="native", when=DAILY))
        approval = self.review(item)

        def lost(cfg, method, **params):
            result = self.gateway(cfg, method, **params)
            if method == "remove":
                raise TimeoutError()
            return result

        self.rpc.side_effect = lost
        self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "uncertain"})
        self.assertFalse(self.service)
        self.assertEqual(self.send("schedule", id=item["id"])["item"]["state"], "removing")
        self.assertEqual(self.send("prepareRemove", id=item["id"], definition=item["definition"]),
                         {"error": "changed"})
        self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "changed"})
        self.assertEqual(sum(call.args[1] == "remove" for call in self.rpc.call_args_list), 1)
        with self.assertRaises(Refused):
            cron.fire(self.home, {}, item["id"])
        self.read.assert_not_called()

    def test_chat_created_schedule_can_be_reviewed_and_removed_while_worker_busy(self):
        publish(self.home)
        chat = cron.manage(self.home, {}, ["create", "private-case", "v1", "native", "healthy", *DAILY])
        key = chat["items"][0]["id"]
        with cron.worker_lock(self.home):
            item, = self.send("schedules")["items"]
            self.assertEqual(item["source"], "healthy")
            self.assertEqual(item["id"], key)
            self.assertEqual(self.send("removeSchedule", approve=True, **self.review(item)), dict(status="removed", id=key))
        self.assertFalse(self.service)

    def test_two_engines_keep_verified_slot_evidence_after_removal(self):
        saved = self.save(editor.local())
        with patch.object(swamp_graph, "run", side_effect=scheduled) as swamp:
            for engine in ("native", "swamp"):
                self.clock.return_value = NOW - timedelta(minutes=2)
                before = self.create(dict(saved, engine=engine, when=ONCE))
                approval = self.review(before)
                key = before["id"]
                job, = self.service.values()
                job["state"]["runningAtMs"] = int(NOW.timestamp() * 1000)
                self.clock.return_value = NOW
                self.assertEqual(self.send("schedule", id=key)["item"]["state"], "queued")
                cron.fire(self.home, {}, key)
                job["enabled"] = False
                current = self.send("schedule", id=key)["item"]
                self.assertEqual((current["state"], current["slot"], current["next"]), ("completed", ONCE[-1], None))
                original = cron.records(self.root)[key]
                cron.persist(self.root, dict(original, slot="2027-01-04T12:01:00Z"))
                self.assertEqual(self.send("schedule", id=key), {"error": "unavailable"})
                cron.persist(self.root, original)
                self.assertEqual(self.send("removeSchedule", approve=True, **approval), {"error": "changed"})
                self.assertEqual(self.send("removeSchedule", approve=True, **self.review(current)),
                                 dict(status="removed", id=key))
                report, _ = delivery.original(self.home, saved["name"], current["run"])
                self.assertEqual(report["schedule"], dict(id=key, slot=ONCE[-1]))
                self.assertEqual(report["engine"], engine)
        self.assertEqual(self.read.call_count, 2)
        swamp.assert_called_once()
