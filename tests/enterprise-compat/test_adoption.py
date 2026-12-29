"""Spec 242: staged adoption gates promotion on evidence and signatures, and rolls back safely."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ad = load('adopt242', 'scripts/enterprise/enterprise-adopt.py')
ec = load('ec242', 'scripts/enterprise/enterprise-compat.py')


@pytest.fixture
def home(tmp_path):
    h = tmp_path / 'home'
    h.mkdir()
    (h / 'openclaw.json').write_text('{"v": 1}')
    return h


@pytest.fixture
def evidence(tmp_path):
    f = tmp_path / 'acceptance.md'
    f.write_text('pilot accepted')
    return f


@pytest.fixture
def signed_root(tmp_path):
    """A copy of the repo registry, signed by a throwaway operator key."""
    pytest.importorskip('cryptography')
    root = tmp_path / 'repo'
    (root / 'config').mkdir(parents=True)
    reg = {'schema_version': 1, 'entries': []}
    (root / 'config/enterprise-qualifications.json').write_text(json.dumps(reg))
    keys = ec.keygen(tmp_path / 'keys')
    return root, reg, tmp_path / 'keys'


def expect(fn, *a, **k):
    with pytest.raises(ad.AdoptError) as e:
        fn(*a, **k)
    return str(e.value)


def test_starts_at_observe(home):
    assert ad.load_state(home) == {'stage': 0, 'history': []}


def test_needs_evidence_and_one_step_at_a_time(home, evidence):
    assert 'evidence' in expect(ad.promote, home, 1, None)
    assert 'evidence' in expect(ad.promote, home, 1, home / 'nope')
    assert 'one stage' in expect(ad.promote, home, 2, evidence)
    assert 'unknown' in expect(ad.promote, home, 9, evidence)


def test_promote_to_pilot_records_evidence_and_snapshots(home, evidence):
    state = ad.promote(home, 1, evidence)
    assert state['stage'] == 1
    h = state['history'][0]
    assert h['evidence_sha256'] == ad.sha256_file(evidence) and h['snapshot'] == '0001'
    snap = home / 'enterprise-adoption/snapshots/0001'
    assert (snap / 'openclaw.json').read_text() == '{"v": 1}'
    assert oct((home / 'enterprise-adoption').stat().st_mode & 0o777) == '0o700'
    assert oct((home / 'enterprise-adoption/state.json').stat().st_mode & 0o777) == '0o600'


def test_shared_stage_requires_a_pinned_signed_registry(home, evidence, signed_root, tmp_path):
    root, reg, keys = signed_root
    ad.promote(home, 1, evidence, root=root)
    assert 'pubkey' in expect(ad.promote, home, 2, evidence, root=root)
    pub = keys / 'enterprise-qualifications.pub.pem'
    assert 'not signed' in expect(ad.promote, home, 2, evidence, pubkey=pub, root=root)
    sig = ec.sign_registry(reg, keys / 'enterprise-qualifications.key.pem')
    (root / 'config/enterprise-qualifications.sig.json').write_text(json.dumps(sig))
    assert ad.promote(home, 2, evidence, pubkey=pub, root=root)['stage'] == 2


def test_wrong_key_or_edited_registry_blocks_promotion(home, evidence, signed_root, tmp_path):
    root, reg, keys = signed_root
    ad.promote(home, 1, evidence, root=root)
    sig = ec.sign_registry(reg, keys / 'enterprise-qualifications.key.pem')
    (root / 'config/enterprise-qualifications.sig.json').write_text(json.dumps(sig))
    other = ec.keygen(tmp_path / 'other') or None
    wrong = tmp_path / 'other/enterprise-qualifications.pub.pem'
    assert 'does not verify' in expect(ad.promote, home, 2, evidence, pubkey=wrong, root=root)
    reg['entries'].append({'id': 'x'})
    (root / 'config/enterprise-qualifications.json').write_text(json.dumps(reg))
    assert 'validate' in expect(ad.promote, home, 2, evidence,
                                pubkey=keys / 'enterprise-qualifications.pub.pem', root=root)
    assert ad.load_state(home)['stage'] == 1


def test_rollback_restores_config_and_stage(home, evidence):
    ad.promote(home, 1, evidence)
    (home / 'openclaw.json').write_text('{"v": 2, "changed": true}')
    state = ad.rollback(home)
    # Spec 255: the adoption history is append-only; the promotion is marked and the rollback recorded.
    assert state['stage'] == 0 and state['history'][0]['rolled_back'] is True
    assert {k: state['history'][1][k] for k in ('rollback_of', 'from', 'to')} == {'rollback_of': '0001', 'from': 1, 'to': 0}
    assert 'nothing' in expect(ad.rollback, home)
    assert (home / 'openclaw.json').read_text() == '{"v": 1}'


def test_rollback_refuses_altered_or_missing_snapshot(home, evidence):
    ad.promote(home, 1, evidence)
    snap = home / 'enterprise-adoption/snapshots/0001'
    (snap / 'openclaw.json').write_text('{"tampered": true}')
    (home / 'openclaw.json').write_text('{"v": 2}')
    assert 'altered' in expect(ad.rollback, home)
    assert (home / 'openclaw.json').read_text() == '{"v": 2}'        # nothing was restored
    shutil.rmtree(snap)
    assert 'missing' in expect(ad.rollback, home)
    assert ad.load_state(home)['stage'] == 1


def test_rollback_with_nothing_recorded(home):
    assert 'nothing' in expect(ad.rollback, home)


def test_corrupt_state_is_not_guessed(home):
    d = home / 'enterprise-adoption'
    d.mkdir()
    (d / 'state.json').write_text('{"stage": 7, "history": []}')
    assert 'invalid' in expect(ad.load_state, home)


def test_cli_exit_codes(home, evidence, capsys):
    assert ad.main(['status', '--home', str(home)]) == 0
    assert ad.main(['promote', '--home', str(home), '--to', '1', '--evidence', str(evidence)]) == 0
    assert ad.main(['promote', '--home', str(home), '--to', '3', '--evidence', str(evidence)]) == 1
    assert ad.main(['rollback', '--home', str(home)]) == 0
    assert ad.main(['rollback', '--home', str(home)]) == 1
