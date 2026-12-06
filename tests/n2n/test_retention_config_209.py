"""Spec 209 T026/T027 / FR-016, FR-017, A-15: the shared retention policy.

One owner-private `retention.json` sets every store's retention. A missing file
means 90 days with audit exported first. An invalid file prunes nothing and
raises `retention_config_invalid`. `audit.export: none` is valid and only turns
off audit pruning. The admin-only `owner.retention_status` reports the policy,
the last purge per store, the watermark and the alarms.
"""
import asyncio
import json
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

from bgp.federation import retention
from bgp.federation.protected_contract import ProtectedError, decode, encode
from bgp.federation.protected_owner import OwnerAuthority, write_private
from bgp.federation.protected_service import OperatorBridge, account_request

ROOT = Path(__file__).resolve().parents[2]
NOW = 1_900_000_000_000


def state(tmp_path):
    path = tmp_path / 'netclaw-federation'
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def put(path, value, mode=0o600):
    raw = value if isinstance(value, str) else json.dumps(value)
    target = path / retention.FILE_NAME
    target.write_text(raw)
    target.chmod(mode)
    return target


def policy(**days):
    return {'schemaVersion': 1, 'days': {s: days.get(s, 90) for s in retention.STORES}, 'audit': {'export': 'directory'}}


# ---- parsing ---------------------------------------------------------------------------------

def test_a_missing_file_means_ninety_days_and_a_private_archive(tmp_path):
    s = state(tmp_path)
    p = retention.load(s)
    assert p.days == {store: 90 for store in retention.STORES} and p.source == 'default'
    assert p.export == 'directory' and p.directory == s / 'audit-archive'
    assert retention.evaluate(s) == (p, [])


def test_a_valid_file_sets_each_store_and_export_none_is_valid(tmp_path):
    s = state(tmp_path)
    put(s, policy(conversations=30, memory=14, audit=365, knowledge=180))
    p = retention.load(s)
    assert p.days == {'conversations': 30, 'memory': 14, 'audit': 365, 'knowledge': 180} and p.source == 'file'
    assert p.directory == s / 'audit-archive'
    put(s, dict(policy(audit=7), audit={'export': 'none'}))
    p = retention.load(s)
    assert p.export == 'none' and p.directory is None
    assert retention.evaluate(s)[1] == ['audit_export_disabled']
    cut = retention.cutoffs(p, NOW)
    assert cut['audit'] is None and cut['memory'] == NOW - 90 * retention.DAY_MS


def test_the_digest_ignores_where_the_policy_came_from(tmp_path):
    s = state(tmp_path)
    default = retention.load(s)
    put(s, policy())
    assert retention.load(s).digest == default.digest
    put(s, policy(memory=30))
    assert retention.load(s).digest != default.digest


@pytest.mark.parametrize('bad', [
    policy(memory=0), policy(memory=3651), policy(audit=6), policy(memory=True), policy(memory=30.0),
    policy(memory='30'),
    dict(policy(), schemaVersion=2), dict(policy(), extra=1),
    {'schemaVersion': 1, 'days': {'memory': 90}, 'audit': {'export': 'directory'}},
    dict(policy(), audit={'export': 'none', 'directory': '/tmp'}),
    dict(policy(), audit={'export': 'siem'}),
    dict(policy(), audit={'export': 'directory', 'directory': 'relative/path'}),
    dict(policy(), audit={'export': 'directory', 'other': 1}),
    '{"schemaVersion":1,"schemaVersion":1,"days":{},"audit":{}}',
    'not json',
])
def test_schema_and_bounds_failures_are_invalid(tmp_path, bad):
    s = state(tmp_path)
    put(s, bad)
    with pytest.raises(retention.RetentionConfigInvalid):
        retention.load(s)
    assert retention.evaluate(s) == (None, ['retention_config_invalid'])


def test_unsafe_files_and_export_directories_are_invalid(tmp_path):
    s = state(tmp_path)
    put(s, policy(), mode=0o644)
    with pytest.raises(retention.RetentionConfigInvalid, match='owner-private'):
        retention.load(s)
    (s / retention.FILE_NAME).unlink()
    real = tmp_path / 'elsewhere.json'
    real.write_text(json.dumps(policy())); real.chmod(0o600)
    (s / retention.FILE_NAME).symlink_to(real)
    with pytest.raises(retention.RetentionConfigInvalid, match='regular file'):
        retention.load(s)
    (s / retention.FILE_NAME).unlink()
    os.link(real, s / retention.FILE_NAME)
    with pytest.raises(retention.RetentionConfigInvalid):
        retention.load(s)
    (s / retention.FILE_NAME).unlink()
    put(s, ' ' * 5000)
    with pytest.raises(retention.RetentionConfigInvalid):
        retention.load(s)
    shared = tmp_path / 'shared-archive'
    shared.mkdir(mode=0o755); shared.chmod(0o755)
    put(s, dict(policy(), audit={'export': 'directory', 'directory': str(shared)}))
    with pytest.raises(retention.RetentionConfigInvalid, match='0700'):
        retention.load(s)
    put(s, dict(policy(), audit={'export': 'directory', 'directory': str(tmp_path / 'no' / 'parent')}))
    with pytest.raises(retention.RetentionConfigInvalid, match='parent'):
        retention.load(s)
    private = tmp_path / 'private-archive'
    private.mkdir(mode=0o700)
    put(s, dict(policy(), audit={'export': 'directory', 'directory': str(private)}))
    assert retention.load(s).directory == private


