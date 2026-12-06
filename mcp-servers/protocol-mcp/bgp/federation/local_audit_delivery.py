"""Drain a bounded batch of pending local identity events into the installed GAIT trail."""
import re
from . import named_reviews
from .gait import emit_protected
from .local_accounts import digest
from .protected_contract import decode, encode, require


def flush(authority, cookie, home, *, deliver=emit_protected):
    require(isinstance(cookie,str), 'administrator_required',403)
    return _flush(authority, cookie, home, deliver)


def drain_named(authority):
    """Confirm queued R17 decision events before issuing a machine effect permit."""
    return _flush(authority, None, authority.directory.parent, emit_protected)


def drain_all(authority, *, deliver=emit_protected, batches=50):
    """Spec 209 OPT-13: every pending identity event reaches the GAIT trail, not only
    named ones, so the audit sweep has delivered rows to prune. Bounded per call."""
    total = 0
    for _ in range(batches):
        sent = _flush(authority, None, authority.directory.parent, deliver, everything=True)['delivered']
        total += sent
        if sent < 100:
            break
    return total


def _named(event):
    return event.startswith('named_') and event != 'named_person_attested'


def _flush(authority, cookie, home, deliver, *, everything=False):
    from .identity_retention import ensure_schema
    sent = 0
    with authority.locked() as db:
        ensure_schema(db, authority.now())
        if cookie is None and everything:
            rows = db.execute('SELECT * FROM identity_event WHERE delivered=0 ORDER BY seq LIMIT 100').fetchall()
        elif cookie is None:
            rows = db.execute("SELECT * FROM identity_event WHERE delivered=0 AND event GLOB 'named_*' "
                              "AND event != 'named_person_attested' ORDER BY seq LIMIT 100").fetchall()
        else:
            actor = authority._active(db,digest(cookie))['principal']
            require(authority.local.enabled(db) and actor['roles'] == ['owner'], 'administrator_required',403)
            rows = db.execute('SELECT * FROM identity_event WHERE delivered=0 ORDER BY seq LIMIT 100').fetchall()
        for row in rows:
            # A receiver can deduplicate the stable installation/sequence pair
            # if a process stops after delivery but before the local receipt.
            event_id = f"{authority.installation_id}.{row['seq']}"
            principal = actor if cookie is not None else {'issuer':'standalone-identity-audit','subject':row['actor']}
            record = {'operation_id':event_id,'principal':principal,
                      'identity_event':{k: row[k] for k in row.keys() if k != 'delivered_ms'}}  # noqa: SIM118 - sqlite3.Row iterates values
            named = _named(row['event'])
            if named:
                seq, event_hash = row['detail'].split('.')
                seq = int(seq)
                page = db.execute('SELECT value FROM named_review_data WHERE key=?',
                                  (named_reviews.audit_page(seq),)).fetchone()
                require(page, 'named_audit_corrupt',503)
                event = decode(page[0])[(seq - 1) % named_reviews.PAGE]
                named_reviews.verify_event(event)
                require(event['sequence'] == seq and event['hash'] == event_hash, 'named_audit_corrupt',503)
                record['named_audit'] = event
            receipt = deliver('protected_identity', record=record, gait_dir=home/'n2n/gait')
            require(receipt, 'audit_unavailable',503)
            if named:
                require(isinstance(receipt, str) and re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}', receipt),
                        'invalid_gait_receipt',503)
                db.execute('INSERT OR IGNORE INTO named_review_data VALUES(?,?)',
                           (named_reviews.PREFIX + 'receipts/' + str(seq), encode({'hash':event_hash, 'commit':receipt})))
            db.execute('UPDATE identity_event SET delivered=1, delivered_ms=? WHERE seq=?',(authority.now(),row['seq']))
            sent += 1
        pending = db.execute('SELECT count(*) FROM identity_event WHERE delivered=0').fetchone()[0]
    return {'delivered':sent,'pending':pending}


def send_notification(config, event):
    """One mTLS delivery. A receiver must durably deduplicate by event_id."""
    import http.client
    import ssl
    from pathlib import Path
    from urllib.parse import urlsplit
    from .protected_contract import decode, encode, exact
    from .protected_owner import private_file

    exact(config, 'schemaVersion installation_id endpoint ca_file certificate_file key_file')
    url = urlsplit(config['endpoint'])
    require(config['schemaVersion'] == 1 and config['installation_id'] == event['installation_id']
            and url.scheme == 'https' and url.hostname and not url.username and not url.password
            and not url.fragment and not url.query and url.path.startswith('/'), 'invalid_notification_sink')
    for field in ('ca_file','certificate_file','key_file'):
        require(Path(config[field]).is_absolute(),'invalid_notification_sink')
        private_file(config[field], 128 * 1024)
    context = ssl.create_default_context(cafile=config['ca_file'])
    context.load_cert_chain(config['certificate_file'],config['key_file'])
    connection = http.client.HTTPSConnection(url.hostname,url.port or 443,context=context,timeout=3)
    try:
        connection.request('POST',url.path,body=encode(event),headers={
            'Content-Type':'application/json','Idempotency-Key':event['event_id']})
        response = connection.getresponse()
        require(response.status in (200,201), 'notification_unconfirmed',503)
        return decode(response.read(2049),2048) == {'accepted':event['event_id']}
    finally:
        connection.close()


