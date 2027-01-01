"""Legacy CML status policy with isolated GAIT storage and simulated controller observations."""
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import compatibility, controller, mcp_lab, registry, state_mcp, studio, swamp_graph
from workflow_studio.bgp import Refused


class LegacyCMLTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.folder = self.home / "workflow-studio"
        env = patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))
        self.verify = self.stub(controller, "verify")
        self.status = self.stub(controller, "read")
        self.read = self.stub(mcp_lab, "read")
        self.capture = self.stub(state_mcp, "capture")
        self.read.return_value = dict(kind="peers", established=2, down=0, zero=0, missing=0, unknown=0)

    def stub(self, module, name):
        mock = patch.object(module, name, autospec=True)
        self.addCleanup(mock.stop)
        return mock.start()

    def version(self, old=compatibility.V320, guarded=True, capture=False):
        tokens = ["power:cml-lab-lifecycle.status"]
        if guarded:
            tokens.append("read:pyats-state-compare.snapshot=first:power" if capture else "read:pyats-routing.bgp:power")
        tokens.append("r:studio.report:power,read" if guarded else "r:studio.report:power")
        scope = dict(routers=["A", "B"], binding={"lab": "offline"}, mcp="offline")
        graph = registry.compile_plan(tokens, self.folder, scope)
        if old:
            del graph["sources"]["packs.py"]
            graph["sources"]["registry.py"] = old
        return dict(name="legacy", engine="native", version=1, scope=scope, tokens=tokens, graph=graph, parent=None)

    def test_impact_is_conditional_only_for_changed_status_semantics(self):
        for source, verdict in ((compatibility.V320, compatibility.CONDITIONAL),
                                (compatibility.V321, "compatible"), (compatibility.V322, "compatible"),
                                (None, "exact")):
            spec = self.version(source)
            original = deepcopy(spec)
            self.assertEqual(registry.validate(spec, self.folder), verdict)
            self.assertEqual(spec, original)
        self.status.assert_not_called()
        self.read.assert_not_called()
        self.verify.assert_called()

    def test_legacy_guard_does_not_relax_source_scope_or_type_checks(self):
        for path, field, value in (("sources", "registry.py", "1"*64),
                                   ("sources", "controller.py", "2"*64),
                                   ("pins", "cml-lab-lifecycle", "3"*64),
                                   ("controllerPins", "unknown", "4"*64)):
            spec = self.version()
            spec["graph"][path][field] = value
            with self.subTest(field=field), self.assertRaises(Refused):
                registry.validate(spec, self.folder)
        spec = self.version()
        spec["graph"]["steps"][0]["contract"]["version"] = True
        with self.assertRaises(Refused):
            registry.validate(spec, self.folder)
        self.verify.assert_not_called()
        self.verify.side_effect = Refused("Scope changed.")
        with self.assertRaisesRegex(Refused, "Scope changed"):
            registry.validate(self.version(), self.folder)
        self.status.assert_not_called()

    def test_legacy_operates_only_on_unchanged_status_states(self):
        spec = self.version()
        registry.validate(spec, self.folder)
        for state in sorted(controller.STATES - {"ERROR"}):
            with self.subTest(state=state):
                self.status.return_value = dict(kind="status", state=state, routers=2, booted=2 if state == "STARTED" else 0)
                self.read.reset_mock()
                result = registry.run(spec, self.folder, "native", "test", lambda *_: None)["result"]
                self.assertEqual(result["alerts"], [])
                self.assertEqual(result["gaps"], [] if state == "STARTED" else ["read"])
                self.assertEqual(result["status"], "HEALTHY" if state == "STARTED" else "INCOMPLETE")
                self.assertEqual(self.read.call_count, int(state == "STARTED"))
        self.status.return_value = dict(kind="status", state="STARTED", routers=2, booted=1)
        result = registry.run(spec, self.folder, "native", "test", lambda *_: None)["result"]
        self.assertEqual(result["status"], "INCOMPLETE")
        with self.assertRaises(Refused):
            compatibility.guard(compatibility.V320, {"state": "FUTURE"})

    def test_legacy_error_never_returns_status_or_unlocks_device_and_capture_steps(self):
        self.status.return_value = dict(kind="status", state="ERROR", routers=2, booted=2)

        def scheduler(dispatch, operation, directory):
            dispatch.step("power")
            self.fail("The Swamp scheduler received a result for an incompatible CML state.")

        with patch.object(swamp_graph, "run", side_effect=scheduler) as swamp:
            for spec in (self.version(guarded=False), self.version(), self.version(capture=True)):
                registry.validate(spec, self.folder)
                for engine in ("native", "swamp"):
                    events = []
                    with self.subTest(engine=engine), self.assertRaisesRegex(Refused, "CML ERROR.*Review a new version"):
                        registry.run(spec, self.folder, engine, "test", lambda *args: events.append(args))
                    self.assertEqual(events, [("power", "started")])
            self.assertEqual(swamp.call_count, 3)
        self.read.assert_not_called()
        self.capture.assert_not_called()

    def test_newer_approvals_keep_their_own_error_warning(self):
        self.status.return_value = dict(kind="status", state="ERROR", routers=2, booted=2)
        for pin in (compatibility.V321, compatibility.V322, None):
            for guarded in (False, True):
                spec = self.version(pin, guarded=guarded)
                registry.validate(spec, self.folder)
                result = registry.run(spec, self.folder, "native", "test", lambda *_: None)["result"]
                self.assertEqual(result["alerts"], ["power"])
                self.assertEqual(result["status"], "INCOMPLETE" if guarded else "WARNING")
        self.read.assert_not_called()

    def test_error_leaves_only_a_refusal_then_recovery_reuses_the_same_approval(self):
        spec = self.version()
        raw, digest = json.dumps(spec), studio.digest(spec)
        studio.execute(self.home, "compose list")
        directory, db = studio.open_store(self.home)
        with closing(db):
            with db:
                db.execute("INSERT INTO compositions VALUES('@legacy',1,?,?)", (raw, digest))
            self.assertIn(compatibility.CONDITIONAL, studio.execute(self.home, "compose impact legacy v1"))
            self.status.assert_not_called()
            self.status.return_value = dict(kind="status", state="ERROR", routers=2, booted=0)
            with self.assertRaisesRegex(Refused, "CML ERROR") as exc:
                studio.execute(self.home, "compose run legacy v1 native ops")
            commit = re.search(r"GAIT commit ([a-f0-9]+)", str(exc.exception))[1]
            trail = self.home / "n2n/gait"
            event = json.loads(studio.gait_segments.trail_at(trail, commit).splitlines()[-1])
            audit = json.loads(event["target"])
            self.assertEqual((audit["phase"], audit["definition"]), ("refused", digest))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 0)
            self.status.return_value.update(state="STOPPED")
            studio.execute(self.home, "compose rerun legacy v1 native ops")
            report, _ = studio.verified_run(db, directory, "@legacy")
            self.assertEqual((report["status"], report["definition"]), ("INCOMPLETE", digest))
            self.assertEqual(db.execute("SELECT version,spec,sha FROM compositions").fetchall(), [(1, raw, digest)])
            self.read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
