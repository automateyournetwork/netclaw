"""Spec 255 (issue #472: AC23, AC24): a non-mutating preview, and rollback that restores the previous
service configuration without losing or replaying audit records, security decisions, claims, approvals or
uncertain operations. Real Border and member stores from spec 250's fixture; the adoption tool reads them
read-only and never snapshots or restores them."""
import hashlib
import importlib.util
import json
import os
import sqlite3
import subprocess
from pathlib import Path

import pytest

import test_protected_analysis_service_250 as base
from bgp.federation import protected_analysis as pa
from bgp.federation.protected_analysis_service import GrantStore

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('adopt255', ROOT / 'scripts/enterprise/enterprise-adopt.py')
ad = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ad)


def tree_digest(path):
    digest = hashlib.sha256()
    for item in sorted(Path(path).rglob('*')):
        digest.update(str(item.relative_to(path)).encode())
        if item.is_file():
            digest.update(item.read_bytes())
            digest.update(str(item.stat().st_mtime_ns).encode())
    return digest.hexdigest()


def gait_repo(path):
    path.mkdir(parents=True)
    for args in (['init', '-q'], ['config', 'user.email', 'gait@example.invalid'], ['config', 'user.name', 'gait'],
                 ['commit', '-q', '--allow-empty', '-m', 'genesis']):
        subprocess.run(['git', '-C', str(path), *args], check=True, capture_output=True)
    return path


def commit(path, message):
    subprocess.run(['git', '-C', str(path), 'commit', '-q', '--allow-empty', '-m', message], check=True, capture_output=True)


def test_rollback_keeps_every_record_and_replays_nothing(tmp_path):
    async def body(w):
        home = tmp_path / 'home'
        home.mkdir()
        (home / 'openclaw.json').write_text('{"agents": "before"}')
        evidence = tmp_path / 'pilot.md'
        evidence.write_text('pilot accepted')
        db = Path(w.border.manager.db_path)
        gait = gait_repo(tmp_path / 'gait')
        where = {'db': db, 'gait': gait}
        # Before promotion: a completed analysis, one with an unknown step, and one left uncertain at the Border.
        grant = await w.grant('alice')
        done = await w.run('alice', grant['grant_id'])
        w.lose_step = 2
        unknown = await w.run('alice', grant['grant_id'])
        w.lose_step = None
        transport = w.border.transport

        async def lost_submit(member, method, params):
            if method == 'execution/submit':
                raise ConnectionError('submit reply lost')
            return await transport(member, method, params)
        w.border.transport = lost_submit
        prepared = await w.prepare('alice', grant['grant_id'])
        uncertain = await w.approve('alice', prepared)
        w.border.transport = transport
        assert done['state'] == 'completed' and unknown['state'] == 'failed' and uncertain['state'] == 'reconciliation_required'

        before_preview = tree_digest(home)
        plan = ad.preview(home, target=1, **where)
        assert plan['mutates'] is False and plan['problems'] == [] and plan['snapshots'] == ['openclaw.json']
        assert tree_digest(home) == before_preview                      # AC23: the preview changed nothing
        state = ad.promote(home, 1, evidence, **where)
        recorded = state['history'][0]['records']
        assert 'border:' + uncertain['operation_id'] in recorded['federation_db']['uncertain']
        assert recorded['federation_db']['analysis_audit']['seq'] >= 0 and recorded['gait']

        # Stage 1 activity: the configuration changes, more analyses run, the audit and GAIT grow.
        (home / 'openclaw.json').write_text('{"agents": "after"}')
        await w.grant('bob')
        await w.run('alice', grant['grant_id'])
        commit(gait, 'stage 1 record')
        records = w.border.analysis_border.grants.audit_records()
        member_rows = w.member.store.get('member', unknown['operation_id'])
        reads = list(w.reads)
        db_before = hashlib.sha256(db.read_bytes()).hexdigest()

        preview = ad.preview(home, rollback_=True, **where)
        assert preview['problems'] == [] and preview['restores'] == ['openclaw.json'] and preview['changed_since'] == {'openclaw.json': True}
        state = ad.rollback(home, **where)
        # AC24: configuration restored; the history is append-only; the records were not touched.
        assert (home / 'openclaw.json').read_text() == '{"agents": "before"}' and state['stage'] == 0
        assert state['history'][0]['rolled_back'] and state['history'][1]['rollback_of'] == '0001'
        assert hashlib.sha256(db.read_bytes()).hexdigest() == db_before
        after = w.border.analysis_border.grants.audit_records()
        assert after == records and GrantStore.verify_audit(after)
        assert w.border.store.get('border', uncertain['operation_id'])['state'] == 'reconciliation_required'
        assert w.member.store.get('member', unknown['operation_id']) == member_rows
        # Nothing is replayed: the unknown step stays refused, and the uncertain operation is not resubmitted.
        ledger = pa.StepLedger(w.member.executor.state / 'steps.sqlite')
        with pytest.raises(pa.AnalysisRefused, match='prior_step_outcome_unknown'):
            ledger.claim(unknown['operation_id'], 'subnet_calculator', {'cidr': '10.99.0.0/24'}, pa.CALCULATOR, 6)
        ledger.close()
        again = await w.settle('alice', uncertain['operation_id'])
        assert again['state'] == 'reconciliation_required' and w.reads == reads
        assert w.member.store.get('member', uncertain['operation_id']) is None
        # The adoption can be resumed.
        assert ad.promote(home, 1, evidence, **where)['stage'] == 1
    base.scenario(tmp_path, body)