def sink_key(config):
    """Spec 209 T028: a sink's cursor is keyed by its endpoint, so rotating its client
    certificate or CA never re-sends the history."""
    from .protected_contract import sha256
    # The sender validates the full config; an endpoint-less config still gets a stable key.
    return sha256({'endpoint': config.get('endpoint') if isinstance(config, dict) else None})


def current_sink(authority):
    """The configured sinks' cursor keys (a tuple), or None when no sink is configured. An
    unreadable or invalid sink file yields a key that has no cursor, so the audit sweep keeps
    everything (spec 209 T028, T036)."""
    from .audit_forwarders import sinks
    from .protected_contract import ProtectedError, decode
    from .protected_owner import private_file
    path = authority.directory / 'identity-notifications.json'
    if not path.exists() and not path.is_symlink():
        return None
    try:
        return tuple(sink_key(config) for config in sinks(decode(private_file(path, 16384))))
    except (ProtectedError, OSError, ValueError, KeyError, TypeError):
        return ('unreadable-sink',)


def _adopt_cursors(db, keys, legacy):
    """Carry a pre-209 whole-config cursor over to the endpoint key of a single sink, and
    drop cursors of sinks that are no longer configured."""
    if len(keys) == 1:
        row = db.execute('SELECT seq FROM identity_forward_cursor WHERE sink=?', (keys[0],)).fetchone()
        old = db.execute('SELECT seq FROM identity_forward_cursor WHERE sink=?', (legacy,)).fetchone()
        if row is None and old is not None:
            db.execute('INSERT INTO identity_forward_cursor VALUES(?,?)', (keys[0], old[0]))
    marks = ','.join('?' * len(keys))
    db.execute(f'DELETE FROM identity_forward_cursor WHERE sink NOT IN ({marks})', tuple(keys))


def _default_send(config, event):
    from .audit_forwarders import send
    return send(config, event)


def forward_batch(authority, *, send=_default_send):
    """Copy under the authority lock, perform I/O outside it and acknowledge by CAS.
    Every configured sink advances its own cursor; one failing sink does not hold the others."""
    from .audit_forwarders import sinks
    from .protected_contract import decode, sha256
    from .protected_owner import private_file
    path = authority.directory / 'identity-notifications.json'
    raw = decode(private_file(path,16384))
    configured = sinks(raw)
    config_hash = sha256(raw)
    keys = [sink_key(config) for config in configured]
    with authority.locked() as db:
        authority._meta(db)
        _adopt_cursors(db, keys, config_hash)
    sent, failure = 0, None
    for config, key in zip(configured, keys):
        try:
            sent += _forward_sink(authority, path, config_hash, config, key, send)
        except Exception as exc:  # noqa: BLE001 - re-raised after the other sinks had their turn
            failure = failure or exc
    if failure is not None and not sent:
        raise failure
    return sent


def _forward_sink(authority, path, config_hash, config, key, send):
    from .protected_contract import decode, sha256
    from .protected_owner import private_file
    sent = 0
    for _ in range(32):
        with authority.locked() as db:
            authority._meta(db)
            if not authority.local.enabled(db):
                return sent
            cursor = db.execute('SELECT seq FROM identity_forward_cursor WHERE sink=?',(key,)).fetchone()
            seq = cursor[0] if cursor else 0
            row = db.execute('SELECT seq,at_ms,event,actor,target,detail FROM identity_event WHERE seq>? ORDER BY seq LIMIT 1',(seq,)).fetchone()
            if not row:
                return sent
            event = {'event_id':f"{authority.installation_id}.{row['seq']}",'installation_id':authority.installation_id,**dict(row)}
        require(sha256(decode(private_file(path,16384))) == config_hash,'notification_sink_changed')
        if not event['event'].startswith('named_'):
            require(send(config,event),'notification_unconfirmed',503)
        with authority.locked() as db:
            authority._meta(db)
            db.execute('INSERT INTO identity_forward_cursor VALUES(?,?) ON CONFLICT(sink) DO UPDATE SET seq=max(seq,excluded.seq)',
                       (key,row['seq']))
        sent += 1
    return sent


def oldest_unsent(authority, keys):
    """The time of the oldest event some configured sink has not confirmed (spec 209 T036)."""
    with authority.locked() as db:
        oldest = None
        for key in keys:
            row = db.execute('SELECT seq FROM identity_forward_cursor WHERE sink=?', (key,)).fetchone()
            found = db.execute('SELECT min(at_ms) FROM identity_event WHERE seq>?', (row[0] if row else 0,)).fetchone()[0]
            if found is not None:
                oldest = found if oldest is None else min(oldest, found)
        return oldest


async def forward_pending(authority):
    import asyncio
    import logging
    import sqlite3
    from http.client import HTTPException
    while True:
        try:
            count = await asyncio.to_thread(forward_batch,authority)
        except (OSError, ValueError, TypeError, KeyError, RuntimeError, sqlite3.Error, HTTPException) as exc:
            logging.getLogger('n2n.identity').warning('Identity notification delivery pending (%s)',type(exc).__name__)
            count = 0
        await asyncio.sleep(1 if count == 32 else 30)
