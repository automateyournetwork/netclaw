"""Spec 210 T017: netclaw-upgrade.py (contracts/install-record.md).

A scratch 1.x home with every kind of counted record (SQLite rows, session JSON-Lines, a GAIT git
history) is upgraded and rolled back. Covered: the 1.12.0 floor, interruption after every step
followed by resume or rollback, a corrupted snapshot, a decrease in records, permissions, and the
in-place (git pull) layout.
"""
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / 'scripts/netclaw-upgrade.py'
STEPS = ('snapshot', 'switch_source', 'migrate', 'verify')

pytest.importorskip('cryptography')


def git(cwd, *args):
    return subprocess.run(['git', '-C', str(cwd), *args], check=True, capture_output=True, text=True).stdout.strip()


def make_source(path, version):
    path.mkdir(parents=True)
    git(path, 'init', '-q')
    git(path, 'config', 'user.email', 'test@example.invalid')
    git(path, 'config', 'user.name', 'test')
    (path / 'VERSION').write_text(version + '\n')
    git(path, 'add', 'VERSION')
    git(path, 'commit', '-q', '-m', version)
    return path


def make_home(path):
    path.mkdir(mode=0o700, parents=True)
    os.chmod(path, 0o700)
    memory = path / 'memory'
    memory.mkdir()
    db = sqlite3.connect(memory / 'memory.db')
    db.execute('CREATE TABLE facts (id INTEGER PRIMARY KEY, text TEXT)')
    db.executemany('INSERT INTO facts (text) VALUES (?)', [(f'fact {i}',) for i in range(25)])
    db.commit()
    db.close()
    rag = path / 'rag'
    rag.mkdir()
    db = sqlite3.connect(rag / 'rag.db')
    db.execute('CREATE TABLE documents (id INTEGER PRIMARY KEY, title TEXT)')
    db.executemany('INSERT INTO documents (title) VALUES (?)', [(f'doc {i}',) for i in range(7)])
    db.commit()
    db.close()
    sessions = path / 'agents/main/sessions'
    sessions.mkdir(parents=True)
    (sessions / 'one.jsonl').write_text(''.join(json.dumps({'turn': i}) + '\n' for i in range(12)))
    gait = path / 'n2n/gait'
    gait.mkdir(parents=True)
    git(gait, 'init', '-q')
    git(gait, 'config', 'user.email', 'gait@example.invalid')
    git(gait, 'config', 'user.name', 'gait')
    for i in range(3):
        (gait / 'log.txt').write_text(f'entry {i}\n')
        git(gait, 'add', 'log.txt')
        git(gait, 'commit', '-q', '-m', f'entry {i}')
    sys.path.insert(0, str(ROOT / 'mcp-servers/protocol-mcp'))
    from bgp.federation.manager import FederationManager
    FederationManager(base_dir=str(path / 'n2n')).close()
    (path / 'netclaw-components.conf').write_text('core\nn2n\n')
    return path


@pytest.fixture
def world(tmp_path):
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'TMPDIR')}
    env.update(HOME=str(tmp_path), NETCLAW_UPGRADE_SNAPSHOTS=str(tmp_path / 'snapshots'),
               GIT_CONFIG_NOSYSTEM='1')
    home = make_home(tmp_path / 'home')
    old = make_source(tmp_path / 'src-1x', '1.20.0')
    return tmp_path, home, old, env


def tool(env, home, *args):
    out = subprocess.run([sys.executable, '-B', str(TOOL), '--home', str(home), *args], env=env,
                         capture_output=True, text=True, timeout=300)
    try:
        body = json.loads(out.stdout)
    except ValueError:
        body = {'raw': out.stdout, 'stderr': out.stderr}
    return out.returncode, body


def rows(db, table):
    con = sqlite3.connect(db)
    try:
        return con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
    finally:
        con.close()


