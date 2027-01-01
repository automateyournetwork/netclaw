"""Isolated private editor, SQLite, workflow GAIT and simulated workspace checks."""
from contextlib import closing
from copy import deepcopy
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import controller, delivery, editor, mcp_lab, registry, reports, scheduling, session
from workflow_studio import studio, subnet_provider, swamp_graph
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish
from test_timeline import scheduled


def node(label, op, *after, argument=""):
    return dict(id=label, op=op, after=list(after), argument=argument)


def local(base=0):
    return dict(name="site", base=base, engine="native", routers=[], steps=[
        node("ip", registry.SUBNET, argument="192.0.2.0/24"), node("out", "studio.report", "ip")])


def fleet():
    return dict(name="morning", base=0, engine="swamp", routers=[f"R{i}" for i in range(1, 7)], steps=[
        node("lab", registry.STATUS), node("peers", registry.FLEET, "lab"),
        node("images", registry.IMAGES, "lab"), node("out", "studio.report", "lab", "peers", "images")])


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.umask, os.umask(0o077))
        root = Path(tmp.name).resolve()
        self.home = root / ".openclaw"
        self.library = self.home / "workflow-studio/library.sqlite"
        workspace = self.home / "workspace"
        workspace.mkdir(parents=True)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(workspace)
        self.config = self.home / "openclaw.json"
        self.config.write_text(json.dumps(dict(gateway=dict(mode="local", bind="loopback"))))
        self.start(patch.dict(os.environ, HOME=str(root), NETCLAW_RUNTIME="openclaw", PATH=os.environ["PATH"],
                              OPENCLAW_STATE_DIR=str(self.home), NETCLAW_STUDIO_EDITOR="1", clear=True))
        self.start(patch.object(session, "preflight", return_value="local"))
        self.record = self.start(patch.object(session, "record"))
        self.binding = self.start(patch.object(subnet_provider, "binding", return_value="a"*64))
        self.read = self.start(patch.object(subnet_provider, "read",
                                            return_value=dict(kind="subnet", cidr="192.0.2.0/24")))
        self.start(patch.object(delivery, "deliver", side_effect=AssertionError("unexpected agent relay")))

    def start(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def send(self, action, **body):
        return editor.request(json.dumps(dict(action=action, **body)).encode())

    def save(self, draft):
        preview = self.send("preview", draft=draft)
        self.assertEqual(preview["draft"], draft)
        self.assertRegex(preview["review"], "^[a-f0-9]{64}$")
        saved = self.send("save", draft=draft, review=preview["review"], approve=True)
        self.assertEqual(saved, dict(name=draft["name"], version=draft["base"]+1, definition=preview["review"]))
        return saved

    def test_owner_policy_and_opt_in_before_library_access(self):
        for key, value in [("NETCLAW_STUDIO_EDITOR", "0"), ("NETCLAW_RUNTIME", "hermes"),
                           ("OPENCLAW_STATE_DIR", "/tmp"), ("NETCLAW_R17_NAMED_EXECUTION", "1"),
                           ("N2N_PROTECTED_OPERATIONS", "1"), ("HUD_AGENT_ID", "tenant"),
                           ("NETCLAW_OPEN_LAB_WORKSPACE_CONFIG", "private"), ("NETCLAW_HUD_AUTH", "itential")]:
            with self.subTest(key=key), patch.dict(os.environ, {key: value}):
                self.assertEqual(self.send("catalog"), {"error": "unavailable"})
        self.config.write_text(json.dumps({"agents": {"list": [{"id": "tenant", "default": True}]}}))
        self.assertEqual(self.send("catalog"), {"error": "unavailable"})
        self.assertFalse(self.library.exists())

    def test_main_workspace_must_match_the_active_gait_root(self):
        for profile in ({"defaults": {"workspace": "/other"}}, {"entries": {"main": {"workspace": "/other"}}},
                        {"list": [{"id": "main", "workspace": "/other"}]}):
            with self.subTest(profile=profile):
                self.config.write_text(json.dumps({"agents": profile}))
                self.assertEqual(self.send("preview", draft=local()), {"error": "unavailable"})
        self.config.write_text(json.dumps({"agents": {"defaults": {"workspace": "~/.openclaw/workspace"},
                                                     "entries": {"main": {"workspace": str(Path.cwd())}}}}))
        self.assertEqual(self.send("preview", draft=local())["version"], 1)
        self.assertFalse(self.library.exists())

    def test_catalog_is_reviewed_and_explicit_about_side_effects(self):
        entries = self.send("catalog")["operations"]
        self.assertEqual([row["op"] for row in entries], sorted(registry.OPERATIONS))
        for row in entries:
            self.assertEqual(set(row), {"op", "provider", "output", "argument", "dependency", "effect", "local"})
        capture, = [row for row in entries if row["op"] == registry.CAPTURE]
        self.assertEqual(capture["effect"], "private-snapshot")
        self.assertFalse(capture["local"])
        self.assertFalse(self.library.exists())

    def test_initial_preview_is_ephemeral_then_save_and_edit_immutable_versions(self):
        with patch.object(studio.gait, "emit", side_effect=AssertionError("unexpected audit write")):
            preview = self.send("preview", draft=local())
        self.assertEqual(preview["version"], 1)
        self.assertFalse(self.library.exists())
        self.record.assert_not_called()
        saved = self.save(local())
        self.assertEqual(self.record.call_args.args[:2], ("local", "save"))
        loaded = self.send("load", name="site", version=1)
        self.assertEqual(loaded, {"draft": local(1), "definition": saved["definition"]})
        edit = deepcopy(loaded["draft"])
        edit["engine"] = "swamp"
        edit["steps"][0]["argument"] = "2001:db8::/32"
        updated = self.save(edit)
        self.assertEqual(updated["version"], 2)
        self.assertNotEqual(updated["definition"], saved["definition"])
        self.assertEqual(self.send("load", name="site", version=1), loaded)
        self.assertEqual(self.send("preview", draft=edit), {"error": "stale"})
        self.assertEqual(self.send("save", draft=local(), approve=True, review=saved["definition"]), {"error": "stale"})
        with delivery.library(self.home) as (_, db):
            self.assertEqual(db.execute("SELECT version FROM compositions ORDER BY version").fetchall(), [(1,), (2,)])
        self.read.assert_not_called()

    def test_no_unreviewed_input_or_commit(self):
        for raw in (b'{"action":"catalog","action":"save"}', b'{', b'x'*(editor.MAX_BYTES+1)):
            self.assertEqual(editor.request(raw), {"error": "invalid"})
        for draft in (dict(local(), base=True), dict(local(), path="/tmp"), dict(local(), engine="default"),
                      dict(local(), name="x run"), dict(local(), routers=["local"]), dict(local(), routers=["R1"]),
                      dict(fleet(), routers=["R1", "R1"]), dict(fleet(), routers=[]),
                      dict(fleet(), routers=["R1,R2"]), dict(fleet(), routers=list("ABCDEFG"))):
            self.assertIn("error", self.send("preview", draft=draft))
        for idx, changes in [(0, dict(op="raw.exec")), (0, dict(argument="show version")),
                             (0, dict(id="bad:label")), (0, dict(after=["out"])), (0, dict(secret="x")),
                             (1, dict(id="ip")), (1, dict(after=["ip", "ip"])), (1, dict(after=[])),
                             (1, dict(argument="unexpected"))]:
            draft = local()
            draft["steps"][idx].update(changes)
            self.assertIn("error", self.send("preview", draft=draft))
        for flag in (False, 1, "true", None):
            self.assertEqual(self.send("save", draft=local(), approve=flag, review="a"*64), {"error": "approval"})
        self.assertFalse(self.library.exists())

    def test_six_router_graph_review_pins_scope_without_provider_reads(self):
        def scope(directory, routers):
            return dict(routers=routers, mcp="private-binding", binding={"host": "private-host"})

        with patch.object(mcp_lab, "scope", side_effect=scope), patch.object(controller, "verify"), \
                patch.object(controller, "read", side_effect=AssertionError("unexpected provider read")):
            saved = self.save(fleet())
            result = self.send("prepareRun", **saved, engine="native")
            self.assertEqual(result, dict(**saved, engine="native", routers=fleet()["routers"], steps=fleet()["steps"]))
            self.assertNotIn("private-", json.dumps(result))
            draft = fleet()
            draft["steps"][2]["after"] = ["peers"]
            self.assertEqual(self.send("preview", draft=draft), {"error": "invalid"})
            with patch.object(controller, "verify", side_effect=Refused("private-secret")):
                self.assertEqual(self.send("prepareRun", **saved, engine="swamp"), {"error": "scope"})

    def test_conflicting_chat_draft_preserved_and_other_names_can_still_save(self):
        approved = self.send("preview", draft=local())
        studio.execute(self.home, "compose draft-ops site new native local "
                       "ip:subnet-calculator.summary=198.51.100.0/24 r:studio.report:ip")
        before = self.library.read_bytes()
        self.assertEqual(self.send("preview", draft=local()), {"error": "draft"})
        self.assertEqual(self.send("save", draft=local(), review=approved["review"], approve=True), {"error": "draft"})
        self.assertEqual(self.library.read_bytes(), before)
        self.save(dict(local(), name="other"))
        self.assertIn("198.51.100.0/24", studio.execute(self.home, "compose show site draft"))

    def test_full_digest_and_fresh_bindings_are_required_even_under_write_lock(self):
        preview = self.send("preview", draft=local())
        altered = preview["review"][:16] + "0"*48
        self.assertEqual(self.send("save", draft=local(), review=altered, approve=True), {"error": "review"})
        self.binding.return_value = "b"*64
        self.assertEqual(self.send("save", draft=local(), review=preview["review"], approve=True), {"error": "review"})
        self.binding.return_value = "a"*64
        with self.assertRaises(Refused):
            studio.execute(self.home, editor._command(local()), chat=True, editor_review=altered)
        self.assertEqual(studio.execute(self.home, "compose list").splitlines()[0], "No compositions.")
        self.record.assert_not_called()

    def test_v2_is_read_only_and_active_scheduled_writer_blocks_editor(self):
        publish(self.home)
        self.assertEqual(self.send("load", name="private-case", version=1), {"error": "unsupported"})
        self.assertEqual(self.send("preview", draft=dict(local(1), name="private-case")), {"error": "unsupported"})
        review = self.send("preview", draft=local())["review"]
        with scheduling.worker_lock(self.home):
            self.assertEqual(self.send("save", draft=local(), review=review, approve=True), {"error": "busy"})
        self.save(local())

    def test_both_engines_are_explicit_direct_and_match_retained_projections(self):
        saved = self.save(local())
        self.assertEqual(self.send("run", **saved, engine="swamp", approve=False), {"error": "approval"})
        self.read.assert_not_called()
        with patch.object(swamp_graph, "run", side_effect=scheduled) as scheduler:
            for engine in ("native", "swamp"):
                args = dict(**saved, engine=engine)
                prepared = self.send("prepareRun", **args)
                self.assertEqual(prepared["engine"], engine)
                report = self.send("run", **args, approve=True)["report"]
                expected = json.loads(reports.execute(self.home, ["report", "site", report["run"], "--json"]))
                self.assertEqual(report, dict(expected, trigger="direct"))
                self.assertEqual(report["engine"], engine)
                self.assertIsNone(report["usage"]["total"])
                self.assertEqual(report["definition"], saved["definition"])
            scheduler.assert_called_once()
        self.assertEqual(self.read.call_count, 2)

    def test_changed_definition_at_review_handoff_and_under_lock_cannot_run(self):
        saved = self.save(local())
        stale = dict(saved, definition="c"*64)
        self.assertEqual(self.send("run", **stale, engine="native", approve=True), {"error": "stale"})
        args = ["site", "v1", "native", "ops"]
        with self.assertRaises(Refused):
            delivery._direct(self.home, args, expected_definition=stale["definition"])
        original = studio.execute

        def changed(*args, **kwargs):
            with closing(sqlite3.connect(self.library)) as db, db:
                raw, = db.execute("SELECT spec FROM compositions WHERE version=1").fetchone()
                spec = dict(json.loads(raw), engine="swamp")
                db.execute("UPDATE compositions SET spec=?,sha=?", (json.dumps(spec), studio.digest(spec)))
            return original(*args, **kwargs)

        with patch.object(studio, "execute", side_effect=changed):
            self.assertEqual(self.send("run", **saved, engine="native", approve=True), {"error": "uncertain"})
        self.read.assert_not_called()

    def test_uncertain_workspace_commit_keeps_one_recoverable_version_and_run(self):
        self.record.side_effect = Refused("private branch detail")
        review = self.send("preview", draft=local())["review"]
        self.assertEqual(self.send("save", draft=local(), review=review, approve=True), {"error": "uncertain"})
        saved = self.send("load", name="site", version=1)
        self.assertEqual(saved["definition"], review)
        self.assertEqual(self.send("run", name="site", version=1, engine="native", definition=review,
                                   approve=True), {"error": "uncertain"})
        self.read.assert_called_once()
        with delivery.library(self.home) as (_, db):
            self.assertEqual(db.execute("SELECT COUNT(*) FROM runs").fetchone()[0], 1)
