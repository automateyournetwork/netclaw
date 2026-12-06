"""Spec 209 T011 / A-01, OPT-10, BDR-18: the standalone identity database.

Part 1 (this file's first half): the database is opened without reading its
content and with no size cap; unsafe files are refused; refused logins are
coalesced; scrypt never runs under the identity lock or before authorization;
and a session check writes at most once a minute.
"""
import logging
import os
import sqlite3
import uuid
from contextlib import contextmanager

import pytest
from bgp.federation import local_accounts, protected_owner
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority, private_database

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