def make_db(path, audit=2, uncertain=('op-1',)):
    conn = sqlite3.connect(path)
    conn.execute('CREATE TABLE analysis_audit(seq INTEGER PRIMARY KEY, hash TEXT)')
    conn.execute('CREATE TABLE protected_operation(side TEXT, operation_id TEXT, state TEXT)')
    for seq in range(audit):
        conn.execute('INSERT INTO analysis_audit VALUES(?,?)', (seq, 'h%d' % seq))
    for op in uncertain:
        conn.execute("INSERT INTO protected_operation VALUES('border', ?, 'reconciliation_required')", (op,))
    conn.commit()
    conn.close()


@pytest.fixture
def adopted(tmp_path):
    home = tmp_path / 'home'
    home.mkdir()
    (home / 'openclaw.json').write_text('{"v": 1}')
    db, gait = tmp_path / 'federation.db', gait_repo(tmp_path / 'gait')
    make_db(db)
    evidence = tmp_path / 'e.md'
    evidence.write_text('ok')
    ad.promote(home, 1, evidence, db=db, gait=gait)
    (home / 'openclaw.json').write_text('{"v": 2}')
    return home, db, gait


def refused(home, db, gait, fragment):
    with pytest.raises(ad.AdoptError, match=fragment):
        ad.rollback(home, db=db, gait=gait)
    assert (home / 'openclaw.json').read_text() == '{"v": 2}'          # nothing restored
    assert ad.load_state(home)['stage'] == 1


def test_lost_audit_records_refuse_the_rollback(adopted):
    home, db, gait = adopted
    conn = sqlite3.connect(db)
    conn.execute('DELETE FROM analysis_audit WHERE seq=1')
    conn.commit(); conn.close()
    refused(home, db, gait, 'audit records were lost')


def test_rewritten_audit_records_refuse_the_rollback(adopted):
    home, db, gait = adopted
    conn = sqlite3.connect(db)
    conn.execute("UPDATE analysis_audit SET hash='forged' WHERE seq=1")
    conn.commit(); conn.close()
    refused(home, db, gait, 'lost or rewritten')


def test_a_missing_uncertain_operation_refuses_the_rollback(adopted):
    home, db, gait = adopted
    conn = sqlite3.connect(db)
    conn.execute("DELETE FROM protected_operation WHERE operation_id='op-1'")
    conn.commit(); conn.close()
    refused(home, db, gait, 'uncertain outcome are missing')


def test_resolved_uncertain_operations_and_new_records_are_fine(adopted):
    home, db, gait = adopted
    conn = sqlite3.connect(db)
    conn.execute("UPDATE protected_operation SET state='completed' WHERE operation_id='op-1'")
    conn.execute("INSERT INTO analysis_audit VALUES(2, 'h2')")
    conn.commit(); conn.close()
    commit(gait, 'more')
    assert ad.rollback(home, db=db, gait=gait)['stage'] == 0


def test_rewritten_gait_history_refuses_the_rollback(adopted):
    home, db, gait = adopted
    subprocess.run(['git', '-C', str(gait), 'commit', '-q', '--amend', '--allow-empty', '-m', 'rewritten'], check=True, capture_output=True)
    refused(home, db, gait, 'GAIT history was rewritten')


def test_a_snapshot_never_carries_records(adopted):
    home, db, gait = adopted
    snap = home / 'enterprise-adoption/snapshots/0001'
    (snap / 'n2n').mkdir()
    manifest = json.loads((snap / 'manifest.json').read_text())
    (snap / 'n2n/federation.db').write_bytes(b'old')
    manifest['files']['n2n/federation.db'] = hashlib.sha256(b'old').hexdigest()
    (snap / 'manifest.json').write_text(json.dumps(manifest))
    refused(home, db, gait, 'may not contain security records')


def test_preview_is_read_only_and_reports_problems(adopted):
    home, db, gait = adopted
    before = tree_digest(home)
    plan = ad.preview(home, rollback_=True, db=db, gait=gait)
    assert plan['action'] == 'rollback' and plan['to'] == 0 and plan['problems'] == []
    conn = sqlite3.connect(db)
    conn.execute('DELETE FROM analysis_audit')
    conn.commit(); conn.close()
    assert ad.preview(home, rollback_=True, db=db, gait=gait)['problems']
    assert ad.preview(home, target=3, db=db, gait=gait)['problems'][0] == 'promote one stage at a time'
    assert tree_digest(home) == before
    assert os.stat(home / 'enterprise-adoption/state.json').st_mode & 0o777 == 0o600