def test_refuses_versions_older_than_1_12(tmp_path):
    env = {**os.environ, 'HOME': str(tmp_path), 'NETCLAW_UPGRADE_SNAPSHOTS': str(tmp_path / 'snapshots')}
    home = make_home(tmp_path / 'home')
    old = make_source(tmp_path / 'src', '1.11.3')
    code, body = tool(env, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 2 and body['refused'] == 'unsupported_source_version'
    assert '1.12.0' in body['detail']
    assert not (home / 'netclaw-install.json').exists() and not (tmp_path / 'snapshots').exists()


def test_plan_writes_nothing(world):
    tmp_path, home, old, env = world
    code, body = tool(env, home, 'plan', '--from-source', str(old))
    assert code == 0 and body['plan']['from'] == '1.20.0'
    assert body['plan']['steps'] == ['snapshot', 'switch_source', 'migrate', 'verify', 'finalize']
    assert not (home / 'netclaw-install.json').exists() and not (tmp_path / 'snapshots').exists()


def test_upgrade_then_rollback_keeps_every_record(world):
    tmp_path, home, old, env = world
    before = (home / 'memory/memory.db').read_bytes()
    code, body = tool(env, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 0, body
    record = json.loads((home / 'netclaw-install.json').read_text())
    assert record['previous']['version'] == '1.20.0' and record['version'] == (ROOT / 'VERSION').read_text().strip()
    assert record['pending'] is None and record['history'][-1]['outcome'] == 'upgraded'
    assert oct((home / 'netclaw-install.json').stat().st_mode & 0o777) == '0o600'
    snapshot = tmp_path / 'snapshots' / body['upgraded']['snapshot']
    assert oct(snapshot.stat().st_mode & 0o777) == '0o700'
    # Rollback restores the 1.x state and its source, and verifies the counts.
    (home / 'memory/after-upgrade.txt').write_text('2.0 only')
    code, body = tool(env, home, 'rollback')
    assert code == 0 and body['rolled_back']['to'] == '1.20.0', body
    assert (home / 'memory/memory.db').read_bytes() == before
    assert not (home / 'memory/after-upgrade.txt').exists()
    assert rows(home / 'memory/memory.db', 'facts') == 25 and rows(home / 'rag/rag.db', 'documents') == 7
    assert git(home / 'n2n/gait', 'rev-list', '--all', '--count') == '3'
    record = json.loads((home / 'netclaw-install.json').read_text())
    assert record['version'] == '1.20.0' and record['history'][-1]['outcome'] == 'rolled-back'
    # The pre-rollback state is set aside, never deleted.
    assert Path(body['rolled_back']['set_aside'][0], 'memory/after-upgrade.txt').exists()


@pytest.mark.parametrize('step', STEPS)
def test_interrupted_upgrade_resumes(world, step):
    tmp_path, home, old, env = world
    code, body = tool({**env, 'NETCLAW_UPGRADE_FAIL_AFTER': step}, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 1 and body['error'] == 'step_failed'
    assert 'resume' in ' '.join(body['next'])
    code, body = tool(env, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 2 and body['refused'] == 'pending_upgrade'
    code, body = tool(env, home, 'resume')
    assert code == 0, body
    assert json.loads((home / 'netclaw-install.json').read_text())['pending'] is None


@pytest.mark.parametrize('step', STEPS)
def test_interrupted_upgrade_rolls_back(world, step):
    tmp_path, home, old, env = world
    code, _ = tool({**env, 'NETCLAW_UPGRADE_FAIL_AFTER': step}, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 1
    code, body = tool(env, home, 'rollback')
    assert code == 0, body
    assert rows(home / 'memory/memory.db', 'facts') == 25
    record = json.loads((home / 'netclaw-install.json').read_text())
    assert record['pending'] is None and record['version'] == '1.20.0'


def test_corrupted_snapshot_is_refused_and_home_is_untouched(world):
    tmp_path, home, old, env = world
    code, body = tool(env, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 0
    copy = tmp_path / 'snapshots' / body['upgraded']['snapshot'] / 'homes/0/memory/memory.db'
    copy.write_bytes(copy.read_bytes()[:-10] + b'0123456789')
    marker = home / 'memory/after-upgrade.txt'
    marker.write_text('still here')
    code, body = tool(env, home, 'rollback')
    assert code == 2 and body['refused'] == 'snapshot_corrupt'
    assert marker.read_text() == 'still here'


def test_lost_records_fail_verification(world):
    tmp_path, home, old, env = world
    code, _ = tool({**env, 'NETCLAW_UPGRADE_FAIL_AFTER': 'migrate'}, home, 'upgrade', '--from-source', str(old), '--yes')
    assert code == 1
    con = sqlite3.connect(home / 'memory/memory.db')
    con.execute('DELETE FROM facts WHERE id < 5')
    con.commit()
    con.close()
    code, body = tool(env, home, 'resume')
    assert code == 1 and 'records decreased' in body['detail'] and 'facts' in body['detail']
    code, _ = tool(env, home, 'rollback')
    assert code == 0 and rows(home / 'memory/memory.db', 'facts') == 25


def test_unsafe_home_permissions_are_refused(world):
    tmp_path, home, old, env = world
    os.chmod(home, 0o777)
    try:
        code, body = tool(env, home, 'upgrade', '--from-source', str(old), '--yes')
    finally:
        os.chmod(home, 0o700)
    assert code == 2 and body['refused'] == 'unsafe_permissions'


def test_noninteractive_upgrade_needs_yes(world):
    tmp_path, home, old, env = world
    code, body = tool(env, home, 'upgrade', '--from-source', str(old))
    assert code == 2 and body['refused'] == 'confirmation_required'
    assert not (home / 'netclaw-install.json').exists()


def test_in_place_layout_rolls_the_checkout_back(world):
    tmp_path, home, _, env = world
    repo = make_source(tmp_path / 'checkout', '1.20.0')
    first = git(repo, 'rev-parse', 'HEAD')
    (repo / 'VERSION').write_text('9.0.0\n')
    git(repo, 'commit', '-q', '-am', '9.0.0')
    code, body = tool(env, home, 'upgrade', '--from-source', str(repo), '--from-commit', first,
                      '--to', str(repo), '--yes')
    assert code == 0, body
    code, body = tool(env, home, 'rollback')
    assert code == 0, body
    assert git(repo, 'rev-parse', 'HEAD') == first


def test_status_reports_the_record(world):
    tmp_path, home, old, env = world
    code, body = tool(env, home, 'status')
    assert code == 0 and body['record'] is None
    tool(env, home, 'upgrade', '--from-source', str(old), '--yes')
    code, body = tool(env, home, 'status')
    assert code == 0 and body['record']['previous']['version'] == '1.20.0'
