#!/usr/bin/env python3
"""Staged adoption and rollback for enterprise (named-account) execution (spec 242, issue #472 AC24).

Records which adoption stage an installation is in and gates each promotion on evidence; it does
not itself enable or enforce anything. Standard library only (signature checks use `cryptography`
through scripts/enterprise/enterprise-compat.py and only when requested).

Stages: 0 observe, 1 pilot (one named user, read-only tools), 2 shared (allow-listed users run
shared agents), 3 general. A promotion needs the registry to validate, an existing evidence file
whose digest is recorded, and, from stage 2 on, a registry signature checked against the operator's
pinned public key. Every promotion snapshots openclaw.json and the state file first; `rollback`
restores the newest snapshot only after every digest still matches. State lives in
<home>/enterprise-adoption/ (0700, files 0600).

Spec 255 (AC23, AC24): security records are never part of a snapshot and never restored. Each promotion
records the records head: the analysis audit's last sequence and hash, row counts, the operations whose
outcome is uncertain, and the GAIT commit. Rollback refuses unless that head is still intact (no audit
record lost, every uncertain operation still present, GAIT history only extended). It restores only
configuration, proves the records were not touched, and appends its own entry; the adoption history is
never rewritten. `preview` shows what a promotion or rollback would do and changes nothing. Reads no
credentials or memory; reads the federation database read-only and the GAIT HEAD.

  enterprise-adopt.py status   [--home DIR]
  enterprise-adopt.py preview  (--to N | --rollback) [--home DIR]
  enterprise-adopt.py promote  --to N --evidence FILE [--pubkey PEM] [--home DIR]
  enterprise-adopt.py rollback [--home DIR]
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
STAGES = {0: 'observe', 1: 'pilot', 2: 'shared', 3: 'general'}
SNAPSHOT_FILES = ('openclaw.json',)
# Spec 255: stores that hold audit records, security decisions, claims, approvals and uncertain
# operations. Never snapshotted, never restored; rollback proves it left them byte-identical.
RECORD_DB = Path('n2n/federation.db')
RECORD_GAIT = Path('n2n/gait')
UNCERTAIN = ('reconciliation_required', 'outcome_unknown', 'audit_pending', 'dispatch_pending')


class AdoptError(Exception):
    pass


def _compat():
    spec = importlib.util.spec_from_file_location('enterprise_compat_x', ROOT / 'scripts/enterprise/enterprise-compat.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _private(path):
    path.mkdir(parents=True, mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def _write(path, data):
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(tmp, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data if isinstance(data, bytes) else json.dumps(data, indent=2, sort_keys=True).encode() + b'\n')
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)


def records_head(home, *, db=None, gait=None):
    """The security records' head, read-only. None for a store that does not exist."""
    db = Path(db) if db else home / RECORD_DB
    gait = Path(gait) if gait else home / RECORD_GAIT
    head = {'federation_db': None, 'gait': None}
    if db.is_file():
        conn = sqlite3.connect('file:%s?mode=ro' % db, uri=True)
        try:
            tables = sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"))
            counts = {t: conn.execute('SELECT count(*) FROM "%s"' % t.replace('"', '""')).fetchone()[0] for t in tables}
            audit = None
            if 'analysis_audit' in tables:
                row = conn.execute('SELECT seq, hash FROM analysis_audit ORDER BY seq DESC LIMIT 1').fetchone()
                audit = {'seq': row[0], 'hash': row[1]} if row else {'seq': -1, 'hash': None}
            uncertain = []
            if 'protected_operation' in tables:
                uncertain = sorted('%s:%s' % r for r in conn.execute(
                    'SELECT side, operation_id FROM protected_operation WHERE state IN (%s)' % ','.join('?' * len(UNCERTAIN)), UNCERTAIN))
        finally:
            conn.close()
        head['federation_db'] = {'counts': counts, 'analysis_audit': audit, 'uncertain': uncertain}
    if (gait / '.git').exists():
        out = subprocess.run(['git', '-C', str(gait), 'rev-parse', 'HEAD'], capture_output=True, text=True)
        head['gait'] = out.stdout.strip() if out.returncode == 0 else None
    return head


def _store_digest(home, *, db=None, gait=None):
    """Byte digest of the record stores, to prove a rollback left them untouched."""
    db = Path(db) if db else home / RECORD_DB
    parts = []
    for path in (db, db.with_name(db.name + '-wal')):
        parts.append(sha256_file(path) if path.is_file() else None)
    return {'federation_db': parts, 'gait': records_head(home, db=db, gait=gait)['gait']}


