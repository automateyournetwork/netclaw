import hashlib
import json
from types import SimpleNamespace
import uuid

import pytest

from bgp.federation import named_change as change
from bgp.federation.protected_contract import ProtectedError


def local_record(path):
    path.mkdir(mode=0o700)
    rid = str(uuid.uuid4())
    endpoint = {'id': 'a', 'host': 'example.invalid', 'port': 22, 'protocol': 'ssh'}
    policy = {'enabled': True, 'version': 1, 'revision': 'rev', 'devices': [endpoint]}

    def persist(file, body):
        file.write_text(json.dumps(body))
        file.chmod(0o600)

    persist(path / 'policy.json', policy)
    directory = path / 'records' / rid
    directory.mkdir(parents=True, mode=0o700)
    device = dict(endpoint)
    artifacts = []
    for kind in ('baseline', 'rollback'):
        raw = ('evidence ' + kind).encode()
        file = directory / (hashlib.sha256(b'a').hexdigest()[:16] + '-' + kind + '.txt')
        file.write_bytes(raw)
        file.chmod(0o600)
        device[kind + 'Path'] = str(file)
        artifacts.append(
            {'device': 'a', 'kind': kind, 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}
        )
    record = {
        'mode': 'local-lab',
        'id': rid,
        'revision': 'rev',
        'devices': [device],
        'phase': 'apply',
        'status': 'running',
        'requestHash': 'f' * 64,
        'artifacts': artifacts,
    }
    persist(directory / 'record.json', record)
    return {'mode': 'local-lab', 'id': rid, 'endpoint_ids': ['a']}, endpoint, device


def test_api_shape_requires_current_identity_and_original_artifacts(tmp_path):
    path = tmp_path / 'changes'
    ref, endpoint, device = local_record(path)
    observed = change.read_lab_change(path, ref, lambda: [endpoint])
    assert observed['phase'] == 'apply' and observed['endpoint_ids'] == ['a']
    for endpoints in ([], [dict(endpoint, port=23)], [endpoint, endpoint]):
        with pytest.raises(ProtectedError):
            change.read_lab_change(path, ref, lambda: endpoints)
    with open(device['baselinePath'], 'a') as file:
        file.write('substitution')
    with pytest.raises(ProtectedError, match='artifact_changed'):
        change.read_lab_change(path, ref, lambda: [endpoint])


@pytest.mark.parametrize(
    'fault', ['none', 'withdrawn', 'ci', 'type', 'clock', 'baseline', 'member', 'number']
)
def test_only_exact_production_change_can_consume_review(fault):
    rid = str(uuid.uuid4())
    ref = {'mode': 'production', 'number': 'CHG0001', 'change_type': 'normal', 'ci_ids': ['fixture-ci']}
    plan = {
        'operation_id': rid,
        'member': 'member',
        'resources': [{'member': ['member'], 'tool': ['fixture-tool'], 'device': ['d1']}],
        'action': 'execute',
        'tool': 'fixture-tool',
        'command_template': 'template',
        'parameters_sha256': 'a' * 64,
        'baseline_sha256': 'b' * 64,
        'rollback_sha256': 'c' * 64,
        'inventory_revision': 'inv-1',
        'expires_ms': 105,
        'change_ref': ref,
    }
    observed = dict(ref, approval='approved', state='implement', from_ms=90, until_ms=101)
    clock = lambda: 100
    expected_artifacts = {k: plan[k] for k in ('baseline_sha256', 'rollback_sha256')}
    member = 'member'
    changes = {
        'withdrawn': {'approval': 'rejected'},
        'ci': {'ci_ids': ['unrelated']},
        'type': {'change_type': 'emergency'},
        'clock': {'until_ms': 100},
        'number': {'number': 'CHG2'},
    }
    observed.update(changes.get(fault, {}))
    if fault == 'baseline':
        expected_artifacts['baseline_sha256'] = 'd' * 64
    if fault == 'member':
        member = 'other'
    calls = []
    a = SimpleNamespace(
        named_catalog_ref=lambda _: {'session_hash': 's', 'plan_id': 'p', 'client_nonce': 'n'},
        catalog_plan_hash=lambda *args, **kw: (plan, 'e' * 64),
        named_claim=lambda *args, **kw: calls.append((args, kw)),
    )

    def claim():
        return change.claim_change(
            a,
            rid,
            'f' * 64,
            member,
            read_change=lambda cr: observed,
            observe_artifacts=lambda p: expected_artifacts,
            clock_ms=clock,
        )

    if fault == 'none':
        assert claim()['expires_ms'] == 101
        assert len(calls) == 1 and calls[0][1]['current_plan'] == plan
    else:
        with pytest.raises(ProtectedError):
            claim()
        assert not calls


@pytest.mark.parametrize('fault', ['none', 'changed_request', 'withdrawn', 'late_cas', 'duplicate'])
def test_lab_intent_and_change_rechecked_at_send(tmp_path, fault):
    path = tmp_path / 'changes'
    ref, endpoint, _ = local_record(path)
    rid = str(uuid.uuid4())
    initial = change.read_lab_change(path, ref, lambda: [endpoint])
    plan = {
        'operation_id': rid,
        'member': 'member',
        'resources': [{'member': ['member'], 'tool': ['fixture'], 'device': ['d1']}],
        'action': 'execute',
        'tool': 'fixture',
        'command_template': 'template',
        'parameters_sha256': 'a' * 64,
        'baseline_sha256': initial['baseline_sha256'],
        'rollback_sha256': initial['rollback_sha256'],
        'inventory_revision': 'inv',
        'expires_ms': 105,
        'change_ref': ref,
    }
    now = [100]
    marks = []

    def mark(review, digest, member, state, evidence, *, current_plan):
        assert current_plan == plan
        if marks:
            raise ProtectedError('effect_already_possibly_sent', 409)
        marks.append(state)
        if fault == 'late_cas':
            now[0] = 106

    authority = SimpleNamespace(
        named_catalog_ref=lambda rid: {'session_hash': 's', 'plan_id': 'p', 'client_nonce': 'n'},
        catalog_plan_hash=lambda *args, **kw: (plan, initial['request_hash']),
        named_claim=lambda *a, **kw: {'state': 'claimed'},
        named_effect_state=mark,
    )
    get = lambda _: change.read_lab_change(path, ref, lambda: [endpoint])
    opts = dict(read_change=get, observe_artifacts=lambda _: get(ref), clock_ms=lambda: now[0])
    assert change.claim_change(authority, rid, 'f' * 64, 'member', **opts)['claim']['state'] == 'claimed'
    if fault in ('withdrawn', 'changed_request'):
        source = path / 'records' / ref['id'] / 'record.json'
        record = json.loads(source.read_text())
        if fault == 'withdrawn':
            record['status'] = 'closed'
        else:
            record['requestHash'] = '0' * 64
        source.write_text(json.dumps(record))
    send = lambda: change.mark_change_send(authority, rid, 'f' * 64, 'member', 'b' * 64, **opts)
    if fault in ('withdrawn', 'changed_request', 'late_cas'):
        with pytest.raises(ProtectedError):
            send()
        assert marks == (['possibly_sent'] if fault == 'late_cas' else [])
    else:
        assert send() == 105
        if fault == 'duplicate':
            with pytest.raises(ProtectedError, match='effect_already_possibly_sent'):
                send()
        assert marks == ['possibly_sent']