def test_the_writer_validates_and_writes_an_owner_private_file(tmp_path):
    s = state(tmp_path)
    with pytest.raises(retention.RetentionConfigInvalid):
        retention.write(s, policy(audit=3))
    assert not (s / retention.FILE_NAME).exists()
    target = retention.write(s, policy(memory=30))
    assert target.stat().st_mode & 0o777 == 0o600
    assert retention.load(s).days['memory'] == 30
    assert not [p for p in s.iterdir() if p.name.endswith('.tmp')]


def test_the_installer_script_writes_and_shows_the_policy(tmp_path):
    state(tmp_path)
    script = ROOT / 'scripts' / 'retention-config.py'
    def run(*a):
        return subprocess.run([sys.executable, str(script), *a, '--home', str(tmp_path)],
                              capture_output=True, text=True, check=False)
    out = run('write', '--days', '60', '--audit', '400', '--audit-export', 'directory')
    assert out.returncode == 0, out.stderr
    shown = json.loads(run('show').stdout)
    assert shown['policy']['days'] == {'conversations': 60, 'memory': 60, 'audit': 400, 'knowledge': 60}
    assert run('write', '--audit', '2').returncode == 1
    assert json.loads(run('show').stdout)['policy']['days']['audit'] == 400


# ---- scheduler -------------------------------------------------------------------------------

class Recorder:
    def __init__(self, batches=(0,), fail=False):
        self.calls, self.batches, self.fail = [], list(batches), fail

    def __call__(self, cutoff, policy, limit):
        self.calls.append(cutoff)
        if self.fail:
            raise RuntimeError('boom')
        return self.batches.pop(0) if self.batches else 0


def test_an_invalid_config_prunes_nothing_and_raises_the_alarm(tmp_path):
    s = state(tmp_path)
    put(s, policy(memory=0))
    sweeps = {store: Recorder() for store in retention.STORES}
    sweeper = retention.Sweeper(s, sweeps, clock_ms=lambda: NOW)
    assert sweeper.run_once()['alarms'] == ['retention_config_invalid']
    assert all(not r.calls for r in sweeps.values())
    report = sweeper.report()
    assert report['policy'] is None and report['alarms'] == ['retention_config_invalid']
    assert {row['alarm'] for row in report['stores'].values()} == {'retention_config_invalid'}


def test_export_none_skips_only_the_audit_sweep(tmp_path):
    s = state(tmp_path)
    put(s, dict(policy(memory=10), audit={'export': 'none'}))
    sweeps = {store: Recorder() for store in retention.STORES}
    retention.Sweeper(s, sweeps, clock_ms=lambda: NOW).run_once()
    assert sweeps['audit'].calls == []
    assert sweeps['memory'].calls == [NOW - 10 * retention.DAY_MS]
    assert sweeps['conversations'].calls and sweeps['knowledge'].calls


def test_sweeps_run_in_bounded_batches_and_a_failure_does_not_stop_the_others(tmp_path):
    s = state(tmp_path)
    busy = Recorder(batches=(retention.BATCH, retention.BATCH, 7))
    sweeps = {'conversations': Recorder(fail=True), 'memory': busy}
    sweeper = retention.Sweeper(s, sweeps, clock_ms=lambda: NOW)
    result = sweeper.run_once()
    assert len(busy.calls) == 3 and result['removed']['memory'] == 2 * retention.BATCH + 7
    assert result['alarms'] == ['retention_sweep_failed']
    report = sweeper.report()
    assert report['stores']['memory'] == {'last_ms': NOW, 'removed': 2 * retention.BATCH + 7, 'alarm': None}
    assert report['stores']['conversations']['alarm'] == 'retention_sweep_failed'
    endless = Recorder(batches=[retention.BATCH] * 1000)
    retention.Sweeper(s, {'memory': endless}, clock_ms=lambda: NOW).run_once()
    assert len(endless.calls) == retention.MAX_BATCHES


def test_only_the_leader_runs_a_group_pass(tmp_path):
    s = state(tmp_path)
    leader = [False]
    sweep = Recorder()
    sweeper = retention.group_sweep(s, lambda: leader[0], {'memory': sweep}, clock_ms=lambda: NOW)
    assert sweeper.run_once() == {'skipped': 'not_leader'} and sweep.calls == []
    leader[0] = True
    sweeper.run_once()
    assert sweep.calls == [NOW - 90 * retention.DAY_MS]