def records_problems(home, recorded, *, db=None, gait=None):
    """Why the records are no longer an extension of what was recorded at promotion ([] if intact)."""
    if recorded is None:
        return []
    now = records_head(home, db=db, gait=gait)
    problems = []
    was, cur = recorded.get('federation_db'), now['federation_db']
    if was is not None:
        if cur is None:
            return ['the federation database is missing']
        audit = was.get('analysis_audit')
        if audit and audit['seq'] >= 0:
            gait_db = Path(db) if db else home / RECORD_DB
            conn = sqlite3.connect('file:%s?mode=ro' % gait_db, uri=True)
            try:
                row = conn.execute('SELECT hash FROM analysis_audit WHERE seq=?', (audit['seq'],)).fetchone()
            finally:
                conn.close()
            if row is None or row[0] != audit['hash']:
                problems.append('analysis audit records were lost or rewritten since the promotion')
        present = set()
        conn = sqlite3.connect('file:%s?mode=ro' % (Path(db) if db else home / RECORD_DB), uri=True)
        try:
            if 'protected_operation' in cur['counts']:
                present = {'%s:%s' % r for r in conn.execute('SELECT side, operation_id FROM protected_operation')}
        finally:
            conn.close()
        missing = [op for op in was.get('uncertain', []) if op not in present]
        if missing:
            problems.append('%d operation(s) with an uncertain outcome are missing' % len(missing))
    if recorded.get('gait') and now['gait'] != recorded['gait']:
        gait_dir = Path(gait) if gait else home / RECORD_GAIT
        ok = now['gait'] and subprocess.run(['git', '-C', str(gait_dir), 'merge-base', '--is-ancestor',
                                             recorded['gait'], now['gait']], capture_output=True).returncode == 0
        if not ok:
            problems.append('GAIT history was rewritten since the promotion')
    return problems


def load_state(home):
    path = home / 'enterprise-adoption' / 'state.json'
    if not path.exists():
        return {'stage': 0, 'history': []}
    state = json.loads(path.read_text())
    if state.get('stage') not in STAGES or not isinstance(state.get('history'), list):
        raise AdoptError('state file is invalid; refusing to guess')
    return state


def save_state(home, state):
    _write(_private(home / 'enterprise-adoption') / 'state.json', state)


def promote(home, target, evidence, *, pubkey=None, root=ROOT, now=time.time, db=None, gait=None):
    state = load_state(home)
    if target not in STAGES:
        raise AdoptError('unknown stage')
    if target != state['stage'] + 1:
        raise AdoptError('promote one stage at a time (currently %d %s)' % (state['stage'], STAGES[state['stage']]))
    if not evidence or not Path(evidence).is_file():
        raise AdoptError('an existing evidence file is required')
    compat = _compat()
    registry = compat.load(root, 'config/enterprise-qualifications.json')
    problems = compat.validate_registry(registry, root)
    if problems:
        raise AdoptError('registry does not validate: %s' % problems[0])
    if target >= 2:
        if not pubkey or not Path(pubkey).is_file():
            raise AdoptError('stage %d requires --pubkey for a signed registry' % target)
        sig_path = root / 'config/enterprise-qualifications.sig.json'
        if not sig_path.is_file():
            raise AdoptError('registry is not signed')
        try:
            errors = compat.verify_signature(registry, json.loads(sig_path.read_text()), pubkey)
        except Exception:
            errors = ['unreadable']
        if errors:
            raise AdoptError('registry signature does not verify against the pinned key')
    n = len(state['history']) + 1
    snap = _private(_private(home / 'enterprise-adoption') / 'snapshots') / ('%04d' % n)
    _private(snap)
    manifest = {}
    for name in SNAPSHOT_FILES:
        src = home / name
        if src.is_file():
            shutil.copyfile(src, snap / name)
            os.chmod(snap / name, 0o600)
            manifest[name] = sha256_file(src)
    _write(snap / 'manifest.json', {'stage_before': state['stage'], 'files': manifest})
    state['history'].append({'from': state['stage'], 'to': target, 'at': int(now()),
                             'evidence': Path(evidence).name, 'evidence_sha256': sha256_file(evidence),
                             'snapshot': '%04d' % n, 'records': records_head(home, db=db, gait=gait)})
    state['stage'] = target
    save_state(home, state)
    return state


def _open_promotion(state):
    """The newest promotion not yet rolled back, or None."""
    for entry in reversed(state['history']):
        if 'snapshot' in entry and not entry.get('rolled_back'):
            return entry
    return None


