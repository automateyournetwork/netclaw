"""Control-plane tests use a private store, a fake clock and an in-memory cron service."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Event
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import scheduling as cron
from workflow_studio.bgp import Refused

TARGET = ["morning", "v2", "native", "ops"]
DAILY = ["create", *TARGET, "daily", "07:00", "America/Toronto"]
ONCE = ["create", *TARGET, "once", "2027-01-04T12:00:00Z"]
NOW = datetime(2027, 1, 4, 12, tzinfo=timezone.utc)


class ScheduleTests(unittest.TestCase):
    def replace(self, obj, name, **kwargs):
        p = patch.object(obj, name, **kwargs)
        self.addCleanup(p.stop)
        return p.start()

    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve() / ".openclaw"
        (self.home / "workflow-studio").mkdir(parents=True)
        self.clock = self.replace(cron, "now", return_value=NOW - timedelta(minutes=2))
        self.validate = self.replace(cron.schedule_run, "validate", return_value="a" * 64)
        self.run = str(uuid.uuid4())
        self.dispatch = self.replace(cron.schedule_run, "dispatch", return_value=({"run": self.run}, "b" * 40))
        self.service = {}
        self.rpc = self.replace(cron, "gateway", side_effect=self.gateway)

    def gateway(self, cfg, method, **params):
        if method == "status":
            return {"enabled": True}
        if method == "list":
            return {"jobs": list(self.service.values()), "hasMore": False}
        if method == "add":
            job = dict(params, id=str(uuid.uuid4()), state=dict(nextRunAtMs=int(NOW.timestamp() * 1000)))
            self.service[job["id"]] = job
            return job
        if method == "get":
            return self.service[params["id"]]
        if method == "remove":
            return {"removed": bool(self.service.pop(params["id"]))}
        self.fail(method)

    def manage(self, *args):
        return cron.manage(self.home, {}, list(args))

    def register(self, request=DAILY):
        item, = self.manage(*request)["items"]
        self.key = item["id"]
        self.job, = self.service.values()
        self.file = self.home / "workflow-studio/schedules" / self.key
        self.clock.return_value = NOW
        self.job["state"]["runningAtMs"] = int(NOW.timestamp() * 1000)
        return item

    def fire(self):
        return cron.fire(self.home, {}, self.key)

    def queued(self, pool, key, cfg):
        """Wait for actual kernel lock contention, independent of thread scheduling."""
        waiting = Event()
        flock = cron.fcntl.flock

        def observe(fd, flags):
            if flags & cron.fcntl.LOCK_EX:
                try:
                    return flock(fd, flags | cron.fcntl.LOCK_NB)
                except BlockingIOError:
                    waiting.set()
                    if flags & cron.fcntl.LOCK_NB:
                        raise
            return flock(fd, flags)

        with patch.object(cron.fcntl, "flock", side_effect=observe):
            future = pool.submit(cron.fire, self.home, cfg, key)
            self.assertTrue(waiting.wait(5), "worker never queued behind the active run")
        return future

    def test_simultaneous_engines_serialize_through_dispatch_and_keep_distinct_results(self):
        self.replace(cron, "engine_path")
        self.register()
        other, = self.manage("create", "morning", "v2", "swamp", "ops", *DAILY[-3:])["items"]
        second = other["id"]
        for job in self.service.values():
            job["state"]["runningAtMs"] = int(NOW.timestamp() * 1000)
        started, release = Event(), Event()
        runs = {self.key: self.run, second: str(uuid.uuid4())}
        order = []

        def dispatch(home, args, sha, key, slot):
            order.append((args[2], key, slot))
            if key == self.key:
                # Dispatch includes the workspace GAIT readback after the SQLite commit.
                started.set()
                self.assertTrue(release.wait(10))
            else:
                self.assertEqual(json.loads(self.file.read_text())["run"], self.run)
            return {"run": runs[key]}, "b" * 40

        self.dispatch.side_effect = dispatch
        with ThreadPoolExecutor(max_workers=3) as pool:
            first = pool.submit(self.fire)
            try:
                self.assertTrue(started.wait(5))
                waiting = self.queued(pool, second, {})
                items = pool.submit(self.manage, "list").result(timeout=5)["items"]
                self.assertEqual({i["id"]: i["slot"] for i in items}, {self.key: ONCE[-1], second: None})
                self.assertEqual(self.dispatch.call_count, 1)
            finally:
                release.set()
            self.assertEqual(first.result(timeout=5), "Studio run " + self.run)
            self.assertEqual(waiting.result(timeout=5), "Studio run " + runs[second])
        self.assertEqual(order, [("native", self.key, ONCE[-1]), ("swamp", second, ONCE[-1])])
        stored = cron.records(self.file.parent)
        self.assertEqual({k: v["run"] for k, v in stored.items()}, runs)

    def test_queued_duplicate_cannot_repeat_a_claim(self):
        self.register()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with cron.worker_lock(self.home):
                waiting = self.queued(pool, self.key, {})
                # Simulate a first worker that claimed this occurrence and then failed.
                item = json.loads(self.file.read_text())
                item.update(day="2027-01-04", slot=ONCE[-1], run=None)
                cron.persist(self.file.parent, item)
            with self.assertRaises(Refused):
                waiting.result(timeout=5)
        self.dispatch.assert_not_called()

    def test_removal_while_queued_revokes_before_dispatch(self):
        self.register()
        with ThreadPoolExecutor(max_workers=2) as pool:
            with cron.worker_lock(self.home):
                waiting = self.queued(pool, self.key, {})
                removed = pool.submit(self.manage, "remove", self.key).result(timeout=5)
                self.assertEqual(removed["status"], "removed")
            with self.assertRaises(Refused):
                waiting.result(timeout=5)
        self.assertFalse(self.file.exists())
        self.dispatch.assert_not_called()

    def test_waiting_worker_reads_opt_out_after_acquiring_lock(self):
        self.register()
        settings = self.replace(cron, "settings", return_value={})
        with ThreadPoolExecutor(max_workers=1) as pool:
            with cron.worker_lock(self.home):
                waiting = self.queued(pool, self.key, None)
                settings.assert_not_called()
                settings.side_effect = Refused("Scheduling disabled")
            with self.assertRaisesRegex(Refused, "Scheduling disabled"):
                waiting.result(timeout=5)
        settings.assert_called_once_with(self.home)
        self.assertNotIn("slot", json.loads(self.file.read_text()))
        self.dispatch.assert_not_called()

    def delayed_worker(self, seconds):
        self.register(ONCE)
        # The gateway started a second late. Its own age remains below 600 at both boundaries.
        self.job["state"]["runningAtMs"] += 1000
        self.clock.return_value = NOW + timedelta(seconds=1)
        with ThreadPoolExecutor(max_workers=1) as pool:
            with cron.worker_lock(self.home):
                waiting = self.queued(pool, self.key, {})
                self.clock.return_value = NOW + timedelta(seconds=seconds)
            return waiting.result(timeout=5)

    def test_queued_worker_admitted_599_seconds_after_slot(self):
        self.assertEqual(self.delayed_worker(599), "Studio run " + self.run)
        self.dispatch.assert_called_once_with(self.home, TARGET, "a" * 64, self.key, ONCE[-1])

    def test_queued_worker_refused_600_seconds_after_slot(self):
        with self.assertRaises(Refused):
            self.delayed_worker(600)
        self.assertNotIn("slot", json.loads(self.file.read_text()))
        self.dispatch.assert_not_called()

    def test_registration_is_private_exact_and_deduplicated(self):
        item = self.register()
        self.assertEqual(item["next"], ONCE[-1])
        self.assertEqual(self.job["schedule"], dict(kind="cron", expr="0 7 * * *", tz="America/Toronto", staggerMs=0))
        self.assertEqual(self.job["delivery"], {"mode": "none"})
        self.assertIs(self.job["failureAlert"], False)
        self.assertEqual(self.job["payload"]["kind"], "command")
        self.assertEqual(self.job["payload"]["argv"],
                         ["/usr/bin/python3", "-I", str(ROOT / "scripts/workflow-schedule.py"), "fire", self.key])
        self.assertEqual(self.file.stat().st_mode & 0o077, 0)
        self.assertEqual(self.manage(*DAILY)["status"], "existing")
        self.assertEqual(len(self.service), 1)
        self.assertEqual(self.manage("remove", self.job["id"]), {"error": "unknown"})
        self.assertEqual(self.manage("remove", self.key)["status"], "removed")
        self.assertEqual(self.service, {})
        with self.assertRaises(Refused):
            self.fire()
        self.dispatch.assert_not_called()

    def test_rejects_invalid_or_early_times(self):
        for when in (["daily", "24:00", "UTC"], ["daily", "07:00", "Bad/Zone"],
                     ["daily", "07:00", "../etc"], ["once", "2027-02-30T00:00:00Z"],
                     ["once", "2027-01-04T11:58:59Z"], ["every", "1s"]):
            self.assertEqual(self.manage("create", *TARGET, *when), {"error": "time"})
        self.assertFalse(self.service)

    def test_repeated_local_time_and_midnight(self):
        a = datetime(2027, 11, 7, 5, 30, tzinfo=timezone.utc)
        b = a + timedelta(hours=1)
        first, second = (cron.occurrence(["daily", "01:30", "America/Toronto"], d) for d in (a, b))
        self.assertEqual(first[1], second[1])
        self.assertNotEqual(first[0], second[0])
        self.assertEqual(cron.occurrence(["daily", "23:59", "UTC"], NOW - timedelta(hours=12)),
                         ("2027-01-03T23:59:00Z", "2027-01-03"))
        with self.assertRaises(Refused):
            cron.occurrence(["daily", "02:30", "America/Toronto"],
                            datetime(2027, 3, 14, 7, 30, tzinfo=timezone.utc))

    def test_worker_admission_uses_due_time(self):
        self.register(ONCE)
        self.job["state"]["runningAtMs"] += 540_000
        self.clock.return_value = NOW + timedelta(minutes=18)
        with self.assertRaises(Refused):
            self.fire()
        self.dispatch.assert_not_called()

    def test_display_distinguishes_queued_running_and_unconfirmed(self):
        self.register()
        queued, = self.manage("list")["items"]
        self.assertEqual((queued["state"], queued["next"]), ("queued", None))
        item = json.loads(self.file.read_text())
        item["slot"] = ONCE[-1]
        cron.persist(self.file.parent, item)
        running, = self.manage("show", self.key)["items"]
        self.assertEqual((running["state"], running["next"]), ("running", None))
        del self.job["state"]["runningAtMs"]
        self.assertEqual(self.manage("show", self.key)["items"][0]["state"], "unconfirmed")

    def test_after_timeout_claim_survives_restart_and_next_day_still_works(self):
        self.register()
        self.dispatch.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.fire()
        started = self.job["state"].pop("runningAtMs")
        self.assertEqual(self.manage("show", self.key)["items"][0]["state"], "unconfirmed")
        self.job["state"]["runningAtMs"] = started
        with self.assertRaises(Refused):
            self.fire()
        self.dispatch.assert_called_once()
        self.dispatch.side_effect = None
        self.clock.return_value += timedelta(days=1)
        self.job["state"]["runningAtMs"] += 86_400_000
        self.fire()
        self.assertEqual(self.dispatch.call_count, 2)

    def test_one_shot_and_wrong_schedule_or_slot_in_verified_receipt(self):
        self.register(ONCE)
        self.assertEqual(self.job["schedule"], {"kind": "at", "at": "2027-01-04T12:00:00.000Z"})
        self.fire()
        self.dispatch.assert_called_once_with(self.home, TARGET, "a" * 64, self.key, ONCE[-1])
        self.job["enabled"] = False
        marker = dict(id=self.key, slot=ONCE[-1])
        report = dict(origin=cron.studio.COMMAND_ORIGIN, schedule=marker)
        self.replace(cron.delivery, "verify", return_value=(report, "b" * 40))
        view = self.manage("show", self.key)["items"][0]
        self.assertEqual((view["state"], view["run"], view["next"]), ("completed", self.run, None))
        for bad in (dict(marker, id=str(uuid.uuid4())), dict(marker, slot="2027-01-04T12:01:00Z")):
            report["schedule"] = bad
            with self.assertRaises(Refused):
                self.manage("list")

    def test_changed_launcher_policy_or_target_cannot_execute(self):
        self.register()
        pristine = deepcopy(self.job)
        for field, value in (("enabled", False), ("payload", dict(kind="agentTurn")), ("failureAlert", True),
                             ("delivery", dict(mode="announce")), ("state", {}), ("agentId", "other")):
            self.job[field] = value
            with self.assertRaises((Refused, KeyError)):
                self.fire()
            self.job.update(pristine)
        record = json.loads(self.file.read_text())
        record["args"][2] = "swamp"
        self.file.write_text(json.dumps(record))
        with self.assertRaises(Refused):
            self.fire()
        with self.assertRaises(Refused):
            self.manage("remove", self.key)
        self.assertEqual(len(self.service), 1)
        self.dispatch.assert_not_called()

    def test_interrupted_add_never_duplicates_or_runs(self):
        def interrupted(cfg, method, **params):
            result = self.gateway(cfg, method, **params)
            if method == "add":
                raise TimeoutError
            return result
        self.rpc.side_effect = interrupted
        with self.assertRaises(TimeoutError):
            self.manage(*DAILY)
        item, = self.manage(*DAILY)["items"]
        self.assertEqual(item["state"], "pending")
        self.assertEqual(len(self.service), 1)
        self.key = item["id"]
        with self.assertRaises(Refused):
            self.fire()
        self.assertEqual(self.manage("remove", self.key)["status"], "removed")
        self.assertFalse(self.service)

    def test_removed_while_in_flight_does_not_reappear(self):
        self.register()
        def action(*args):
            self.manage("remove", self.key)
            return {"run": self.run}, "b" * 40
        self.dispatch.side_effect = action
        self.fire()
        self.assertEqual(self.manage("list")["items"], [])

    def test_opt_out_and_protected_environment(self):
        workspace = self.home / "workspace"
        workspace.mkdir()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(workspace)
        env = patch.dict(os.environ, HOME=str(self.home.parent), PATH="/untrusted", PRIVATE="value", clear=True)
        env.start()
        self.addCleanup(env.stop)
        cfg = dict(checkout=str(ROOT), workspace=str(workspace), enableRun=True, enableSchedule=True)
        plugins = dict(allow=[cron.PLUGIN], entries={cron.PLUGIN: dict(enabled=True, config=cfg)},
                       load=dict(paths=[str(ROOT / "extensions/openclaw/studio-receipt")]))
        config = self.home / "openclaw.json"
        for key in ("enableRun", "enableSchedule", None):
            if key:
                cfg[key] = False
            config.write_text(json.dumps(dict(plugins=plugins, gateway=dict(bind="loopback", auth=dict(mode="token")))))
            if key:
                with self.assertRaises(Refused):
                    cron.settings(self.home)
                cfg[key] = True
        with patch.dict(os.environ, N2N_PROTECTED_OPERATIONS="1"), self.assertRaises(Refused):
            cron.settings(self.home)
        self.assertEqual(cron.settings(self.home), cfg)
        self.assertNotIn("PRIVATE", os.environ)
        self.assertEqual(os.environ["PATH"], "/usr/bin:/bin")
