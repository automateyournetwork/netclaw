"""Deliver committed group identity events to private GAIT and configured mTLS sinks."""
import asyncio
import logging
from http.client import HTTPException

from ..gait import emit_protected
from ..protected_contract import ProtectedError, decode, exact, require, sha256
from ..protected_owner import private_file


def event_record(group, row):
    audience = group.authority.manifest.audience
    event_id = f"{audience['cluster_id']}.{audience['generation']}.{row['seq']}"
    return dict(row, **audience, event_id=event_id, installation_id=audience['cluster_id'])


def drain_overflow(group, home, *, deliver=emit_protected):
    """Spec 209 T032: security-reducing events written to the overflow pages while the ring
    was full go to GAIT first, in their own sequence space."""
    rows = group.pending_overflow(limit=32) if hasattr(group, 'pending_overflow') else []
    for row in rows:
        event = event_record(group, row)
        record = {'operation_id': event['event_id'], 'principal': {'issuer': 'identity-audit', 'subject': row['actor']},
                  'identity_event': event}
        require(deliver('protected_identity', record=record, gait_dir=home / 'n2n/gait'), 'audit_unavailable', 503)
        group.ack_overflow(row['seq'])
    return len(rows)


def drain_gait(group, home, *, deliver=emit_protected):
    cursor = 'group-gait'
    drain_overflow(group, home, deliver=deliver)
    rows = group.pending_events(cursor, limit=32)
    for row in rows:
        event = event_record(group, row)
        principal = {'issuer': 'identity-audit', 'subject': row['actor']}
        record = {'operation_id':event['event_id'], 'principal':principal, 'identity_event':event}
        named = row['event'].startswith('named_') and row['event'] != 'named_person_attested'
        if named:
            seq, digest = row['detail'].split('.')
            seq = int(seq)
            record['named_audit'] = group.named_audit_record(seq, digest)
        receipt = deliver('protected_identity', record=record, gait_dir=home / 'n2n/gait')
        require(receipt, 'audit_unavailable', 503)
        if named:
            group.named_receipt(seq, digest, receipt)
        group.ack_event(cursor, row['seq'])
    return len(rows)


def flush_gait(group, cookie, home):
    require(group.session(cookie)['principal']['roles'] == ['owner'], 'administrator_required', 403)
    count = drain_gait(group, home)
    more = bool(group.pending_events('group-gait', limit=1))
    require(group.session(cookie)['principal']['roles'] == ['owner'], 'administrator_required', 403)
    return {'delivered': count, 'more_pending': more}


def configured_sinks(group, raw):
    """`(cursor, sink)` pairs from a group sink file: one R16 sink or a `sinks` list (spec 209 T036)."""
    from ..audit_forwarders import kind, sinks
    audience = group.authority.manifest.audience
    out = []
    for config in sinks(raw, audience_fields=('cluster_id', 'generation')):
        require(isinstance(config, dict) and config.get('schemaVersion') == 1 and
                all(config.get(k) == value for k, value in audience.items()), 'notification_audience_mismatch', 403)
        if kind(config) == 'mtls-json':
            exact({k: v for k, v in config.items() if k != 'kind'},
                  'schemaVersion cluster_id generation endpoint ca_file certificate_file key_file')
        sink = {k: v for k, v in config.items() if k not in ('cluster_id', 'generation')}
        sink['installation_id'] = audience['cluster_id']
        out.append(('https-' + sha256(config['endpoint']), sink))
    return out


def _send(sink, event):
    from ..audit_forwarders import send
    return send(sink, event)


def forward_batch(group, path, *, send=_send):
    """Forward up to 32 events to each configured sink; each sink keeps its own cursor."""
    raw = decode(private_file(path, 16384))
    total, failure = 0, None
    for cursor, sink in configured_sinks(group, raw):
        try:
            rows = group.pending_events(cursor, limit=32)
            for row in rows:
                require(decode(private_file(path, 16384)) == raw, 'notification_sink_changed', 503)
                if not row['event'].startswith('named_'):
                    require(send(sink, event_record(group, row)), 'notification_unconfirmed', 503)
                group.ack_event(cursor, row['seq'])
                total += 1
        except Exception as exc:  # noqa: BLE001 - re-raised after the other sinks had their turn
            failure = failure or exc
    if failure is not None and not total:
        raise failure
    return total


def oldest_unsent(group, path):
    """The time of the oldest event a configured sink has not confirmed (spec 209 T036)."""
    if not path.exists():
        return None
    oldest = None
    for cursor, _ in configured_sinks(group, decode(private_file(path, 16384))):
        rows = group.pending_events(cursor, limit=1)
        if rows:
            oldest = rows[0]['at_ms'] if oldest is None else min(oldest, rows[0]['at_ms'])
    return oldest


async def forward_pending(group, path):
    while True:
        try:
            count = await asyncio.to_thread(drain_gait, group, path.parent.parent)
            configured = []
            if path.exists():
                configured = [cursor for cursor, _ in configured_sinks(group, decode(private_file(path, 16384)))]
            if hasattr(group, 'retain_sinks'):
                # Spec 209 T032: a sink that is no longer configured stops holding a cursor.
                await asyncio.to_thread(group.retain_sinks, configured)
            if path.exists():
                count = max(count, await asyncio.to_thread(forward_batch, group, path))
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, ProtectedError, HTTPException) as exc:
            logging.getLogger('n2n.identity').warning('Group identity notification pending (%s)', type(exc).__name__)
            count = 0
        await asyncio.sleep(1 if count == 32 else 30)
