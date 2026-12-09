#!/usr/bin/env python3
"""Upgrade a NetClaw 1.x install to 2.0, or roll it back (spec 210 FR-008 to FR-010).

    netclaw-upgrade.py [--home DIR] status
    netclaw-upgrade.py [--home DIR] plan     [--from-source DIR] [--from-commit SHA] [--to DIR]
    netclaw-upgrade.py [--home DIR] upgrade  [--from-source DIR] [--from-commit SHA] [--to DIR] [--yes]
    netclaw-upgrade.py [--home DIR] resume
    netclaw-upgrade.py [--home DIR] rollback [--snapshot STAMP]
    netclaw-upgrade.py [--home DIR] record   [--role R] [--multi-user] [--border-home DIR] [--runtime-kind K]

The install record is <home>/netclaw-install.json (0600). Before any write, `upgrade` copies every
state home into a private snapshot under ~/.local/share/netclaw/upgrade/<stamp>/ (0700) with a
sha256 manifest and the pre-upgrade record counts, and keeps a journal of its steps in the record,
so `resume` continues an interrupted upgrade and `rollback` works from any step. Nothing is
pruned or edited: GAIT history and audit archives are copied as they are. Snapshots are never
removed by this tool.

Two source layouts are supported:
  - in place: you ran `git pull` in your checkout and now run this tool from it. The previous
    commit is read from the record, `--from-commit`, or the checkout's reflog (HEAD@{1}).
    Rollback checks out that commit again (the checkout must be clean).
  - side by side: `--from-source` is the 1.x checkout and `--to` is the 2.0 checkout.
    Rollback makes the 1.x checkout the active source again.

Refusals (exit 2, nothing changed): unsupported_source_version (older than 1.12.0),
from_version_unknown, pending_upgrade, no_pending_upgrade, snapshot_space_insufficient,
unsafe_permissions, snapshot_corrupt, snapshot_missing, dirty_checkout, confirmation_required.
A failed step exits 1 and names `resume` and `rollback`.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import time
from pathlib import Path

TOOL_SOURCE = Path(__file__).resolve().parents[1]
MINIMUM = (1, 12, 0)
STEPS = ('snapshot', 'switch_source', 'migrate', 'verify', 'finalize')
RECORD = 'netclaw-install.json'
SEMVER = re.compile(r'^(\d+)\.(\d+)\.(\d+)$')


class Refused(Exception):
    def __init__(self, code, detail=''):
        super().__init__(code)
        self.code, self.detail = code, detail


class StepFailed(Exception):
    pass


# ---------------------------------------------------------------- helpers

def emit(value):
    print(json.dumps(value, indent=1, sort_keys=True))


def parse_version(text):
    match = SEMVER.match((text or '').strip())
    return tuple(int(x) for x in match.groups()) if match else None


def default_home():
    if os.environ.get('NETCLAW_RUNTIME') == 'hermes':
        return Path(os.environ.get('HERMES_HOME') or Path.home() / '.hermes')
    return Path(os.environ.get('OPENCLAW_STATE_DIR') or Path.home() / '.openclaw')


def snapshot_root():
    return Path(os.environ.get('NETCLAW_UPGRADE_SNAPSHOTS') or Path.home() / '.local/share/netclaw/upgrade')


def write_private(path, value):
    path = Path(path)
    data = (json.dumps(value, indent=1, sort_keys=True) + '\n').encode()
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    os.replace(tmp, path)


def git(source, *args, check=True):
    out = subprocess.run(['git', '-C', str(source), *args], capture_output=True, text=True, timeout=60)
    if check and out.returncode:
        raise Refused('git_failed', (out.stderr or out.stdout).strip()[-200:])
    return out.stdout.strip() if out.returncode == 0 else None


def is_git(source):
    return git(source, 'rev-parse', '--is-inside-work-tree', check=False) == 'true'


def source_version(source, commit=None):
    if commit:
        text = git(source, 'show', f'{commit}:VERSION', check=False)
    else:
        file = Path(source) / 'VERSION'
        text = file.read_text() if file.is_file() else None
    return parse_version(text) if text else None


def fmt(version):
    return '.'.join(map(str, version)) if version else None


def check_home(home):
    """The state home must be a real directory owned by this user and not writable by others."""
    try:
        info = os.lstat(home)
    except FileNotFoundError:
        raise Refused('home_missing', str(home)) from None
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise Refused('unsafe_permissions', str(home))


def tree_bytes(home):
    total = 0
    for root, dirs, files in os.walk(home, followlinks=False):
        for name in files:
            try:
                info = os.lstat(os.path.join(root, name))
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode):
                total += info.st_size
    return total


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


# ---------------------------------------------------------------- record counts

def sqlite_counts(path):
    counts = {}
    try:
        db = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=5)
    except sqlite3.Error:
        return None
    try:
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' "
                                           "AND name NOT LIKE 'sqlite_%'")]
        for table in tables:
            counts[table] = db.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
    except sqlite3.DatabaseError:
        return None
    finally:
        db.close()
    return counts


def is_sqlite(path):
    try:
        with open(path, 'rb') as stream:
            return stream.read(16) == b'SQLite format 3\x00'
    except OSError:
        return False


def record_counts(home):
    """Row counts per SQLite table, lines per JSON-Lines file and commits per git repository.

    These cover conversations (session JSON-Lines), memory and knowledge (SQLite registries),
    audit (federation and HUD audit tables) and GAIT (git history). Paths are relative to home.
    """
    home = Path(home)
    counts = {}
    for root, dirs, files in os.walk(home, followlinks=False):
        root_path = Path(root)
        if (root_path / 'HEAD').is_file() and (root_path / 'objects').is_dir():
            commits = git(root_path, 'rev-list', '--all', '--count', check=False)
            if commits is not None:
                counts[f'git:{root_path.relative_to(home)}'] = int(commits)
            dirs[:] = []
            continue
        if '.git' in dirs:
            commits = git(root_path, 'rev-list', '--all', '--count', check=False)
            if commits is not None:
                counts[f'git:{root_path.relative_to(home)}'] = int(commits)
            dirs.remove('.git')
        for name in files:
            path = root_path / name
            rel = str(path.relative_to(home))
            try:
                if not stat.S_ISREG(os.lstat(path).st_mode):
                    continue
            except OSError:
                continue
            if name.endswith('.jsonl'):
                with open(path, 'rb') as stream:
                    counts[f'lines:{rel}'] = sum(1 for _ in stream)
            elif is_sqlite(path):
                tables = sqlite_counts(path)
                if tables is not None:
                    for table, value in tables.items():
                        counts[f'rows:{rel}#{table}'] = value
    return counts


def compare(before, after):
    """Every count present before must still be present and not smaller after."""
    return sorted(key for key, value in before.items() if after.get(key, -1) < value)


# ---------------------------------------------------------------- install record

def record_path(home):
    return Path(home) / RECORD


def load_record(home):
    path = record_path(home)
    if not path.exists():
        return None
    return json.loads(path.read_text())


def save_record(home, record):
    write_private(record_path(home), record)


def detect(home, from_source=None, from_commit=None):
    """Describe the current install: the record if there is one, else what the 1.x checkout shows."""
    record = load_record(home)
    if record and not from_source and not from_commit:
        return record
    source = Path(from_source or (record or {}).get('source', {}).get('path') or TOOL_SOURCE).resolve()
    commit = from_commit
    version = None
    if is_git(source):
        head = git(source, 'rev-parse', 'HEAD')
        if commit:
            version = source_version(source, commit)
        else:
            version = source_version(source)
            commit = head
            # In place after `git pull`: this tree is already the new version; the reflog knows the old one.
            if source == TOOL_SOURCE.resolve() and version and version[0] >= 2:
                previous = git(source, 'rev-parse', '--verify', '-q', 'HEAD@{1}', check=False)
                old = source_version(source, previous) if previous else None
                if old and old[0] < 2:
                    commit, version = previous, old
                else:
                    raise Refused('from_version_unknown',
                                  'pass --from-commit with the commit you upgraded from')
    else:
        version = source_version(source)
    components = Path(home) / 'netclaw-components.conf'
    kind = 'hermes' if os.environ.get('NETCLAW_RUNTIME') == 'hermes' or (Path(home) / 'config.yaml').exists() \
        and not (Path(home) / 'openclaw.json').exists() else 'openclaw'
    base = record or {'schemaVersion': 1, 'role': 'focused', 'multi_user': False, 'history': [], 'pending': None}
    base.update({'version': fmt(version), 'runtime_kind': base.get('runtime_kind') or kind,
                 'source': {'path': str(source), 'ref': None, 'commit': commit},
                 'components': components.read_text().split() if components.exists() else []})
    return base


def homes_of(home, record):
    homes = [Path(home).resolve()]
    border = record.get('border_home')
    if border and Path(border).resolve() not in homes:
        homes.append(Path(border).resolve())
    return homes


# ---------------------------------------------------------------- steps

def fail_injection(step):
    if os.environ.get('NETCLAW_UPGRADE_FAIL_AFTER') == step:
        raise StepFailed(f'injected failure after {step}')


def take_snapshot(record, homes, to_version):
    root = snapshot_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(root, 0o700)
    need = sum(tree_bytes(h) for h in homes)
    if shutil.disk_usage(root).free < need * 1.1 + (64 << 20):
        raise Refused('snapshot_space_insufficient', f'needs {need} bytes in {root}')
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'-{os.getpid()}'
    target = root / stamp
    target.mkdir(mode=0o700)
    entries, counts = [], {}
    for index, home in enumerate(homes):
        dest = target / 'homes' / str(index)
        for current, dirs, files in os.walk(home, followlinks=False):
            rel_dir = Path(current).relative_to(home)
            (dest / rel_dir).mkdir(mode=0o700, parents=True, exist_ok=True)
            for name in files:
                src = Path(current) / name
                info = os.lstat(src)
                rel = rel_dir / name
                if stat.S_ISLNK(info.st_mode):
                    os.symlink(os.readlink(src), dest / rel)
                    entries.append({'home': index, 'path': str(rel), 'link': os.readlink(src)})
                    continue
                if not stat.S_ISREG(info.st_mode):
                    continue   # sockets, fifos: runtime-only
                shutil.copy2(src, dest / rel, follow_symlinks=False)
                entries.append({'home': index, 'path': str(rel), 'sha256': sha256(dest / rel),
                                'bytes': info.st_size, 'mode': stat.S_IMODE(info.st_mode)})
            for name in dirs:
                info = os.lstat(Path(current) / name)
                if stat.S_ISLNK(info.st_mode):
                    os.symlink(os.readlink(Path(current) / name), dest / rel_dir / name)
                    entries.append({'home': index, 'path': str(rel_dir / name),
                                    'link': os.readlink(Path(current) / name)})
            dirs[:] = [d for d in dirs if not os.path.islink(Path(current) / d)]
        counts[str(index)] = record_counts(home)
    manifest = {'schemaVersion': 1, 'from': record.get('version'), 'to': to_version,
                'created_at': int(time.time()), 'homes': [str(h) for h in homes],
                'source': record.get('source'), 'counts': counts, 'entries': entries}
    write_private(target / 'manifest.json', manifest)
    return stamp


def load_manifest(stamp):
    path = snapshot_root() / stamp / 'manifest.json'
    if not path.is_file():
        raise Refused('snapshot_missing', stamp)
    return json.loads(path.read_text())


def verify_snapshot(stamp, manifest):
    base = snapshot_root() / stamp / 'homes'
    for entry in manifest['entries']:
        path = base / str(entry['home']) / entry['path']
        if 'link' in entry:
            if not os.path.islink(path) or os.readlink(path) != entry['link']:
                raise Refused('snapshot_corrupt', entry['path'])
        elif not path.is_file() or sha256(path) != entry['sha256']:
            raise Refused('snapshot_corrupt', entry['path'])


def migrate(homes, to_source):
    """Open each store with the target code so its schema migrations run; then check integrity."""
    package = Path(to_source) / 'mcp-servers/protocol-mcp'
    if not package.is_dir():   # the target tree is this tool's tree in every supported layout
        package = TOOL_SOURCE / 'mcp-servers/protocol-mcp'
    script = (
        'import sys, pathlib\n'
        f'sys.path.insert(0, {str(package)!r})\n'
        'from bgp.federation.manager import FederationManager\n'
        'for home in sys.argv[1:]:\n'
        '    n2n = pathlib.Path(home) / "n2n"\n'
        '    if (n2n / "federation.db").exists():\n'
        '        FederationManager(base_dir=str(n2n)).close()\n'
    )
    out = subprocess.run([sys.executable, '-I', '-B', '-c', script, *map(str, homes)],
                         capture_output=True, text=True, timeout=300)
    if out.returncode:
        raise StepFailed('migration failed: ' + (out.stderr.strip().splitlines() or ['?'])[-1][:300])
    for home in homes:
        for current, _, files in os.walk(home):
            for name in files:
                path = Path(current) / name
                if path.is_file() and not path.is_symlink() and is_sqlite(path):
                    db = sqlite3.connect(f'file:{path}?mode=ro', uri=True, timeout=5)
                    try:
                        result = db.execute('PRAGMA quick_check').fetchone()[0]
                    finally:
                        db.close()
                    if result != 'ok':
                        raise StepFailed(f'integrity check failed: {path.relative_to(home)}')


def switch_source(record, to_source, to_ref):
    source = record['source']
    if Path(source['path']).resolve() == Path(to_source).resolve():
        if to_ref:   # in place, explicit target ref
            if git(to_source, 'status', '--porcelain', check=False):
                raise Refused('dirty_checkout', str(to_source))
            git(to_source, 'checkout', '--detach', to_ref)
    record['active_source'] = {'path': str(Path(to_source).resolve()),
                               'commit': git(to_source, 'rev-parse', 'HEAD', check=False)}


def run_steps(home, record, start_index):
    pending = record['pending']
    homes = [Path(h) for h in pending['homes']]
    for index in range(start_index, len(STEPS)):
        step = STEPS[index]
        if step == 'snapshot':
            pending['snapshot'] = take_snapshot(record, homes, pending['to'])
        elif step == 'switch_source':
            switch_source(record, pending['to_source'], pending.get('to_ref'))
        elif step == 'migrate':
            migrate(homes, pending['to_source'])
        elif step == 'verify':
            manifest = load_manifest(pending['snapshot'])
            lost = []
            for i, h in enumerate(homes):
                lost += [f'{h}:{key}' for key in compare(manifest['counts'][str(i)], record_counts(h))]
            if lost:
                raise StepFailed('records decreased: ' + ', '.join(lost[:5]))
        elif step == 'finalize':
            record['history'].append({'from': record.get('version'), 'to': pending['to'], 'at': int(time.time()),
                                      'snapshot': pending['snapshot'], 'outcome': 'upgraded'})
            record['previous'] = {'version': record.get('version'), 'source': record['source']}
            record['version'] = pending['to']
            record['source'] = {'path': pending['to_source'], 'ref': pending.get('to_ref'),
                                'commit': record.get('active_source', {}).get('commit')}
            record['pending'] = None
            save_record(home, record)
            return
        pending['step'] = step
        save_record(home, record)
        fail_injection(step)


# ---------------------------------------------------------------- commands

def cmd_status(args):
    home = Path(args.home)
    record = load_record(home)
    if record:
        emit({'record': record})
    else:
        try:
            emit({'record': None, 'detected': detect(home)})
        except Refused as error:
            emit({'record': None, 'detected': None, 'refused': error.code})
    return 0


def prepare(args, write):
    home = Path(args.home)
    check_home(home)
    record = load_record(home)
    if record and record.get('pending'):
        raise Refused('pending_upgrade', 'use resume or rollback')
    record = detect(home, args.from_source, args.from_commit)
    version = parse_version(record.get('version') or '')
    if not version or version < MINIMUM:
        raise Refused('unsupported_source_version',
                      f'found {record.get("version")}; upgrade to 1.12.0 or later with that line\'s '
                      'own instructions first, then run this tool')
    to_source = Path(args.to or TOOL_SOURCE).resolve()
    to_version = source_version(to_source)
    if not to_version or to_version <= version:
        raise Refused('not_an_upgrade', f'{fmt(version)} -> {fmt(to_version)}')
    homes = homes_of(home, record)
    for extra in homes[1:]:
        check_home(extra)
    return home, record, homes, to_source, to_version


def cmd_plan(args):
    home, record, homes, to_source, to_version = prepare(args, write=False)
    emit({'plan': {'from': record['version'], 'to': fmt(to_version), 'from_source': record['source'],
                   'to_source': str(to_source), 'steps': list(STEPS),
                   'snapshot_root': str(snapshot_root()),
                   'homes': [{'path': str(h), 'bytes': tree_bytes(h)} for h in homes]}})
    return 0


def cmd_upgrade(args):
    home, record, homes, to_source, to_version = prepare(args, write=True)
    if not args.yes:
        if not sys.stdin.isatty():
            raise Refused('confirmation_required', 'pass --yes')
        answer = input(f'Upgrade {record["version"]} -> {fmt(to_version)} ({home})? [y/N] ')
        if answer.strip().lower() not in ('y', 'yes'):
            raise Refused('confirmation_required')
    record['pending'] = {'id': f'{int(time.time())}-{os.getpid()}', 'from': record['version'],
                         'to': fmt(to_version), 'to_source': str(to_source), 'to_ref': args.to_ref,
                         'homes': [str(h) for h in homes], 'step': None, 'snapshot': None,
                         'started_at': int(time.time())}
    save_record(home, record)
    try:
        run_steps(home, record, 0)
    except StepFailed as error:
        emit({'error': 'step_failed', 'step': STEPS[_next(record)], 'detail': str(error),
              'next': ['netclaw-upgrade.py resume', 'netclaw-upgrade.py rollback']})
        return 1
    emit({'upgraded': {'from': record['previous']['version'], 'to': record['version'],
                       'snapshot': record['history'][-1]['snapshot']}})
    return 0


def _next(record):
    step = (record.get('pending') or {}).get('step')
    return STEPS.index(step) + 1 if step else 0


def cmd_resume(args):
    home = Path(args.home)
    record = load_record(home)
    if not record or not record.get('pending'):
        raise Refused('no_pending_upgrade')
    try:
        run_steps(home, record, _next(record))
    except StepFailed as error:
        emit({'error': 'step_failed', 'step': STEPS[_next(record)], 'detail': str(error),
              'next': ['netclaw-upgrade.py resume', 'netclaw-upgrade.py rollback']})
        return 1
    emit({'upgraded': {'from': record['previous']['version'], 'to': record['version'],
                       'snapshot': record['history'][-1]['snapshot']}})
    return 0


def cmd_rollback(args):
    home = Path(args.home)
    record = load_record(home)
    if not record:
        raise Refused('no_install_record')
    pending = record.get('pending')
    stamp = args.snapshot or (pending or {}).get('snapshot') or \
        next((h['snapshot'] for h in reversed(record.get('history', [])) if h.get('outcome') == 'upgraded'), None)
    if not stamp:
        if pending:   # interrupted before the snapshot completed: nothing was changed yet
            record['pending'] = None
            save_record(home, record)
            emit({'rolled_back': {'to': record['version'], 'restored': False}})
            return 0
        raise Refused('snapshot_missing')
    manifest = load_manifest(stamp)
    verify_snapshot(stamp, manifest)
    previous_source = manifest['source']
    base = snapshot_root() / stamp / 'homes'
    stamp_now = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    for index, target in enumerate(manifest['homes']):
        target = Path(target)
        aside = target.with_name(target.name + f'.pre-rollback-{stamp_now}')
        if target.exists():
            os.rename(target, aside)
        shutil.copytree(base / str(index), target, symlinks=True)
        os.chmod(target, 0o700)
    # Return to the previous source.
    if previous_source and is_git(previous_source['path']):
        active = Path(previous_source['path'])
        current = git(active, 'rev-parse', 'HEAD', check=False)
        if previous_source.get('commit') and current != previous_source['commit']:
            if git(active, 'status', '--porcelain', check=False):
                raise Refused('dirty_checkout', str(active))
            git(active, 'checkout', '--detach', previous_source['commit'])
    restored = load_record(home) or {'schemaVersion': 1, 'history': [], 'pending': None}
    lost = []
    for index, target in enumerate(manifest['homes']):
        lost += [f'{target}:{k}' for k in compare(manifest['counts'][str(index)], record_counts(target))]
    history = record.get('history', [])
    history.append({'from': record.get('version') if not pending else pending['to'], 'to': manifest['from'],
                    'at': int(time.time()), 'snapshot': stamp, 'outcome': 'rolled-back'})
    restored.update({'version': manifest['from'], 'source': previous_source, 'pending': None,
                     'history': history})
    restored.setdefault('schemaVersion', 1)
    save_record(home, restored)
    if lost:
        emit({'error': 'rollback_verify_failed', 'lost': lost[:10]})
        return 1
    emit({'rolled_back': {'to': manifest['from'], 'snapshot': stamp, 'restored': True,
                          'set_aside': [str(Path(t).with_name(Path(t).name + f'.pre-rollback-{stamp_now}'))
                                        for t in manifest['homes']]}})
    return 0


def cmd_record(args):
    home = Path(args.home)
    check_home(home)
    record = load_record(home)
    if not record:
        try:
            record = detect(home)
        except Refused:
            record = {'schemaVersion': 1, 'version': fmt(source_version(TOOL_SOURCE)), 'history': [],
                      'pending': None, 'source': {'path': str(TOOL_SOURCE), 'ref': None,
                                                  'commit': git(TOOL_SOURCE, 'rev-parse', 'HEAD', check=False)}}
    if args.role:
        record['role'] = args.role
    if args.multi_user:
        record['multi_user'] = True
    if args.border_home:
        record['border_home'] = str(Path(args.border_home).resolve())
    if args.runtime_kind:
        record['runtime_kind'] = args.runtime_kind
    record.setdefault('role', 'focused')
    record.setdefault('multi_user', False)
    save_record(home, record)
    emit({'record': record})
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--home', default=str(default_home()))
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('status')
    for name in ('plan', 'upgrade'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--from-source')
        cmd.add_argument('--from-commit')
        cmd.add_argument('--to', help='the 2.0 checkout (default: this tool\'s checkout)')
        cmd.add_argument('--to-ref', help='in place: check out this ref in the checkout first')
        if name == 'upgrade':
            cmd.add_argument('--yes', action='store_true')
    sub.add_parser('resume')
    sub.add_parser('rollback').add_argument('--snapshot')
    rec = sub.add_parser('record')
    rec.add_argument('--role', choices=('focused', 'border', 'member'))
    rec.add_argument('--multi-user', action='store_true')
    rec.add_argument('--border-home')
    rec.add_argument('--runtime-kind', choices=('openclaw', 'hermes'))
    args = parser.parse_args(argv)
    args.home = str(Path(args.home).expanduser().absolute())
    handlers = {'status': cmd_status, 'plan': cmd_plan, 'upgrade': cmd_upgrade, 'resume': cmd_resume,
                'rollback': cmd_rollback, 'record': cmd_record}
    try:
        return handlers[args.command](args)
    except Refused as error:
        emit({'refused': error.code, 'detail': error.detail})
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
