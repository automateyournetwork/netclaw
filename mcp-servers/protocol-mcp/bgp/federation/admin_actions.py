"""HUD administrator screens on the protected Border (spec 210 T029, T030, FR-012).

One operator-bridge method, ``owner.admin``, serves the HUD's admin screens:

* ``account_links``: each account's active provider links and password-fallback state;
* ``identity_audit``: the identity audit trail, filtered by actor, event, outcome and time;
* ``retention_read`` / ``retention_write``: the shared retention policy (``retention.json``);
* ``recovery_status``: break-glass custodians and the open/used state of recovery grants.

Every action requires an identity administrator. A refusal is audited (``admin_refused``),
and a retention change is audited (``retention_write``). Break-glass *actions* (opening a
recovery window, restoring an administrator) are deliberately not reachable here: they stay on
the Border host's CLI (``scripts/protected-owner.py``), because the browser may be the
compromised factor.
"""
import hashlib
import hmac
import json
import time

from .protected_contract import ProtectedError, exact, require
from . import retention

ACTIONS = ('account_links', 'identity_audit', 'retention_read', 'retention_write', 'recovery_status')
REFUSED_SUFFIXES = ('_refused', '_denied', '_suspended')
RECOVERY_MS = 5 * 60_000
MAX_SCAN_PAGES = 100   # at most 10,000 identity events per request
PAGE = 100


def outcome(event):
    return 'refused' if event.endswith(REFUSED_SUFFIXES) else 'ok'


def _timestamp(value, name):
    require(value is None or (type(value) is int and 0 <= value <= 2**53), 'invalid_admin_request')
    return value


def _scan(local, cookie, after=0):
    """Yield identity events in sequence order, bounded."""
    for _ in range(MAX_SCAN_PAGES):
        rows = local.events(cookie, after, PAGE)
        if not rows:
            return
        yield from rows
        after = rows[-1]['seq']
        if len(rows) < PAGE:
            return


def identity_audit(local, cookie, request):
    allowed = {'action', 'actor', 'event', 'outcome', 'since', 'until', 'after', 'limit'}
    require(set(request) <= allowed, 'invalid_admin_request')
    actor, event, want = request.get('actor'), request.get('event'), request.get('outcome')
    require(actor is None or isinstance(actor, str) and 0 < len(actor) <= 200, 'invalid_admin_request')
    require(event is None or isinstance(event, str) and 0 < len(event) <= 64, 'invalid_admin_request')
    require(want in (None, 'ok', 'refused'), 'invalid_admin_request')
    since, until = _timestamp(request.get('since'), 'since'), _timestamp(request.get('until'), 'until')
    after, limit = request.get('after', 0), request.get('limit', 50)
    require(type(after) is int and after >= 0 and type(limit) is int and 1 <= limit <= 100, 'invalid_admin_request')
    matched, last = [], after
    for row in _scan(local, cookie, after):
        last = row['seq']
        if ((actor is None or row['actor'] == actor) and (event is None or event in row['event'])
                and (want is None or outcome(row['event']) == want)
                and (since is None or row['at_ms'] >= since) and (until is None or row['at_ms'] <= until)):
            matched.append({'seq': row['seq'], 'at_ms': row['at_ms'], 'event': row['event'], 'actor': row['actor'],
                            'target': row['target'], 'detail': row['detail'], 'outcome': outcome(row['event'])})
            if len(matched) >= limit:
                break
    return {'events': matched, 'next_after': last if len(matched) >= limit else None}


def recovery_status(local, cookie, now_ms):
    counts = local.custodian_counts(cookie)
    granted = restored = None
    for row in _scan(local, cookie):
        if row['event'] == 'recovery_granted':
            granted = row['at_ms']
        elif row['event'] == 'administrator_restored':
            restored = row['at_ms']
    window_open = granted is not None and now_ms < granted + RECOVERY_MS and (restored is None or restored < granted)
    return {'custodians': counts['custodians'], 'armed_custodians': counts['armed'], 'window_open': window_open,
            'last_grant_at_ms': granted, 'last_restore_at_ms': restored,
            'actions': 'host_cli_only'}


async def handle(service, params, *, to_thread, now_ms=None):
    require(service.role == 'border' and not getattr(service, 'open_lab', False) and service.owner is not None,
            'method_refused', 404)
    exact(params, 'cookie csrf_token request')
    cookie, csrf, request = params['cookie'], params['csrf_token'], params['request']
    state = await to_thread(service.owner.session, cookie)
    require(isinstance(csrf, str) and csrf.isascii() and hmac.compare_digest(csrf, state['csrf_token']), 'csrf_refused', 403)
    require(isinstance(request, dict) and request.get('action') in ACTIONS, 'invalid_admin_request')
    local, action = service.owner.local, request['action']
    await to_thread(local.admin_gate, cookie, action)
    if action == 'account_links':
        exact(request, 'action')
        return await to_thread(local.account_links, cookie)
    if action == 'identity_audit':
        return await to_thread(identity_audit, local, cookie, request)
    if action == 'recovery_status':
        exact(request, 'action')
        return await to_thread(recovery_status, local, cookie, now_ms() if now_ms else int(time.time() * 1000))
    sweeper = getattr(service, 'retention', None)
    require(sweeper is not None, 'retention_unavailable', 503)
    if action == 'retention_read':
        exact(request, 'action')
        return await to_thread(sweeper.report)
    exact(request, 'action policy')
    # An HA group keeps one retention.json per Border; one browser write must not split the group.
    require(not getattr(service, 'manifest', None), 'retention_write_group_unsupported', 409)
    policy = request['policy']
    require(isinstance(policy, dict), 'invalid_admin_request')
    try:
        await to_thread(retention.write, sweeper.state_dir, policy)
    except retention.RetentionConfigInvalid as error:
        raise ProtectedError('retention_config_invalid', 400) from error
    digest = hashlib.sha256(json.dumps(policy, sort_keys=True).encode()).hexdigest()
    await to_thread(local.admin_record, cookie, 'retention_write', digest)
    return {'updated': True, 'policy_digest': digest}
