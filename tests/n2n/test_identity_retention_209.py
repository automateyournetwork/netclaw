"""Spec 209 T011, T028, T029 / A-01, OPT-10, OPT-13, BDR-12, BDR-18: the standalone identity database.

Part 2 (the second half, T028/T029): every event is drained to GAIT; ended sessions and used
tickets go after 24 h; audit rows go only when delivered, exported at or below the verified
watermark, past `days.audit`, confirmed by the notification sink, and never the highest
sequence, so no number is reused.

Part 1 (this file's first half): the database is opened without reading its
content and with no size cap; unsafe files are refused; refused logins are
coalesced; scrypt never runs under the identity lock or before authorization;
and a session check writes at most once a minute.
"""
import json
import logging
import os
import secrets
import sqlite3
import uuid
from contextlib import contextmanager

import pytest
from bgp.federation import identity_retention as ir
from bgp.federation import local_accounts, protected_owner, retention
from bgp.federation import local_audit_delivery as lad
from bgp.federation.protected_contract import ProtectedError, sha256
from bgp.federation.protected_owner import OwnerAuthority, private_database, write_private

PASS = 'retention fixture password'
OTHER = 'second retention fixture password'


class Clock:
    def __init__(self):
        self.ms = 1_800_000_000_000

    def __call__(self):
        return self.ms


@pytest.fixture
def owner(tmp_path):
    clock = Clock()
    authority = OwnerAuthority(tmp_path / 'state', str(uuid.uuid4()), clock_ms=clock)
    authority.clock = clock
    authority.local.bootstrap('owner', 'Owner', PASS)
    return authority


def rows(authority, sql, *args):
    with sqlite3.connect(authority.db_path) as db:
        return db.execute(sql, args).fetchall()


# ---- safe open -----------------------------------------------------------------

def test_session_reads_no_database_content(owner, monkeypatch):
    cookie = owner.local.authenticate('owner', PASS)['cookie']

    def boom(*_a, **_k):
        raise AssertionError('identity database content read from Python')
    monkeypatch.setattr(protected_owner, 'private_file', boom)
    monkeypatch.setattr(os, 'read', boom)
    monkeypatch.setattr(os, 'fdopen', boom)
    assert owner.session(cookie)['principal']['roles'] == ['owner']


def test_sign_in_works_on_a_100_mib_database_and_large_files_only_alarm(owner, caplog):
    with sqlite3.connect(owner.db_path) as db:
        db.execute('CREATE TABLE padding(b BLOB)')
        db.execute('INSERT INTO padding VALUES(zeroblob(?))', (100 * 1024 * 1024,))
    assert owner.db_path.stat().st_size > 100 * 1024 * 1024
    cookie = owner.local.authenticate('owner', PASS)['cookie']
    assert owner.session(cookie)['principal']['roles'] == ['owner']
    with caplog.at_level(logging.WARNING, logger=protected_owner.__name__):
        private_database(owner.db_path, alarm_bytes=1024).close()
    assert any('alarm' in record.getMessage() for record in caplog.records)


def test_symlinked_database_is_refused(owner):
    real = owner.db_path.with_name('real.sqlite')
    os.replace(owner.db_path, real)
    os.symlink(real, owner.db_path)
    with pytest.raises(ProtectedError, match='unsafe_private_file'):
        owner.local.authenticate('owner', PASS)


def test_hard_linked_database_is_refused(owner):
    os.link(owner.db_path, owner.db_path.with_name('second-name.sqlite'))
    with pytest.raises(ProtectedError, match='unsafe_private_file'):
        owner.local.authenticate('owner', PASS)


def test_group_or_world_readable_database_and_sidecars_are_refused(owner):
    os.chmod(owner.db_path, 0o644)
    with pytest.raises(ProtectedError, match='unsafe_private_file'):
        owner.local.authenticate('owner', PASS)
    os.chmod(owner.db_path, 0o600)
    journal = owner.db_path.with_name(owner.db_path.name + '-journal')
    journal.write_bytes(b'')
    os.chmod(journal, 0o644)
    with pytest.raises(ProtectedError, match='unsafe_private_file'):
        owner.local.authenticate('owner', PASS)
    journal.unlink()
    assert owner.local.authenticate('owner', PASS)['cookie']


