#!/usr/bin/env python3
"""Staged adoption and rollback for enterprise (named-account) execution (spec 242, issue #472 AC24).

Records which adoption stage an installation is in and gates each promotion on evidence; it does
not itself enable or enforce anything. Standard library only (signature checks use `cryptography`
through scripts/enterprise-compat.py and only when requested).

Stages: 0 observe, 1 pilot (one named user, read-only tools), 2 shared (allow-listed users run
shared agents), 3 general. A promotion needs the registry to validate, an existing evidence file
whose digest is recorded, and, from stage 2 on, a registry signature checked against the operator's
pinned public key. Every promotion snapshots openclaw.json and the state file first; `rollback`
restores the newest snapshot only after every digest still matches. Reads no credentials, memory or
audit data. State lives in <home>/enterprise-adoption/ (0700, files 0600).

  enterprise-adopt.py status   [--home DIR]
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
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STAGES = {0: 'observe', 1: 'pilot', 2: 'shared', 3: 'general'}
SNAPSHOT_FILES = ('openclaw.json',)


class AdoptError(Exception):
    pass


def _compat():
    spec = importlib.util.spec_from_file_location('enterprise_compat_x', ROOT / 'scripts/enterprise-compat.py')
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


def promote(home, target, evidence, *, pubkey=None, root=ROOT, now=time.time):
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
                             'snapshot': '%04d' % n})
    state['stage'] = target
    save_state(home, state)
    return state


def rollback(home):
    state = load_state(home)
    if not state['history']:
        raise AdoptError('nothing to roll back')
    last = state['history'][-1]
    snap = home / 'enterprise-adoption' / 'snapshots' / last['snapshot']
    manifest_path = snap / 'manifest.json'
    if not manifest_path.is_file():
        raise AdoptError('snapshot is missing; refusing to roll back blindly')
    manifest = json.loads(manifest_path.read_text())
    for name, digest in manifest['files'].items():
        if not (snap / name).is_file() or sha256_file(snap / name) != digest:
            raise AdoptError('snapshot %s was altered; refusing to restore' % name)
    for name in manifest['files']:
        shutil.copyfile(snap / name, home / name)
        os.chmod(home / name, 0o600)
    state['history'].pop()
    state['stage'] = manifest['stage_before']
    save_state(home, state)
    return state


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('command', choices=('status', 'promote', 'rollback'))
    p.add_argument('--home', type=Path, default=Path.home() / '.openclaw')
    p.add_argument('--to', type=int)
    p.add_argument('--evidence', type=Path)
    p.add_argument('--pubkey', type=Path)
    a = p.parse_args(argv)
    try:
        if a.command == 'status':
            state = load_state(a.home)
        elif a.command == 'promote':
            if a.to is None:
                raise AdoptError('--to is required')
            state = promote(a.home, a.to, a.evidence, pubkey=a.pubkey)
        else:
            state = rollback(a.home)
    except (AdoptError, OSError, ValueError) as exc:
        print('error: %s' % exc, file=sys.stderr)
        return 1
    print('stage %d (%s); %d promotion(s) recorded' % (state['stage'], STAGES[state['stage']], len(state['history'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
