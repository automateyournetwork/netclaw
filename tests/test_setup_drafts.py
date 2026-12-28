"""Spec 315 T014: the saved-draft store (data-model.md, Draft)."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/lib'))
sys.path.insert(0, str(ROOT / 'tests'))
from setup_drafts import DraftStore, plan_hash
from setup_schema import Invalid, canonical
from setup_state import Conflict
from test_setup_plan import sample_plan


class DraftTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir='/tmp'); self.addCleanup(self.temp.cleanup)
        self.state = Path(self.temp.name).resolve() / 'state'
        self.store = DraftStore(self.state)
        self.plan = sample_plan(self.temp.name)

    def test_ref_hash_origin_and_reviewed_fields(self):
        meta = self.store.save(self.plan, origin='assistant')
        self.assertRegex(meta['ref'], r'^draft-[0-9a-f]{32}$')
        self.assertEqual(meta['planHash'], hashlib.sha256(canonical(self.plan)).hexdigest())
        self.assertEqual(meta['planHash'], plan_hash(self.plan))
        self.assertEqual(meta['origin'], 'assistant')
        self.assertIsNone(meta['reviewedRunId'])
        self.assertRegex(meta['createdAt'], r'^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d+Z$')
        plan, loaded = self.store.load(meta['ref'])
        self.assertEqual(plan, self.plan); self.assertEqual(loaded, meta)
        on_disk = json.loads((self.state / 'drafts' / (meta['ref'] + '.meta.json')).read_text())
        self.assertEqual(on_disk, meta)
        reviewed = self.store.mark_reviewed(meta['ref'], 'run-' + 'a' * 32)
        self.assertEqual(reviewed['reviewedRunId'], 'run-' + 'a' * 32)
        self.assertEqual(self.store.meta(meta['ref'])['reviewedRunId'], 'run-' + 'a' * 32)
        with self.assertRaises(Invalid):
            self.store.save(self.plan, origin='editor')
        with self.assertRaises(Invalid):
            self.store.mark_reviewed(meta['ref'], '../escape')

    def test_private_modes(self):
        meta = self.store.save(self.plan)
        drafts = self.state / 'drafts'
        self.assertEqual(stat.S_IMODE(drafts.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(self.state.stat().st_mode), 0o700)
        for name in (meta['ref'] + '.json', meta['ref'] + '.meta.json'):
            self.assertEqual(stat.S_IMODE((drafts / name).stat().st_mode), 0o600)
        drafts.chmod(0o755)
        with self.assertRaises(Conflict):
            self.store.load(meta['ref'])

    def test_size_limit_and_literal_credentials_refused_before_writing(self):
        big = dict(self.plan, assumptions=['x' * (1024 * 1024)])
        with self.assertRaises(Invalid) as size:
            self.store.save(big)
        self.assertEqual(size.exception.code, 'size_limit')
        leaky = json.loads(json.dumps(self.plan))
        leaky['assumptions'] = ['key sk-ant-' + 'A' * 24]
        with self.assertRaises(Invalid) as literal:
            self.store.save(leaky)
        self.assertEqual(literal.exception.code, 'literal_credential_refused')
        self.assertFalse((self.state / 'drafts').exists())

    def test_modified_draft_is_stale(self):
        meta = self.store.save(self.plan)
        body = self.state / 'drafts' / (meta['ref'] + '.json')
        changed = json.loads(body.read_text()); changed['shape'] = 'risk'
        body.write_text(json.dumps(changed))
        with self.assertRaises(Conflict) as stale:
            self.store.load(meta['ref'])
        self.assertEqual(stale.exception.code, 'stale_plan')
        body.write_text('{not json')
        with self.assertRaises(Conflict):
            self.store.load(meta['ref'])
        other = self.store.save(self.plan)
        m = self.state / 'drafts' / (other['ref'] + '.meta.json')
        record = json.loads(m.read_text()); record['planHash'] = '0' * 64; m.write_text(json.dumps(record))
        with self.assertRaises(Conflict):
            self.store.load(other['ref'])

    def test_bad_refs_never_reach_the_filesystem(self):
        for ref in ('../../etc/passwd', 'draft-XYZ', 'draft-' + 'a' * 31, '', None):
            with self.subTest(ref=ref), self.assertRaises(Invalid):
                self.store.load(ref)
        with self.assertRaises(Invalid) as missing:
            self.store.load('draft-' + 'b' * 32)
        self.assertEqual(missing.exception.code, 'draft_not_found')

    def test_cap_prunes_unreviewed_oldest_first_and_keeps_the_new_draft(self):
        store = DraftStore(self.state, limit=4)
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        refs = [store.save(self.plan, now=start + timedelta(minutes=i))['ref'] for i in range(4)]
        store.mark_reviewed(refs[0], 'run-old')
        store.mark_reviewed(refs[1], 'run-older')
        newest = store.save(self.plan, now=start + timedelta(minutes=10))['ref']
        kept = [r['ref'] for r in store.list()]
        self.assertEqual(kept, [refs[0], refs[1], refs[3], newest])  # refs[2]: oldest unreviewed
        for ref in (refs[3], newest):
            store.mark_reviewed(ref, 'run-x')
        later = store.save(self.plan, now=start + timedelta(minutes=20))['ref']
        kept = [r['ref'] for r in store.list()]
        # Every older draft is reviewed: the oldest reviewed goes, the new draft stays.
        self.assertEqual(kept, [refs[1], refs[3], newest, later])
        self.assertEqual(DraftStore(self.state).limit, 128)

    def test_list_ignores_foreign_files(self):
        meta = self.store.save(self.plan)
        (self.state / 'drafts' / 'notes.meta.json').write_text('{}')
        (self.state / 'drafts' / ('draft-' + 'c' * 32 + '.meta.json')).write_text('{"ref":"other"}')
        self.assertEqual([r['ref'] for r in self.store.list()], [meta['ref']])


if __name__ == '__main__':
    unittest.main()