def test_the_scheduler_loop_survives_a_failing_pass(tmp_path):
    s = state(tmp_path)
    sweeper = retention.Sweeper(s, {'memory': Recorder()}, clock_ms=lambda: NOW)
    passes = []
    sweeper.run_once = lambda: passes.append(1) or (_ for _ in ()).throw(RuntimeError('x'))

    async def run():
        task = asyncio.create_task(sweeper.run(interval_s=0.01))
        await asyncio.sleep(0.05)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(run())
    assert len(passes) >= 2 and 'retention_sweep_failed' in sweeper.alarms


# ---- standalone status and the admin RPC -----------------------------------------------------

@pytest.fixture
def owner(tmp_path):
    s = state(tmp_path)
    authority = OwnerAuthority(s, str(uuid.uuid4()), clock_ms=lambda: NOW)
    secret = secrets.token_urlsafe()
    authority.local.bootstrap('first', 'Owner', secret)
    admin = authority.local.authenticate('first', secret)
    password = secrets.token_urlsafe()
    account_request(authority, 'owner.manage', {'cookie': admin['cookie'], 'csrf_token': admin['csrf_token'],
                    'change': {'action': 'add', 'name': 'second', 'display': 'Engineer', 'admin': False,
                               'password': password}})
    operator = authority.local.authenticate('second', password)
    return SimpleNamespace(authority=authority, admin=admin, operator=operator, state=s)


def test_standalone_status_persists_in_the_owner_database(owner):
    sweeper = retention.standalone_sweep(owner.authority, {'memory': Recorder(batches=(3,))}, clock_ms=lambda: NOW)
    sweeper.run_once()
    again = retention.standalone_sweep(owner.authority)
    assert again.report()['stores'] == {'memory': {'last_ms': NOW, 'removed': 3, 'alarm': None}}
    assert owner.authority.local.require_administrator(owner.admin['cookie'])['roles'] == ['owner']
    with pytest.raises(ProtectedError, match='administrator_required'):
        owner.authority.local.require_administrator(owner.operator['cookie'])


@pytest.mark.asyncio
async def test_owner_retention_status_is_admin_only_over_the_bridge(owner):
    token = secrets.token_urlsafe(32)
    write_private(owner.state / 'protected-operator.env', ('NETCLAW_PROTECTED_OPERATOR_TOKEN=' + token + '\n').encode())
    sweeper = retention.standalone_sweep(owner.authority, {'memory': Recorder(batches=(5,))}, clock_ms=lambda: NOW)
    sweeper.run_once()
    service = SimpleNamespace(owner=owner.authority, open_lab=False, role='border', retention=sweeper)
    bridge = OperatorBridge(service, owner.state, owner.authority.installation_id)
    port = await bridge.start()

    async def post(params):
        reader, writer = await asyncio.open_connection('127.0.0.1', port)
        body = encode({'method': 'owner.retention_status', 'params': params})
        writer.write(('POST /operator HTTP/1.1\r\nHost: localhost\r\nContent-Type: application/json\r\n'
                      f'Authorization: Bearer {token}\r\nContent-Length: {len(body)}\r\n\r\n').encode() + body)
        await writer.drain()
        raw = await reader.read()
        writer.close(); await writer.wait_closed()
        head, payload = raw.split(b'\r\n\r\n', 1)
        return int(head.split()[1]), decode(payload)
    try:
        code, response = await post({'cookie': owner.admin['cookie']})
        assert code == 200, response
        result = response['result']
        assert set(result) == {'policy', 'policy_digest', 'stores', 'watermark', 'alarms'}
        assert result['policy']['days']['memory'] == 90 and result['policy']['source'] == 'default'
        assert result['stores']['memory']['removed'] == 5 and result['alarms'] == []
        code, response = await post({'cookie': owner.operator['cookie']})
        assert code == 403 and response['error']['code'] == 'administrator_required'
        assert (await post({}))[0] == 400
        assert (await post({'cookie': owner.admin['cookie'], 'extra': 1}))[0] == 400
    finally:
        await bridge.close()


# ---- HA administrator check ------------------------------------------------------------------

def test_the_ha_administrator_check_uses_the_quorum_session():
    from test_ha_group_identity_202 import ENGINEER, OWNER, configured
    _store, _nodes, group, _clock, _session, _account = configured()
    session = group[0].authenticate('owner', OWNER)
    assert group[0].require_administrator(session['cookie'])['roles'] == ['owner']
    reader = group[0].authenticate('reader', ENGINEER)
    with pytest.raises(ProtectedError, match='administrator_required'):
        group[0].require_administrator(reader['cookie'])
