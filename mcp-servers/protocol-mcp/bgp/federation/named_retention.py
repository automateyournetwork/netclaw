"""Named-review retention and the audit floor (spec 209 T034, A-11; research-retention.md §5).

Named-review audit pages and GAIT receipts in the identity store are working copies:
the durable record is the GAIT trail, whose segments are pruned only after a verified
export. A page may therefore go once every event in it

* has a GAIT receipt (it was delivered),
* is older than ``days.audit``, and
* is no longer needed by a live review: an approved item still needs its decision
  receipt to be claimed, and a claimed item its claim receipt to record an effect,
  until the plan expires.

The floor advances one whole page (``PAGE`` events) at a time and records the hash of
its last event, so the audit listing still verifies the chain down to the floor.
Terminal or expired review items older than the cutoff are removed too.
"""
from __future__ import annotations

from . import named_reviews as reviews
from .protected_contract import decode, encode

ITEMS = reviews.PREFIX + 'items/'
RECEIPTS = reviews.PREFIX + 'receipts/'
LIVE = frozenset({'approved', 'claimed'})


def prunable_item(row, cutoff_ms):
    from .ha.retention import prunable_review
    return prunable_review(row, cutoff_ms)


def needed_bound(items, head_sequence, now_ms):
    """The highest sequence the floor may reach given the live items."""
    bound = head_sequence
    for row in items:
        if not isinstance(row, dict) or row.get('state') not in LIVE:
            continue
        if row.get('plan', {}).get('expires_ms', 0) <= now_ms:
            continue
        seq = row.get('claim_sequence') if row['state'] == 'claimed' else row.get('decision_sequence')
        if type(seq) is int:
            bound = min(bound, seq - 1)
    return bound


def page_prunable(events, bound, cutoff_ms, receipts):
    """A full page whose events are all at or below `bound`, older than the cutoff and delivered."""
    if len(events) != reviews.PAGE:
        return False
    last = events[-1]
    return (last['sequence'] <= bound and all(e['at_ms'] < cutoff_ms for e in events)
            and all(receipts.get(e['sequence']) for e in events))


# ---- standalone (sqlite) ----------------------------------------------------------------------

def local_sweep(owner, cutoff_ms, limit, now_ms):
    """Remove expired items, then advance the floor. Returns the number of keys removed."""
    with owner.locked() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='named_review_data'").fetchone():
            return 0
        db.execute('BEGIN IMMEDIATE')
        try:
            removed = 0
            items = [(k, decode(v)) for k, v in db.execute(
                'SELECT key, value FROM named_review_data WHERE key >= ? AND key < ?', (ITEMS, ITEMS + '￿'))]
            for key, row in items:
                if removed < limit and prunable_item(row, cutoff_ms):
                    db.execute('DELETE FROM named_review_data WHERE key=?', (key,))
                    removed += 1

            def get(key):
                found = db.execute('SELECT value FROM named_review_data WHERE key=?', (key,)).fetchone()
                return decode(found[0]) if found else None
            head = get(reviews.AUDIT_HEAD) or {'sequence': 0}
            floor = get(reviews.AUDIT_FLOOR) or {'sequence': 0, 'hash': reviews.ZERO}
            bound = needed_bound([row for _, row in items], head['sequence'], now_ms)
            advanced = None
            page = floor['sequence'] // reviews.PAGE
            while removed < limit:
                events = get(reviews.audit_page(page * reviews.PAGE + 1)) or []
                receipts = {e['sequence']: get(RECEIPTS + str(e['sequence'])) for e in events}
                if not page_prunable(events, bound, cutoff_ms, receipts):
                    break
                db.execute('DELETE FROM named_review_data WHERE key=?', (reviews.audit_page(page * reviews.PAGE + 1),))
                for seq in receipts:
                    db.execute('DELETE FROM named_review_data WHERE key=?', (RECEIPTS + str(seq),))
                removed += 1 + len(receipts)
                advanced = {'sequence': events[-1]['sequence'], 'hash': events[-1]['hash']}
                page += 1
            if advanced:
                db.execute('INSERT OR REPLACE INTO named_review_data VALUES(?,?)', (reviews.AUDIT_FLOOR, encode(advanced)))
            db.execute('COMMIT')
            return removed
        except BaseException:
            db.execute('ROLLBACK')
            raise


# ---- HA (etcd) --------------------------------------------------------------------------------

def group_floor(authority, cutoff_ms, limit, now_ms):
    """Advance the group audit floor by whole pages under guarded transactions (leader only)."""
    from .ha.config import DELETE, HAError
    from .ha.retention import _guarded, _leading, _pages
    items = []
    for keys in _pages(authority, ITEMS):
        for start in range(0, len(keys), 28):
            rows = authority.snapshot(keys[start:start + 28])
            items += [value for key, (value, _) in rows.items() if key.startswith(ITEMS)]
    removed = 0
    while removed < limit:
        rows = authority.snapshot([reviews.AUDIT_HEAD, reviews.AUDIT_FLOOR])
        if not _leading(authority, rows):
            raise HAError('not_leader', 409)
        head = rows[reviews.AUDIT_HEAD][0] or {'sequence': 0}
        floor = rows[reviews.AUDIT_FLOOR][0] or {'sequence': 0, 'hash': reviews.ZERO}
        first = floor['sequence'] + 1
        page_key = reviews.audit_page(first)
        receipt_keys = [RECEIPTS + str(seq) for seq in range(first, first + reviews.PAGE)]
        rows = authority.snapshot([reviews.AUDIT_FLOOR, page_key, *receipt_keys])
        events = rows[page_key][0] or []
        receipts = {seq: rows[RECEIPTS + str(seq)][0] for seq in range(first, first + reviews.PAGE)}
        if not page_prunable(events, needed_bound(items, head['sequence'], now_ms), cutoff_ms, receipts):
            return removed
        guard = {key: rows[key] for key in (reviews.AUDIT_FLOOR, page_key, *receipt_keys, 'control', 'leader')}
        writes = [(page_key, DELETE, None), *[(key, DELETE, None) for key in receipt_keys],
                  (reviews.AUDIT_FLOOR, {'sequence': events[-1]['sequence'], 'hash': events[-1]['hash']}, None)]
        if not _guarded(authority, guard, writes):
            return removed
        removed += 1 + len(receipt_keys)
    return removed
