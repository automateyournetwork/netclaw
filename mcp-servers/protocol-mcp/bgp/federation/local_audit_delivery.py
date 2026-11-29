"""Drain a bounded batch of pending local identity events into the installed GAIT trail."""
from .gait import emit_protected
from .local_accounts import digest
from .protected_contract import require


def flush(authority, cookie, home, *, deliver=emit_protected):
    sent = 0
    with authority.locked() as db:
        actor = authority._active(db,digest(cookie))['principal']
        require(authority.local.enabled(db) and actor['roles'] == ['owner'], 'administrator_required',403)
        rows = db.execute('SELECT * FROM identity_event WHERE delivered=0 ORDER BY seq LIMIT 100').fetchall()
        for row in rows:
            # A receiver can deduplicate the stable installation/sequence pair
            # if a process stops after delivery but before the local receipt.
            event_id = f"{authority.installation_id}.{row['seq']}"
            record = {'operation_id':event_id,'principal':actor,'identity_event':dict(row)}
            receipt = deliver('protected_identity', record=record, gait_dir=home/'n2n/gait')
            require(receipt, 'audit_unavailable',503)
            db.execute('UPDATE identity_event SET delivered=1 WHERE seq=?',(row['seq'],))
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


def forward_batch(authority, *, send=send_notification):
    """Copy under the authority lock, perform I/O outside it and acknowledge by CAS."""
    from .protected_contract import decode, sha256
    from .protected_owner import private_file
    path = authority.directory / 'identity-notifications.json'
    config = decode(private_file(path,16384))
    config_hash = sha256(config)
    sent = 0
    for _ in range(32):
        with authority.locked() as db:
            authority._meta(db)
            if not authority.local.enabled(db):
                return sent
            cursor = db.execute('SELECT seq FROM identity_forward_cursor WHERE sink=?',(config_hash,)).fetchone()
            seq = cursor[0] if cursor else 0
            row = db.execute('SELECT seq,at_ms,event,actor,target,detail FROM identity_event WHERE seq>? ORDER BY seq LIMIT 1',(seq,)).fetchone()
            if not row:
                return sent
            event = {'event_id':f"{authority.installation_id}.{row['seq']}",'installation_id':authority.installation_id,**dict(row)}
        require(sha256(decode(private_file(path,16384))) == config_hash,'notification_sink_changed')
        require(send(config,event),'notification_unconfirmed',503)
        with authority.locked() as db:
            authority._meta(db)
            db.execute('INSERT INTO identity_forward_cursor VALUES(?,?) ON CONFLICT(sink) DO UPDATE SET seq=max(seq,excluded.seq)',
                       (config_hash,row['seq']))
        sent += 1
    return sent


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