def test_foreign_owned_database_is_refused(owner, monkeypatch):
    monkeypatch.setattr(os, 'getuid', lambda: os.stat(owner.db_path).st_uid + 1)
    with pytest.raises(ProtectedError, match='unsafe_private'):
        private_database(owner.db_path)


def test_database_swapped_between_check_and_connect_is_refused(owner, monkeypatch):
    connect = sqlite3.connect

    def swap(*args, **kwargs):
        replacement = owner.db_path.with_name('swapped.sqlite')
        replacement.write_bytes(owner.db_path.read_bytes())
        os.chmod(replacement, 0o600)
        os.replace(replacement, owner.db_path)
        return connect(*args, **kwargs)
    monkeypatch.setattr(protected_owner.sqlite3, 'connect', swap)
    with pytest.raises(ProtectedError, match='unsafe_private_file'):
        private_database(owner.db_path)


# ---- refusal coalescing -------------------------------------------------------

def test_refused_logins_are_coalesced_per_subject_per_minute(owner):
    for _ in range(10):
        with pytest.raises(ProtectedError, match='login_refused'):
            owner.local.authenticate('nobody', 'wrong password')
        with pytest.raises(ProtectedError, match='login_refused'):
            owner.local.authenticate('owner', 'wrong password')
    events = rows(owner, "SELECT actor, detail FROM identity_event WHERE event='login_refused'")
    subject = rows(owner, "SELECT subject FROM local_account WHERE name='owner'")[0][0]
    assert sorted(actor for actor, _ in events) == sorted(['unknown', subject])
    assert {detail for _, detail in events} == {''}
    owner.clock.ms += 60_000
    with pytest.raises(ProtectedError, match='login_refused'):
        owner.local.authenticate('nobody', 'wrong password')
    events = rows(owner, "SELECT actor, detail FROM identity_event WHERE event='login_refused' AND actor='unknown' ORDER BY seq")
    assert [detail for _, detail in events] == ['', 'suppressed=9']
    # The lockout still counts real attempts on a known account.
    assert rows(owner, "SELECT failures FROM local_account WHERE name='owner'")[0][0] == 5


# ---- scrypt outside the lock -------------------------------------------------

@pytest.fixture
def lock_depth(owner, monkeypatch):
    depth, calls = [0], []
    original = owner.locked

    @contextmanager
    def tracked(**kwargs):
        with original(**kwargs) as conn:
            depth[0] += 1
            try:
                yield conn
            finally:
                depth[0] -= 1
    monkeypatch.setattr(owner, 'locked', tracked)
    real = local_accounts.verifier

    def spy(value, salt):
        calls.append(depth[0])
        return real(value, salt)
    monkeypatch.setattr(local_accounts, 'verifier', spy)
    return calls


def test_scrypt_never_runs_under_the_identity_lock(owner, lock_depth):
    cookie = owner.local.authenticate('owner', PASS)['cookie']
    with pytest.raises(ProtectedError, match='login_refused'):
        owner.local.authenticate('owner', 'wrong password')
    owner.local.administer(cookie, 'add', name='engineer', display='Engineer', password=OTHER)
    owner.local.administer(cookie, 'reset-password', name='engineer', password=PASS + ' reset')
    engineer = owner.local.authenticate('engineer', PASS + ' reset')['cookie']
    owner.local.administer(engineer, 'change-password', current_password=PASS + ' reset', password=OTHER + ' changed')
    assert owner.local.authenticate('engineer', OTHER + ' changed')['cookie']
    assert len(lock_depth) >= 7 and set(lock_depth) == {0}, lock_depth


