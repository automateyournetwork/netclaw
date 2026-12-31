"""Post-turn metadata against temporary Studio libraries and real local Git audit trails."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp"), str(Path(__file__).resolve().parent)]
from workflow_studio import delivery, fidelity, reports, session, studio
from workflow_studio.bgp import Refused
from test_swamp_evidence import publish


class FidelityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.library = self.home / "workflow-studio/library.sqlite"
        env = patch.dict(os.environ, HOME=str(self.home), PATH=os.environ["PATH"], clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(os.umask, os.umask(0o077))
        publish(self.home)
        self.run_id, self.evaluation = self.claim()
        self.flags = dict(model_reply_exact=False, ids_exact=True, values_exact=False, gateway_ms=314)

    def claim(self, chat=True):
        with patch.object(session, "preflight", return_value="local"), patch.object(session, "record"):
            text = studio.execute(self.home, "compose run private-case v1 native healthy", chat=chat,
                                  chat_request=str(uuid.uuid4()) if chat else None)
        rid = text.rsplit(" · operation ", 1)[1]
        return rid, delivery.original(self.home, "private-case", rid)[1]

    def check(self):
        with delivery.library(self.home) as (_, db):
            return fidelity.verified(db, self.home, self.run_id, self.evaluation)

    def record(self, **extra):
        return fidelity.record(self.home, self.run_id, self.evaluation, dict(self.flags, **extra))

    def test_optional_metadata_is_independent_of_usage_and_original_receipt(self):
        before = delivery.receipt(self.home, "private-case", self.run_id)
        self.assertIsNone(self.check())
        with delivery.library(self.home) as (_, db):
            self.assertFalse(fidelity.available(db))
        with patch.object(studio.gait_segments, "ROTATE_EVENTS", 1):
            ref = self.record(model="private-model", tokens=123456789, reply="private-reply")
        self.assertNotEqual(ref, self.evaluation)
        self.assertEqual(self.check(), self.flags)
        self.assertEqual(delivery.receipt(self.home, "private-case", self.run_id), before)
        view = json.loads(reports.execute(self.home, ["report", "private-case", self.run_id, "--json"]))
        self.assertEqual(view["chat"], self.flags)
        self.assertIsNone(view["usage"]["total"])
        with delivery.library(self.home) as (_, db):
            stored, = db.execute("SELECT flags FROM turn_fidelity").fetchone()
            self.assertEqual(json.loads(stored), self.flags)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM turn_usage").fetchone()[0], 0)
        trail = studio.gait_segments.trail_at(self.home / "n2n/gait", ref)
        event = json.loads(trail.splitlines()[-1])
        self.assertEqual(json.loads(event["target"]), dict(action="fidelity", phase="reconciled",
                         evaluation=self.evaluation, fidelity=studio.digest(self.flags)))
        self.assertEqual(event["subject"], self.run_id)
        for secret in ("private-reply", "private-model", "123456789"):
            self.assertNotIn(secret, stored + event["target"])

    def test_missing_optional_checks_remain_unknown_and_cannot_be_replaced(self):
        partial = dict(model_reply_exact=True)
        ref = fidelity.record(self.home, self.run_id, self.evaluation, partial)
        self.assertEqual(self.check(), dict(partial, ids_exact=None, values_exact=None, gateway_ms=None))
        with patch.object(studio.gait, "emit", side_effect=AssertionError("duplicate event")):
            self.assertEqual(fidelity.record(self.home, self.run_id, self.evaluation, partial), ref)
            with self.assertRaises(Refused):
                self.record()
        other, evaluation = self.claim()
        with delivery.library(self.home) as (_, db):
            self.assertIsNone(fidelity.verified(db, self.home, other, evaluation))
            with self.assertRaises(Refused):
                fidelity.verified(db, self.home, self.run_id, evaluation)

    def test_bad_flags_and_non_chat_runs_never_emit(self):
        other, evaluation = self.claim(chat=False)
        with patch.object(studio.gait, "emit", side_effect=AssertionError("unexpected event")):
            for changes in (dict(model_reply_exact=0), dict(ids_exact=1), dict(values_exact="false"),
                            dict(model_reply_exact=True, values_exact=False), dict(gateway_ms=True),
                            dict(gateway_ms=0), dict(gateway_ms=2**53), dict(gateway_ms=3.5)):
                with self.subTest(changes=changes), self.assertRaises(Refused):
                    self.record(**changes)
            for rid, commit in ((other, evaluation), (self.run_id, evaluation),
                                (str(uuid.uuid4()), self.evaluation)):
                with self.subTest(rid=rid), self.assertRaises(Refused):
                    fidelity.record(self.home, rid, commit, self.flags)
        self.assertIsNone(self.check())

    def test_bad_receipt_or_tampered_flags_cannot_be_reported(self):
        ref = self.record()
        with closing(sqlite3.connect(self.library)) as db:
            for flags, receipt in ((self.flags, self.evaluation), (dict(self.flags, ids_exact=False), ref),
                                   (dict(self.flags, ids_exact=1), ref), (dict(self.flags, extra=True), ref)):
                db.execute("UPDATE turn_fidelity SET flags=?,receipt=?", (json.dumps(flags, sort_keys=True), receipt))
                db.commit()
                with self.assertRaises(Refused):
                    self.check()
        with self.assertRaises(Refused):
            self.record()
        with self.assertRaises(Refused):
            reports.execute(self.home, ["reports", "private-case", "v1", "--json"])

    def test_unconfirmed_append_rolls_back_without_trying_again(self):
        with patch.object(studio.gait, "emit", return_value=self.evaluation) as emit:
            with self.assertRaises(Refused):
                self.record()
            emit.assert_called_once()
        self.assertIsNone(self.check())
        with patch.dict(os.environ, N2N_PROTECTED_OPERATIONS="1"), self.assertRaises(Refused):
            self.record()


if __name__ == "__main__":
    unittest.main()