def rollback(home, *, now=time.time, db=None, gait=None):
    state = load_state(home)
    last = _open_promotion(state)
    if last is None:
        raise AdoptError('nothing to roll back')
    problems = records_problems(home, last.get('records'), db=db, gait=gait)
    if problems:
        raise AdoptError('security records changed since the promotion (%s); refusing to roll back' % problems[0])
    snap = home / 'enterprise-adoption' / 'snapshots' / last['snapshot']
    manifest_path = snap / 'manifest.json'
    if not manifest_path.is_file():
        raise AdoptError('snapshot is missing; refusing to roll back blindly')
    manifest = json.loads(manifest_path.read_text())
    for name, digest in manifest['files'].items():
        if not (snap / name).is_file() or sha256_file(snap / name) != digest:
            raise AdoptError('snapshot %s was altered; refusing to restore' % name)
    if any(Path(name) in (RECORD_DB, RECORD_GAIT) or name.startswith('n2n') for name in manifest['files']):
        raise AdoptError('a snapshot may not contain security records; refusing to restore')
    before = _store_digest(home, db=db, gait=gait)
    for name in manifest['files']:
        shutil.copyfile(snap / name, home / name)
        os.chmod(home / name, 0o600)
    if _store_digest(home, db=db, gait=gait) != before:
        raise AdoptError('security records changed during rollback; investigate before continuing')
    # The adoption history is append-only: the promotion is marked, and the rollback is its own entry.
    last['rolled_back'] = True
    state['history'].append({'rollback_of': last['snapshot'], 'from': state['stage'], 'to': manifest['stage_before'],
                             'at': int(now()), 'records': records_head(home, db=db, gait=gait)})
    state['stage'] = manifest['stage_before']
    save_state(home, state)
    return state


def preview(home, *, target=None, rollback_=False, root=ROOT, db=None, gait=None):
    """What a promotion or rollback would do, without changing anything (AC23)."""
    state = load_state(home)
    plan = {'stage': state['stage'], 'mutates': False, 'records': records_head(home, db=db, gait=gait), 'problems': []}
    if rollback_:
        last = _open_promotion(state)
        if last is None:
            plan['problems'].append('nothing to roll back')
            return plan
        manifest_path = home / 'enterprise-adoption' / 'snapshots' / last['snapshot'] / 'manifest.json'
        files = json.loads(manifest_path.read_text())['files'] if manifest_path.is_file() else {}
        plan.update(action='rollback', to=last['from'], restores=sorted(files),
                    changed_since={name: (home / name).is_file() and sha256_file(home / name) != digest for name, digest in files.items()})
        plan['problems'] += records_problems(home, last.get('records'), db=db, gait=gait)
        if not manifest_path.is_file():
            plan['problems'].append('snapshot is missing')
        return plan
    plan.update(action='promote', to=target, snapshots=[n for n in SNAPSHOT_FILES if (home / n).is_file()])
    if target != state['stage'] + 1:
        plan['problems'].append('promote one stage at a time')
    compat = _compat()
    plan['problems'] += ['registry: %s' % p for p in compat.validate_registry(compat.load(root, 'config/enterprise-qualifications.json'), root)]
    return plan


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=('status', 'preview', 'promote', 'rollback'))
    p.add_argument('--rollback', action='store_true', help='with preview: preview a rollback')
    p.add_argument('--records-db', type=Path, help='federation database (default <home>/n2n/federation.db)')
    p.add_argument('--gait', type=Path, help='GAIT repository (default <home>/n2n/gait)')
    p.add_argument('--home', type=Path, default=Path.home() / '.openclaw')
    p.add_argument('--to', type=int)
    p.add_argument('--evidence', type=Path)
    p.add_argument('--pubkey', type=Path)
    a = p.parse_args(argv)
    try:
        if a.command == 'status':
            state = load_state(a.home)
        elif a.command == 'preview':
            if (a.to is None) == (not a.rollback):
                raise AdoptError('preview needs exactly one of --to N or --rollback')
            print(json.dumps(preview(a.home, target=a.to, rollback_=a.rollback, db=a.records_db, gait=a.gait), indent=2, sort_keys=True))
            return 0
        elif a.command == 'promote':
            if a.to is None:
                raise AdoptError('--to is required')
            state = promote(a.home, a.to, a.evidence, pubkey=a.pubkey, db=a.records_db, gait=a.gait)
        else:
            state = rollback(a.home, db=a.records_db, gait=a.gait)
    except (AdoptError, OSError, ValueError) as exc:
        print('error: %s' % exc, file=sys.stderr)
        return 1
    print('stage %d (%s); %d adoption record(s)' % (state['stage'], STAGES[state['stage']], len(state['history'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
