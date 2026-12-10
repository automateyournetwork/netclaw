"""HA group retention compaction (spec 209 T030, A-09; research-retention.md §3).

Only the elected leader sweeps. Every removal is a direct etcd transaction that
compares the mod_revision of each key it deletes, plus `control` and `leader`, so a
change of leadership or a concurrent write to any of those keys cancels it. It does
not go through ``Authority.mutate``: that writes a decision record per call, and
compaction must not itself become a growth source.

This module owns:

* named-review items that are terminal (or expired) with ``plan.expires_ms`` older
  than ``days.audit``. The named audit chain, receipts and pages are separate and
  are pruned only below the audit floor (T034);
* inactive SSO links whose account is gone or disabled, which also frees the
  policy's link allocation.

Team knowledge expiry (D-4) is added by T038, and the audit ring by T032. The
named audit floor and GAIT segment export/prune (T034) run in the audit sweep.
"""
from __future__ import annotations

from .config import DELETE, HAError, check

REVIEW_ITEMS = 'identity/reviews/items/'
SSO_LINKS = 'identity/sso-links/'
POLICY = 'identity/policy'
TERMINAL = frozenset({'rejected', 'refused', 'verified_success', 'verified_failure', 'unknown'})
EXPIRABLE = frozenset({'pending', 'approved'})
REVIEW_BATCH = 15   # 15 deletes + control + leader compares (<= 30 snapshot slots)
LINK_BATCH = 10     # 10 links + policy (+ accounts read) within 12 snapshot slots
PAGE = 128


def prunable_review(row, cutoff_ms):
    """A review item may go once it can never change again and is older than the cutoff."""
    if not isinstance(row, dict) or not isinstance(row.get('plan'), dict):
        return False
    expires = row['plan'].get('expires_ms')
    if type(expires) is not int or expires >= cutoff_ms:
        return False
    # pending/approved past plan expiry are expired: no decision or effect can start.
    return row.get('state') in TERMINAL or row.get('state') in EXPIRABLE


def _leading(authority, rows):
    leader, _ = rows['leader']
    control, _ = rows['control']
    return (authority.leader is not None and leader == authority.leader and isinstance(control, dict)
            and control.get('active') and control['nodes'].get(authority.node_id, {}).get('state') == 'active')


def _guarded(authority, rows, writes):
    """Commit `writes` only if nothing read in `rows` (including control and leader) changed."""
    compares = [(key, 'revision', revision) for key, (_, revision) in rows.items()]
    committed, _ = authority.store.txn(compares, writes)
    return committed


def _pages(authority, prefix):
    after = None
    while True:
        page = authority.store.range_keys(prefix, after=after, limit=PAGE)
        keys = [key for key, _ in page['keys']]
        if keys:
            yield keys
            after = keys[-1]
        if not page['more'] or not keys:
            return


def compact_reviews(authority, cutoff_ms, limit):
    """Remove up to `limit` prunable named-review items. Returns the number removed."""
    removed = 0
    for keys in _pages(authority, REVIEW_ITEMS):
        for start in range(0, len(keys), REVIEW_BATCH):
            if removed >= limit:
                return removed
            chunk = keys[start:start + REVIEW_BATCH]
            rows = authority.snapshot(chunk)
            if not _leading(authority, rows):
                raise HAError('not_leader', 409)
            doomed = [key for key in chunk if prunable_review(rows[key][0], cutoff_ms)]
            if not doomed:
                continue
            guard = {key: rows[key] for key in (*doomed, 'control', 'leader')}
            if _guarded(authority, guard, [(key, DELETE, None) for key in doomed]):
                removed += len(doomed)
    return removed


def prune_sso_links(authority, limit):
    """Remove inactive SSO links whose account no longer exists or is disabled."""
    removed = 0
    for keys in _pages(authority, SSO_LINKS):
        for start in range(0, len(keys), LINK_BATCH):
            if removed >= limit:
                return removed
            chunk = keys[start:start + LINK_BATCH]
            rows = authority.snapshot([*chunk, POLICY])
            if not _leading(authority, rows):
                raise HAError('not_leader', 409)
            candidates = [key for key in chunk if isinstance(rows[key][0], dict) and not rows[key][0].get('active')]
            if not candidates:
                continue
            # At most 11 accounts per pass (snapshot slots); the rest are seen next pass.
            accounts = sorted({rows[key][0].get('account') for key in candidates} - {None})[:11]
            candidates = [key for key in candidates if rows[key][0].get('account') in (None, *accounts)]
            owners = authority.snapshot(accounts) if accounts else {}
            doomed = []
            for key in candidates:
                account = owners.get(rows[key][0].get('account'), (None, 0))[0]
                if account is None or account.get('disabled'):
                    doomed.append(key)
            if not doomed:
                continue
            policy, _ = rows[POLICY]
            check(isinstance(policy, dict), 'identity_unavailable', 503)
            count = policy.get('sso_bindings', 0)
            guard = {key: rows[key] for key in (*doomed, POLICY, 'control', 'leader')}
            for account_key in {rows[key][0].get('account') for key in doomed} & set(owners):
                guard[account_key] = owners[account_key]
            writes = [(key, DELETE, None) for key in doomed]
            writes.append((POLICY, dict(policy, sso_bindings=max(0, count - len(doomed))), None))
            if _guarded(authority, guard, writes):
                removed += len(doomed)
    return removed


STATUS = 'identity/retention/status'


def publish_status(authority, report, now_ms):
    """Publish the leader's retention summary and policy digest for every node (spec 209 T034)."""
    rows = authority.snapshot([STATUS])
    if not _leading(authority, rows):
        raise HAError('not_leader', 409)
    value = {'schemaVersion': 1, 'node_id': authority.node_id, 'at_ms': now_ms,
             'policy_digest': report.get('policy_digest'), 'alarms': sorted(report.get('alarms', []))[:32],
             'watermark': report.get('watermark')}
    return 1 if _guarded(authority, {key: rows[key] for key in (STATUS, 'control', 'leader')},
                         [(STATUS, value, None)]) else 0


def group_sweeps(authority, *, gait_dir=None, state_dir=None, clock_ms=None, alarms=None, group=None):
    """The per-store sweeps and housekeeping the HA sweeper registers (leader only)."""
    import time
    from ..named_retention import group_floor
    now = clock_ms or (lambda: int(time.time() * 1000))

    def audit(cutoff, policy, limit):
        removed = compact_reviews(authority, cutoff, limit)
        if gait_dir is not None and state_dir is not None and (gait_dir / '.git').is_dir():
            from ..gait_segments import audit_sweep
            try:
                audit_sweep(gait_dir, state_dir, policy, cutoff)
            except Exception:  # noqa: BLE001 - the floor still advances; the failure is an alarm
                if alarms is not None:
                    alarms().add('audit_export_stalled')
        return removed + group_floor(authority, cutoff, max(0, limit - removed), now())
    sweeps = {'audit': audit}
    if group is not None:
        from ..team_knowledge import expire_group   # spec 209 T038, D-4
        sweeps['knowledge'] = lambda cutoff, _policy, limit: expire_group(group, cutoff, limit)
    return (sweeps, {'sso_links': lambda _now, limit: prune_sso_links(authority, limit)})