def test_no_hashing_before_authorization(owner, lock_depth):
    forged = 'F' * 43
    for action in ('add', 'reset-password', 'change-password'):
        with pytest.raises(ProtectedError):
            owner.local.administer(forged, action, name='engineer', display='Engineer', password=OTHER, current_password=PASS)
    cookie = owner.local.authenticate('owner', PASS)['cookie']
    owner.local.administer(cookie, 'add', name='engineer', display='Engineer', password=OTHER)
    engineer_cookie = owner.local.authenticate('engineer', OTHER)['cookie']
    lock_depth.clear()
    with pytest.raises(ProtectedError, match='administrator_required'):
        owner.local.administer(engineer_cookie, 'add', name='intruder', display='Intruder', password=OTHER)
    assert lock_depth == []
    with pytest.raises(ProtectedError, match='recovery_refused'):
        owner.local.restore('G' * 43, 'owner', PASS + ' restored')
    assert lock_depth == []


def test_a_password_changed_between_hash_and_check_is_refused_without_a_strike(owner, monkeypatch):
    real = local_accounts.verifier
    changed = []

    def racing(value, salt):
        result = real(value, salt)
        if not changed:
            changed.append(True)
            with sqlite3.connect(owner.db_path) as db:
                db.execute("UPDATE local_account SET salt=? WHERE name='owner'", (os.urandom(16),))
        return result
    monkeypatch.setattr(local_accounts, 'verifier', racing)
    with pytest.raises(ProtectedError, match='login_refused'):
        owner.local.authenticate('owner', PASS)
    assert rows(owner, "SELECT failures FROM local_account WHERE name='owner'")[0][0] == 0


# ---- coarse session touch ---------------------------------------------------------

def test_session_checks_write_at_most_once_a_minute(owner):
    login = owner.local.authenticate('owner', PASS)
    hashed = login['session_hash']
    seen = lambda: rows(owner, 'SELECT last_seen_ms FROM owner_session WHERE session_hash=?', hashed)[0][0]
    start = seen()
    for step in (1_000, 20_000, 59_000):
        owner.clock.ms = start + step
        owner.session(login['cookie'])
        assert seen() == start, step
    owner.clock.ms = start + 60_000
    owner.session(login['cookie'])
    assert seen() == start + 60_000


# ==== Part 2: retention (T028/T029) =============================================================

NOW2 = 1_900_000_000_000
DAY = 86_400_000


@pytest.fixture
def idb(tmp_path):
    state = tmp_path / 'home' / 'netclaw-federation'
    clock = [NOW2]
    authority = OwnerAuthority(state, str(uuid.uuid4()), clock_ms=lambda: clock[0])
    secret = secrets.token_urlsafe()
    authority.local.bootstrap('first', 'Owner', secret)
    authority.clock = clock
    return authority


def events(authority, rows):
    with authority.locked() as db:
        ir.ensure_schema(db, NOW2)
        for at, delivered, delivered_ms in rows:
            db.execute('INSERT INTO identity_event(at_ms,event,actor,target,detail,delivered,delivered_ms) '
                       'VALUES(?,?,?,?,?,?,?)', (at, 'login', 'subject', '', '', delivered, delivered_ms))


def seqs(authority):
    with authority.locked() as db:
        return [r[0] for r in db.execute('SELECT seq FROM identity_event ORDER BY seq')]


def watermark(authority, through, verified=True):
    write_private(authority.directory / ir.WATERMARK_FILE,
                  json.dumps({'schemaVersion': 1, 'exported_through_ms': through, 'verified': verified}).encode())


# ---- audit sweep ------------------------------------------------------------------------------

def test_without_a_verified_watermark_no_audit_row_is_removed(idb):
    events(idb, [(NOW2 - 200 * DAY, 1, NOW2 - 199 * DAY)] * 3)
    before = seqs(idb)
    assert ir.read_watermark(idb.directory) is None
    assert ir.sweep_audit(idb, NOW2 - 90 * DAY, 100, watermark_ms=None, now_ms=NOW2) == 0
    watermark(idb, NOW2, verified=False)
    assert ir.read_watermark(idb.directory) is None
    (idb.directory / ir.WATERMARK_FILE).chmod(0o644)
    assert ir.read_watermark(idb.directory) is None
    assert seqs(idb) == before


