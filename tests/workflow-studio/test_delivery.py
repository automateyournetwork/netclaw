"""Exercise the relay against real temporary Studio and GAIT stores without a gateway."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import delivery, session, studio, subnet_provider
from workflow_studio.bgp import Refused

ARGS = ["run", "site", "v1", "native", "ops"]


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.workspace = self.home / "workspace"
        self.workspace.mkdir(mode=0o700)
        self.directory = self.home / "workflow-studio"
        self.library = self.directory / "library.sqlite"
        self.addCleanup(os.umask, os.umask(0o077))
        self.enter(patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True))
        self.enter(patch.object(session, "preflight", return_value="local"))
        self.record = self.enter(patch.object(session, "record"))
        self.enter(patch.object(subnet_provider, "binding", return_value="a" * 64))
        self.read = self.enter(patch.object(subnet_provider, "read",
                               return_value=dict(kind="subnet", cidr="192.0.2.0/24")))
        draft = studio.execute(self.home, "compose draft-ops site new native local "
                               "ip:subnet-calculator.summary=192.0.2.0/24 out:studio.report:ip")
        studio.execute(self.home, "compose save site " + re.search(r"Review ([a-f0-9]{16})", draft)[1])

    def enter(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def run_site(self, chat=True):
        text = studio.execute(self.home, "compose " + " ".join(ARGS), chat=chat)
        return text, text.rsplit(" · operation ", 1)[1]

    def test_exact_old_and_compact_formats_are_recoverable_by_uuid(self):
        full, old = self.run_site(chat=False)
        compact, run = self.run_site()
        self.assertEqual(delivery.receipt(self.home, "site", old), full)
        self.assertNotIn("Full receipt", full)
        report, commit = delivery.original(self.home, "site", run)
        self.assertEqual(compact, studio.tool_render(report) + "\n" + studio.receipt_line(commit, run))
        self.assertIn("Full receipt · site " + run, compact)
        self.assertNotIn(studio.digest(report["result"]), compact)
        self.assertIn(studio.digest(report["result"]), delivery.receipt(self.home, "site", run))
        self.record.assert_called_once_with("local", "run", run, commit, "HEALTHY")

    def test_identity_and_request_mismatches_are_refused(self):
        _, run = self.run_site()
        for name, key in [("other", run), ("site", "latest"), ("site", str(uuid.uuid4()))]:
            with self.subTest(name=name, key=key), self.assertRaises(Refused):
                delivery.receipt(self.home, name, key)
        request = delivery.target(self.home, ARGS)
        for index, value in [(2, "v2"), (3, "swamp"), (4, "healthy")]:
            args = ARGS.copy()
            args[index] = value
            with self.subTest(index=index), self.assertRaises(Refused):
                delivery.verify(self.home, dict(request, args=args), run)
        with self.assertRaises(Refused):
            delivery.verify(self.home, dict(request, definition="0" * 64), run)
        with patch.dict(os.environ, N2N_PROTECTED_OPERATIONS="1"), self.assertRaises(Refused):
            delivery.receipt(self.home, "site", run)

    def test_database_edits_cannot_override_the_evaluation_or_saved_version(self):
        _, run = self.run_site()
        with closing(sqlite3.connect(self.library)) as db:
            raw = db.execute("SELECT report FROM runs WHERE id=?", (run,)).fetchone()[0]
            altered = dict(json.loads(raw), status="edited")
            db.execute("UPDATE runs SET report=? WHERE id=?", (json.dumps(altered), run))
            db.commit()
            with self.assertRaises(Refused):
                delivery.receipt(self.home, "site", run)
            db.execute("UPDATE runs SET report=? WHERE id=?", (raw, run))
            raw = db.execute("SELECT spec FROM compositions WHERE version=1").fetchone()[0]
            altered = dict(json.loads(raw), engine="swamp")
            db.execute("UPDATE compositions SET spec=?,sha=? WHERE version=1",
                       (json.dumps(altered), studio.digest(altered)))
            db.commit()
            with self.assertRaises(Refused):
                delivery.receipt(self.home, "site", run)

    def test_library_symlink_is_refused(self):
        original = self.library.rename(self.directory / "other.sqlite")
        self.library.symlink_to(original)
        with self.assertRaises(Refused):
            delivery.target(self.home, ARGS)

    def test_recipe_save_reports_the_correct_namespace_without_auto_saving(self):
        with self.assertRaisesRegex(Refused, "compose show site"):
            studio.execute(self.home, "save site")
        studio.execute(self.home, "compose draft-ops site v1 native local "
                       "ip:subnet-calculator.summary=192.0.2.0/24 out:studio.report:ip")
        with self.assertRaisesRegex(Refused, "compose save site REVIEW"):
            studio.execute(self.home, "save site")
        self.assertIn("Draft", studio.execute(self.home, "compose show site draft"))

    def gateway(self, callback, meta=None):
        def invoke(args, *, cwd, stdout, **kwargs):
            self.assertEqual(cwd, self.workspace)
            key = args[args.index("--session-key") + 1].split("studio-")[1]
            self.assertIn("_claim " + key, args[args.index("--message") + 1])
            previous = Path.cwd()
            try:
                os.chdir(cwd)
                reply = callback(key)
            finally:
                os.chdir(previous)
            stdout.write(json.dumps({"result": {"payloads": [{"text": reply}], "meta": meta}}).encode())
            return SimpleNamespace(returncode=0)

        # Leave the subprocess module used by GAIT's Git calls untouched.
        proxy = SimpleNamespace(run=Mock(side_effect=invoke), DEVNULL=subprocess.DEVNULL,
                                SubprocessError=subprocess.SubprocessError)
        self.enter(patch.object(delivery, "subprocess", proxy))
        return proxy.run

    def test_model_invention_is_ignored_and_one_claim_cannot_run_twice(self):
        def altered(key):
            text = delivery.claim(self.home, key)
            with self.assertRaises(Refused):
                delivery.claim(self.home, key)
            return text.replace("192.0.2.0", "192.0.2.128")

        gateway = self.gateway(altered)
        full, audit = delivery.deliver(self.home, ARGS)
        self.assertIn("192.0.2.0/24", full)
        self.assertNotIn("192.0.2.128", full)
        self.assertEqual(audit, dict(model_reply_exact=False, tokens=None))
        gateway.assert_called_once()
        self.read.assert_called_once()
        self.assertFalse(list(self.directory.glob("request-*")))

    def test_verbatim_compact_reply_and_usage_are_audited_separately(self):
        self.gateway(lambda key: "```text\n" + delivery.claim(self.home, key) + "\n```")
        with patch.object(delivery, "_usage", return_value=731) as usage:
            full, audit = delivery.deliver(self.home, ARGS)
        self.assertRegex(full, r" · report [a-f0-9]{64}")
        self.assertEqual(audit, dict(model_reply_exact=True, tokens=731))
        usage.assert_called_once()

    def test_unclaimed_reply_cannot_replay_a_previous_receipt(self):
        full, _ = self.run_site(chat=False)
        gateway = self.gateway(lambda key: full)
        with self.assertRaises(Refused):
            delivery.deliver(self.home, ARGS)
        gateway.assert_called_once()
        self.read.assert_called_once()
        self.assertFalse(list(self.directory.glob("request-*")))

    def test_gateway_metrics_separate_mistyped_commit_from_changed_values(self):
        meta = dict(durationMs=3501, agentMeta={"model": "test-model", "private": "redact-me"})
        def altered(key):
            original = delivery.claim(self.home, key)
            return re.sub(r"GAIT commit [0-9a-f]", "GAIT commit ", original)

        self.gateway(altered, meta)
        text, metadata = delivery.deliver(self.home, ARGS)
        self.assertRegex(text, "GAIT commit [a-f0-9]{40} · operation ")
        self.assertEqual(metadata, dict(model="test-model", gateway_ms=3501, ids_exact=False,
                                        values_exact=True, model_reply_exact=False, tokens=None))

    def test_reply_presence_metrics_do_not_imply_exact_text(self):
        self.gateway(lambda key: "unverified commentary\n" + delivery.claim(self.home, key),
                     dict(durationMs=500, agentMeta={"model": "local/test"}))
        _, audit = delivery.deliver(self.home, ARGS)
        self.assertTrue(audit["ids_exact"] and audit["values_exact"])
        self.assertFalse(audit["model_reply_exact"])

    def test_invalid_gateway_metadata_stays_private(self):
        self.gateway(lambda key: delivery.claim(self.home, key),
                     dict(durationMs=True, agentMeta={"model": "redact\nme"}))
        _, audit = delivery.deliver(self.home, ARGS)
        self.assertEqual(audit, dict(model_reply_exact=True, tokens=None))

    def test_expired_or_changed_request_does_no_work(self):
        def refuse(key):
            path = self.directory / ("request-" + key) / "pending.json"
            data = json.loads(path.read_text())
            for changes in [dict(expires=0), dict(definition="0" * 64), dict(key=str(uuid.uuid4()))]:
                path.write_text(json.dumps(dict(data, **changes)))
                with self.assertRaises(Refused):
                    delivery.claim(self.home, key)
            return "no result"

        gateway = self.gateway(refuse)
        with self.assertRaises(Refused):
            delivery.deliver(self.home, ARGS)
        gateway.assert_called_once()
        self.read.assert_not_called()

    def test_old_evaluation_cannot_stand_in_for_a_new_claim(self):
        self.gateway(lambda key: delivery.claim(self.home, key))
        full, _ = delivery.deliver(self.home, ARGS)

        def replay(key):
            folder = self.directory / ("request-" + key)
            (folder / "claim").write_text(key)
            (folder / "result").write_text(full.rsplit(" · operation ", 1)[1])
            return full

        self.gateway(replay)
        with self.assertRaisesRegex(Refused, "unconfirmed"):
            delivery.deliver(self.home, ARGS)
        self.read.assert_called_once()


if __name__ == "__main__":
    unittest.main()
