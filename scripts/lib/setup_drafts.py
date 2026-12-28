"""Spec 315: saved Claw Plan drafts (data-model.md, Draft).

A draft is a plan the user (or the setup assistant) saved without applying.
Saving authorizes nothing: applying still needs the terminal or native review
for the exact plan hash. Drafts live under `<state root>/drafts/` as
`<ref>.json` (canonical plan) and `<ref>.meta.json`, 0600 in a 0700 directory.
"""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import re
import secrets

from setup_schema import Invalid, canonical, loads
from setup_state import Conflict, directory, guarded_read, guarded_write, revision
from setup_plan import contains_literal

LIMIT = 128
MAX_BYTES = 1024 * 1024
ORIGINS = ('terminal', 'assistant', 'amend')
REF = re.compile(r'draft-[0-9a-f]{32}')


def plan_hash(plan):
    return hashlib.sha256(canonical(plan)).hexdigest()


class DraftStore:
    def __init__(self, state_root=None, *, limit=LIMIT):
        if state_root is None:
            from setup_engine import default_state_root
            state_root = default_state_root()
        self.root = Path(state_root) / 'drafts'
        self.limit = limit

    def _dir(self, create=False):
        return directory(self.root, create=create, private=True)

    def _paths(self, ref):
        if not isinstance(ref, str) or not REF.fullmatch(ref):
            raise Invalid('draft_ref_invalid')
        return self.root / (ref + '.json'), self.root / (ref + '.meta.json')

    def save(self, plan, *, origin='terminal', now=None):
        if origin not in ORIGINS:
            raise Invalid('draft_origin_invalid')
        if contains_literal(plan):
            raise Invalid('literal_credential_refused')
        data = canonical(plan)
        if len(data) > MAX_BYTES:
            raise Invalid('size_limit')
        with self._dir(create=True):
            pass
        ref = 'draft-' + secrets.token_hex(16)
        body, meta = self._paths(ref)
        created = (now or datetime.now(timezone.utc)).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
        record = {'ref': ref, 'planHash': hashlib.sha256(data).hexdigest(), 'origin': origin,
                  'createdAt': created, 'reviewedRunId': None}
        guarded_write(body, data + b'\n', expected=None)
        guarded_write(meta, canonical(record) + b'\n', expected=None)
        self.prune(keep=ref)
        return record

    def meta(self, ref):
        _, meta = self._paths(ref)
        try:
            with self._dir():  # refuses a drafts directory others can read
                pass
            record = loads(guarded_read(meta, 16384, private=True), 16384)
        except FileNotFoundError:
            raise Invalid('draft_not_found') from None
        if not isinstance(record, dict) or record.get('ref') != ref:
            raise Conflict('stale_plan')
        return record

    def load(self, ref):
        """Return (plan, meta). Any change to the saved plan is `stale_plan`."""
        body, _ = self._paths(ref)
        record = self.meta(ref)
        try:
            plan = loads(guarded_read(body, MAX_BYTES + 1, private=True), MAX_BYTES + 1)
        except FileNotFoundError:
            raise Invalid('draft_not_found') from None
        except Invalid:
            raise Conflict('stale_plan') from None
        if plan_hash(plan) != record.get('planHash'):
            raise Conflict('stale_plan')
        return plan, record

    def list(self):
        try:
            with self._dir() as fd:
                names = os.listdir(fd)
        except FileNotFoundError:
            return []
        records = []
        for name in names:
            if name.endswith('.meta.json') and REF.fullmatch(name[:-len('.meta.json')]):
                try:
                    records.append(self.meta(name[:-len('.meta.json')]))
                except (Invalid, OSError):
                    continue
        return sorted(records, key=lambda r: (str(r.get('createdAt')), r['ref']))

    def mark_reviewed(self, ref, run_id):
        if not isinstance(run_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,79}', run_id):
            raise Invalid('invalid_run_id')
        _, meta = self._paths(ref)
        before = revision(meta)
        record = self.meta(ref)
        record['reviewedRunId'] = run_id
        guarded_write(meta, canonical(record) + b'\n', expected=before)
        return record

    def delete(self, ref):
        body, meta = self._paths(ref)
        with self._dir() as fd:
            for path in (meta, body):
                try:
                    os.unlink(path.name, dir_fd=fd)
                except FileNotFoundError:
                    pass

    def prune(self, keep=None):
        """Keep at most `limit` drafts; unreviewed oldest go first, then reviewed oldest.

        `keep` (the draft just saved) is never pruned.
        """
        records = self.list()
        excess = len(records) - self.limit
        if excess <= 0:
            return []
        order = [r for r in records if r.get('reviewedRunId') is None and r['ref'] != keep] + \
                [r for r in records if r.get('reviewedRunId') is not None and r['ref'] != keep]
        removed = [r['ref'] for r in order[:excess]]
        for ref in removed:
            self.delete(ref)
        return removed