def test_only_delivered_exported_expired_rows_below_the_top_are_removed(idb):
    base = seqs(idb)
    old, recent = NOW2 - 200 * DAY, NOW2 - 10 * DAY
    events(idb, [
        (old, 1, old + 1),          # removed
        (old, 0, None),             # undelivered: kept
        (old, 1, NOW2 - 1),          # delivered after the watermark: kept
        (recent, 1, recent + 1),    # within retention: kept
        (old, 1, old + 1),          # removed
        (old, 1, old + 1),          # the highest sequence: kept
    ])
    seq = seqs(idb)[len(base):]
    watermark(idb, NOW2 - 5 * DAY)
    removed = ir.sweep_audit(idb, NOW2 - 90 * DAY, 100, watermark_ms=ir.read_watermark(idb.directory), now_ms=NOW2)
    left = seqs(idb)
    assert seq[0] not in left and seq[4] not in left
    assert {seq[1], seq[2], seq[3], seq[5]} <= set(left)
    assert removed >= 2
    # The newest row survives, so the next event never reuses a removed number.
    events(idb, [(NOW2, 0, None)])
    assert seqs(idb)[-1] == seq[5] + 1


def test_the_notification_sink_cursor_is_a_floor(idb):
    old = NOW2 - 200 * DAY
    base = len(seqs(idb))
    events(idb, [(old, 1, old + 1)] * 5)
    seq = seqs(idb)[base:]
    sink = 'f' * 64
    with idb.locked() as db:
        db.execute('INSERT INTO identity_forward_cursor VALUES(?,?)', (sink, seq[1]))
    ir.sweep_audit(idb, NOW2 - 90 * DAY, 100, watermark_ms=NOW2, current_sink=sink, now_ms=NOW2)
    left = seqs(idb)
    assert seq[1] not in left and seq[2] in left
    ir.sweep_audit(idb, NOW2 - 90 * DAY, 100, watermark_ms=NOW2, current_sink='e' * 64, now_ms=NOW2)
    assert seqs(idb) == left   # a configured sink with no cursor confirms nothing


def test_batches_are_bounded(idb):
    old = NOW2 - 200 * DAY
    events(idb, [(old, 1, old + 1)] * 12)
    assert ir.sweep_audit(idb, NOW2 - 90 * DAY, 5, watermark_ms=NOW2, now_ms=NOW2) == 5


def test_the_migration_stamps_already_delivered_rows_with_the_migration_time(idb):
    with idb.locked() as db:
        if 'delivered_ms' in ir._columns(db, 'identity_event'):
            pytest.skip('fixture already migrated')
    with idb.locked() as db:
        db.execute("INSERT INTO identity_event(at_ms,event,actor,target,detail,delivered) VALUES(1,'login','s','','',1)")
        db.execute("INSERT INTO identity_event(at_ms,event,actor,target,detail,delivered) VALUES(1,'login','s','','',0)")
        ir.ensure_schema(db, NOW2)
        rows = db.execute('SELECT delivered, delivered_ms FROM identity_event ORDER BY seq DESC LIMIT 2').fetchall()
    assert [tuple(r) for r in rows] == [(0, None), (1, NOW2)]


# ---- housekeeping -----------------------------------------------------------------------------

