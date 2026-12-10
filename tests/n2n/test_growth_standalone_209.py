"""Spec 209 T046 / SC-005, standalone Border: three years of identity activity stay bounded.

100 accounts, 1,095 days, 12 (pr) or 96 (nightly) token refreshes per user per day, each a
rotated session plus an audit event, and 1,000 refused logins a day. The real standalone
sweeper (housekeeping, the audit sweep against a daily verified export watermark, knowledge
expiry) runs once per simulated day with the 90-day defaults. Afterwards:

* every retained table and the database file stay within bounds derived from 90 days of volume;
* a sign-in executes the same number of SQL statements as on day 0;
* a sign-in opens only the identity database, its lock and its sidecars (no GAIT, export or
  content file);
* the median sign-in time is at most 1.2 x day 0 plus 10 ms.
"""
import json
import secrets
import sqlite3
import uuid
from pathlib import Path

import pytest

from bgp.federation import identity_retention as ir, local_accounts
from bgp.federation.protected_owner import OwnerAuthority, write_private
from growth_209 import (ACCOUNTS, DAY_MS, DAYS, START_MS, Clock, file_bytes, median_ms, opened_paths, profile,
                        rng, statement_counter)

PASSWORD = 'growth harness owner password'
AUDIT_DAYS = 90
SAMPLES = 7


def sign_in(authority, clock):
    clock.ms += 61_000   # a fresh minute: no refusal or touch coalescing between samples
    return authority.local.authenticate('owner', PASSWORD)


def simulate_day(db, clock, accounts, refresh, refused, rand):
    """One day of refreshes and refused logins, written as production writes them, in one transaction."""
    day_start = clock.ms
    events, sessions, links = [], [], []
    step = DAY_MS // (refresh + 1)
    for subject in accounts:
        for n in range(refresh):
            at = day_start + (n + 1) * step + rand.randrange(1000)
            hashed = secrets.token_hex(32)
            # A rotated session: issued now, revoked at the next refresh, never used again.
            sessions.append((hashed, 1, 'c', at, at + 8 * 3600_000, at, at + step))
            links.append((hashed, subject))
            events.append((at, 'sso_refreshed', subject, '', '', 1, at + 1))
    for _ in range(refused):
        at = day_start + rand.randrange(DAY_MS)
        events.append((at, 'login_refused', 'unknown', '', '', 1, at + 1))
    db.execute('BEGIN')
    db.executemany('INSERT INTO owner_session VALUES(?,?,?,?,?,?,?)', sessions)
    db.executemany('INSERT INTO local_session VALUES(?,?)', links)
    db.executemany('INSERT INTO identity_event(at_ms,event,actor,target,detail,delivered,delivered_ms) '
                   'VALUES(?,?,?,?,?,?,?)', events)
    db.execute('COMMIT')
    return len(events), len(sessions)


def counts(path):
    with sqlite3.connect(path) as db:
        return {table: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
                for table in ('identity_event', 'owner_session', 'local_session', 'owner_ticket', 'named_approval')}


@pytest.mark.growth
def test_three_years_of_identity_activity_stay_bounded(tmp_path, monkeypatch):
    name, sizes = profile()
    rand = rng()
    clock = Clock(START_MS)
    state = tmp_path / 'home' / 'netclaw-federation'
    authority = OwnerAuthority(state, str(uuid.uuid4()), clock_ms=clock)
    authority.local.bootstrap('owner', 'Owner', PASSWORD)
    owner_cookie = authority.local.authenticate('owner', PASSWORD)['cookie']
    # The other accounts only carry volume: create them with a cheap test verifier, never sign them in.
    real_verifier = local_accounts.verifier
    monkeypatch.setattr(local_accounts, 'verifier', lambda value, salt: bytes(32))
    subjects = [authority.local.administer(owner_cookie, 'add', name=f'user{i:03d}', display=f'User {i}',
                                           password=f'growth user {i:03d} password')['subject']
                for i in range(ACCOUNTS - 1)]
    monkeypatch.setattr(local_accounts, 'verifier', real_verifier)
    subjects.append(authority.session(owner_cookie)['principal']['subject'])
    sweeper = ir.standalone_sweeper(authority, clock_ms=clock)

    def measure():
        with statement_counter() as statements:
            sign_in(authority, clock)
        with opened_paths() as paths:
            sign_in(authority, clock)
        return len(statements), paths, median_ms(lambda: sign_in(authority, clock), SAMPLES)

    day0_statements, _, day0_ms = measure()

    per_day_events = sizes['refresh'] * ACCOUNTS + sizes['refused']
    per_day_sessions = sizes['refresh'] * ACCOUNTS
    steady_bytes = None
    raw = sqlite3.connect(authority.db_path, isolation_level=None)
    raw.execute('PRAGMA synchronous=OFF')
    ir.ensure_schema(raw, clock.ms)
    try:
        for day in range(DAYS):
            clock.ms = START_MS + day * DAY_MS
            simulate_day(raw, clock, subjects, sizes['refresh'], sizes['refused'], rand)
            clock.ms = START_MS + (day + 1) * DAY_MS
            # The daily GAIT export verified everything delivered before yesterday ended.
            write_private(state / ir.WATERMARK_FILE, json.dumps(
                {'schemaVersion': 1, 'exported_through_ms': clock.ms - DAY_MS, 'verified': True}).encode())
            result = sweeper.run_once()
            assert not set(result.get('alarms', ())) - {'audit_export_disabled'}, (day, result)
            if day == AUDIT_DAYS + 30:
                steady_bytes = file_bytes(authority.db_path)
    finally:
        raw.close()

    retained = counts(authority.db_path)
    # 90 days of audit, one day of export lag, one day between sweeps, plus the kept top row.
    assert retained['identity_event'] <= (AUDIT_DAYS + 2) * per_day_events + 1, retained
    assert retained['identity_event'] >= (AUDIT_DAYS - 1) * per_day_events, retained   # nothing early
    # Ended sessions go 24 h after they end; one day between sweeps.
    assert retained['owner_session'] <= 3 * per_day_sessions + ACCOUNTS + SAMPLES + 2, retained
    assert retained['local_session'] <= retained['owner_session'], retained
    assert retained['owner_ticket'] <= 4 and retained['named_approval'] == 0, retained
    final_bytes = file_bytes(authority.db_path)
    assert final_bytes <= 1.15 * steady_bytes + (1 << 20), (steady_bytes, final_bytes)

    statements, paths, end_ms = measure()
    assert statements == day0_statements, (day0_statements, statements)
    allowed = {Path(authority.db_path).name, Path(authority.lock_path).name}
    foreign = [p for p in paths if Path(p).name not in allowed
               and not any(Path(p).name == Path(authority.db_path).name + s for s in ('-journal', '-wal', '-shm'))]
    assert not foreign, foreign
    assert end_ms <= 1.2 * day0_ms + 10, (name, day0_ms, end_ms)
    print(f'growth[{name}] standalone: {retained}, {final_bytes} bytes (steady {steady_bytes}), '
          f'sign-in {day0_ms:.1f} -> {end_ms:.1f} ms, {statements} statements')