def test_ended_sessions_tickets_and_grants_go_after_24_hours(idb):
    h = lambda n: f'{n:064x}'
    with idb.locked() as db:
        db.execute('CREATE TABLE IF NOT EXISTS recovery_session(session_hash TEXT PRIMARY KEY)')
        rows = {
            'revoked_old': (NOW2 - 3 * DAY, NOW2 + DAY, NOW2 - 3 * DAY, NOW2 - 2 * DAY),
            'revoked_recent': (NOW2 - 3 * DAY, NOW2 + DAY, NOW2 - 3 * DAY, NOW2 - 3600_000),
            'expired_old': (NOW2 - 4 * DAY, NOW2 - 2 * DAY, NOW2 - 2 * DAY, None),
            'idle_old': (NOW2 - 4 * DAY, NOW2 + DAY, NOW2 - 3 * DAY, None),
            'active': (NOW2 - 3600_000, NOW2 + 3600_000, NOW2 - 60_000, None),
        }
        for i, (name, (created, expires, seen, revoked)) in enumerate(rows.items()):
            db.execute('INSERT INTO owner_session VALUES(?,?,?,?,?,?,?)', (h(i), 1, 'c', created, expires, seen, revoked))
            db.execute('INSERT INTO local_session VALUES(?,?)', (h(i), 'subject'))
            db.execute('INSERT INTO recovery_session VALUES(?)', (h(i),))
            db.execute('INSERT INTO named_approval VALUES(?,?)', (h(100 + i), h(i)))
        db.execute('INSERT INTO named_approval VALUES(?,?)', (h(200), h(999)))
        db.execute('INSERT INTO owner_ticket VALUES(?,?,?,?)', (h(300), 1, NOW2 - 2 * DAY, NOW2 - 2 * DAY))
        db.execute('INSERT INTO owner_ticket VALUES(?,?,?,?)', (h(301), 1, NOW2 + 60_000, None))
        db.execute('INSERT INTO recovery_grant(grant_hash,custodian,reason,created_ms,expires_ms,used) VALUES(?,?,?,?,?,?)',
                   (h(400), 'c', 'r', NOW2 - 3 * DAY, NOW2 - 2 * DAY, 0))
        db.execute('INSERT INTO recovery_grant(grant_hash,custodian,reason,created_ms,expires_ms,used) VALUES(?,?,?,?,?,?)',
                   (h(401), 'c', 'r', NOW2 - 3600_000, NOW2 + 3600_000, 0))
        db.execute('INSERT INTO restored_login VALUES(?,?)', ('gone', NOW2 - 1))
        db.execute('INSERT INTO restored_login VALUES(?,?)', ('kept', NOW2 + 1))
    removed = ir.housekeeping(idb, NOW2, 1000)
    with idb.locked() as db:
        sessions = {r[0] for r in db.execute('SELECT session_hash FROM owner_session')}
        assert sessions >= {h(1), h(4)}
        assert not sessions & {h(0), h(2), h(3)}
        assert {r[0] for r in db.execute('SELECT session_hash FROM local_session')} == sessions
        assert {r[0] for r in db.execute('SELECT session_hash FROM recovery_session')} == sessions
        assert {r[0] for r in db.execute('SELECT session_hash FROM named_approval')} <= sessions
        assert [r[0] for r in db.execute('SELECT ticket_hash FROM owner_ticket')] == [h(301)]
        assert [r[0] for r in db.execute('SELECT grant_hash FROM recovery_grant')] == [h(401)]
        assert [r[0] for r in db.execute('SELECT subject FROM restored_login')] == ['kept']
    assert removed >= 3 + 4 + 1 + 1 + 1
    assert ir.housekeeping(idb, NOW2, 1000) == 0


# ---- drain_all and the sink cursor -------------------------------------------------------------

def test_drain_all_delivers_every_event_and_stamps_the_delivery_time(idb):
    delivered = []

    def deliver(event, *, record, gait_dir):
        delivered.append(record['identity_event']['seq'])
        assert record['principal'] == {'issuer': 'standalone-identity-audit', 'subject': record['identity_event']['actor']}
        assert 'named_audit' not in record
        return 'a' * 40
    events(idb, [(NOW2, 0, None)] * 130)
    total = lad.drain_all(idb, deliver=deliver)
    with idb.locked() as db:
        pending = db.execute('SELECT count(*) FROM identity_event WHERE delivered=0').fetchone()[0]
        stamped = {r[0] for r in db.execute('SELECT delivered_ms FROM identity_event WHERE delivered=1')}
    assert pending == 0 and total >= 130 and len(delivered) == total
    assert stamped == {NOW2}


def test_drain_all_stops_at_the_first_failed_delivery(idb):
    events(idb, [(NOW2, 0, None)] * 3)
    with idb.locked() as db:
        db.execute('UPDATE identity_event SET delivered=1, delivered_ms=?', (NOW2,))
        db.execute("UPDATE identity_event SET delivered=0, delivered_ms=NULL WHERE seq=(SELECT max(seq) FROM identity_event)")
    with pytest.raises(ProtectedError):
        lad.drain_all(idb, deliver=lambda *a, **k: None)
    with idb.locked() as db:
        assert db.execute('SELECT count(*) FROM identity_event WHERE delivered=0').fetchone()[0] == 1


def sink_config(idb, tmp_path, endpoint='https://siem.example.test/events', name='a'):
    files = {}
    for field in ('ca_file', 'certificate_file', 'key_file'):
        path = tmp_path / f'{name}-{field}.pem'
        path.write_text('x'); path.chmod(0o600)
        files[field] = str(path)
    config = {'schemaVersion': 1, 'installation_id': idb.installation_id, 'endpoint': endpoint, **files}
    write_private(idb.directory / 'identity-notifications.json', json.dumps(config).encode())
    return config


def test_the_forward_cursor_is_keyed_by_endpoint_and_stale_cursors_are_pruned(idb, tmp_path):
    events(idb, [(NOW2, 1, NOW2)] * 3)
    sent = []
    config = sink_config(idb, tmp_path)
    assert lad.forward_batch(idb, send=lambda c, e: sent.append(e['event_id']) or True) >= 3
    key = lad.sink_key(config)
    assert key == sha256({'endpoint': config['endpoint']})
    with idb.locked() as db:
        assert [r[0] for r in db.execute('SELECT sink FROM identity_forward_cursor')] == [key]
    # Rotating the client certificate keeps the cursor: nothing is re-sent.
    sink_config(idb, tmp_path, name='b')
    before = len(sent)
    assert lad.forward_batch(idb, send=lambda c, e: sent.append(e['event_id']) or True) == 0
    assert len(sent) == before
    # A new endpoint starts its own cursor and the old one is pruned.
    sink_config(idb, tmp_path, endpoint='https://other.example.test/events')
    lad.forward_batch(idb, send=lambda c, e: True)
    with idb.locked() as db:
        assert [r[0] for r in db.execute('SELECT sink FROM identity_forward_cursor')] == [
            sha256({'endpoint': 'https://other.example.test/events'})]


def test_a_legacy_whole_config_cursor_is_adopted(idb, tmp_path):
    events(idb, [(NOW2, 1, NOW2)] * 2)
    config = sink_config(idb, tmp_path)
    top = seqs(idb)[-1]
    with idb.locked() as db:
        db.execute('INSERT INTO identity_forward_cursor VALUES(?,?)', (sha256(config), top))
    assert lad.forward_batch(idb, send=lambda c, e: pytest.fail('re-sent')) == 0
    with idb.locked() as db:
        assert [tuple(r) for r in db.execute('SELECT sink, seq FROM identity_forward_cursor')] == [(lad.sink_key(config), top)]


# ---- wiring -----------------------------------------------------------------------------------

def test_the_standalone_sweeper_drains_then_prunes_and_reports(idb):
    old = NOW2 - 200 * DAY
    events(idb, [(old, 0, None)] * 4)
    idb.clock[0] = NOW2
    sweeper = ir.standalone_sweeper(idb, deliver=lambda *a, **k: 'a' * 40, clock_ms=lambda: NOW2)
    # Delivered now, so after the watermark: nothing is removed yet.
    first = sweeper.run_once()
    assert first['removed']['audit'] == 0
    with idb.locked() as db:
        assert db.execute('SELECT count(*) FROM identity_event WHERE delivered=0').fetchone()[0] == 0
    watermark(idb, NOW2 + 1)
    second = sweeper.run_once()
    assert second['removed']['audit'] >= 3
    report = sweeper.report()
    assert report['watermark'] == NOW2 + 1 and 'identity' in report['stores'] and 'audit' in report['stores']
    retention.write(idb.directory, {'schemaVersion': 1, 'days': {s: 90 for s in retention.STORES},
                                      'audit': {'export': 'none'}})
    events(idb, [(old, 0, None)] * 3)
    third = sweeper.run_once()
    assert 'audit' not in third['removed'] and sweeper.report()['stores']['audit']['alarm'] == 'audit_export_disabled'
