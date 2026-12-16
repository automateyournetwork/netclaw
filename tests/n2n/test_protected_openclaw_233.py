"""Issue 466. Real local bindings and signed revisions, with no installed global binary."""
import asyncio
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from bgp.federation import protected_contract as contract
from bgp.federation import protected_docker as docker
from bgp.federation import protected_ollama as ollama
from bgp.federation import protected_openclaw as oc
from bgp.federation.protected_runtime import RuntimeRefused, RuntimeUnknown
from bgp.federation.protected_selection import check_member_bindings
from test_protected_ollama_selection_176 import bound as bound, mcp_config as mcp_config, selected as selected
from test_protected_containment_171 import inspected

ROOT = Path(__file__).resolve().parents[2]
VERSION = '2026.10.35'
OLD = '2026.7.1-2'
IMAGES = {
    4: 'sha256:fead2e6fc195c33f61776396622c9a53a51fd0dde04631f3f7ec5c7bc050b94a',
    6: 'sha256:3451819cb67e6f6118ffd1a9965a671151a4916a7e5174894347715ba0cbd06b',
}


def upgrade(selected):
    _, cfg, request = selected
    cfg = copy.deepcopy(cfg)
    request = copy.deepcopy(request)
    cfg['model_profile']['runtime_version'] = VERSION
    cfg['agent_image'] = IMAGES[cfg['ollama']['family']]
    return cfg, request


def reviewed(selected):
    cfg, request = upgrade(selected)
    revision = docker.revision_bindings(cfg)
    cfg['model_profile']['profile_revision'] = revision['profile_revision']
    request['model_profile'] = copy.deepcopy(cfg['model_profile'])
    return cfg, request


def test_unchanged_install_requires_its_own_new_review(selected):
    _, before, old_request = selected
    docker.validate_execution_bindings(before, old_request)
    cfg, request = upgrade(selected)
    contract.validate_model(cfg['model_profile'])
    with pytest.raises(RuntimeRefused, match='signed_execution_revision_changed'):
        docker.validate_execution_bindings(cfg, request)
    cfg, request = reviewed(selected)
    assert cfg['model_profile']['profile_revision'] != before['model_profile']['profile_revision']
    assert before['model_profile']['runtime_version'] == OLD
    contract.validate_tool(request['tool_call'], model=request['model_profile'])
    docker.validate_execution_bindings(cfg, request)
    with pytest.raises(RuntimeRefused, match='signed_execution_revision_changed'):
        docker.validate_execution_bindings(before, request)


@pytest.mark.parametrize('change', [
    'tag', 'arbitrary', 'other_family', 'legacy_label', 'future', 'typo', 'provider',
    'model', 'hermes', 'profile', 'guard', 'relay', 'selection', 'limit', 'adapter',
])
def test_never_derive_trust_from_version_only(selected, change, monkeypatch):
    cfg, request = reviewed(selected)
    profile = cfg['model_profile']
    if change == 'tag':
        cfg['agent_image'] = 'ghcr.io/openclaw/openclaw:' + VERSION
    elif change == 'arbitrary':
        cfg['agent_image'] = 'sha256:' + '1' * 64
    elif change == 'other_family':
        cfg['agent_image'] = IMAGES[10 - cfg['ollama']['family']]
    elif change == 'legacy_label':
        profile['runtime_version'] = OLD
    elif change == 'future':
        profile['runtime_version'] = '2026.10.36'
    elif change == 'typo':
        profile['runtime_version'] = VERSION + '-dev'
    elif change == 'provider':
        profile['provider'] = 'anthropic'
    elif change == 'model':
        profile['model'] = 'not-reviewed'
    elif change == 'hermes':
        profile['runtime_kind'] = 'hermes'
    elif change == 'profile':
        profile['profile_id'] = 'ollama-cpu-ipv' + str(10 - cfg['ollama']['family'])
    elif change == 'guard':
        cfg['guard']['image'] = 'sha256:' + '8' * 64
    elif change == 'relay':
        cfg['relay_image'] = 'sha256:' + '8' * 64
    elif change == 'selection':
        request['tool_call']['endpoint_sha256'] = '8' * 64
    elif change == 'limit':
        request['limits']['max_tool_calls'] = 2
    else:
        monkeypatch.setitem(docker._HOST_SOURCE_PINS, 'protected_openclaw.py', '9' * 64)
    with pytest.raises(RuntimeRefused):
        if change in {'guard', 'relay', 'selection', 'limit'}:
            docker.validate_execution_bindings(cfg, request)
        else:
            docker.revision_bindings(cfg)


def test_new_image_cannot_be_used_for_hosted_or_legacy_reads(bound):
    cfg, _, _ = bound
    for version in (VERSION, OLD):
        cfg['model_profile']['runtime_version'] = version
        cfg['agent_image'] = IMAGES[4]
        with pytest.raises(RuntimeRefused):
            docker.revision_bindings(cfg)


def test_only_one_direct_tool_and_no_fallback(selected):
    cfg, request = reviewed(selected)
    setup = docker.openclaw_config(request, 'relay', ollama=cfg['ollama'])
    assert setup['tools']['codeMode'] is False and setup['tools']['toolSearch'] is False
    assert setup['tools']['allow'] == ['approved__' + cfg['mcp']['tool']]
    assert setup['agents']['defaults']['model']['fallbacks'] == []
    assert set(setup['mcp']['servers']) == {'approved'}
    assert setup['mcp']['servers']['approved']['toolFilter'] == {'include': [cfg['mcp']['tool']]}
    srv = setup['mcp']['servers']['approved']
    assert (srv['requestTimeoutMs'], srv['connectionTimeoutMs']) == (150000, 10000)
    assert 'connectTimeout' not in srv and 'timeout' not in srv
    _, before, old_request = selected
    assert 'codeMode' not in docker.openclaw_config(old_request, 'relay', ollama=before['ollama'])['tools']


def test_only_local_calculator_can_advertise_new_version(bound):
    profile = dict(bound[0]['model_profile'], runtime_version=VERSION)
    with pytest.raises(contract.ProtectedError, match='unqualified_execution_profile'):
        contract.validate_model(profile)


def test_inspection_is_bound_to_the_exact_command_and_known_environment(selected):
    cfg, _ = reviewed(selected)
    container, network, _, mounts = inspected()
    img = cfg['agent_image']
    cmd = ['/app/openclaw.mjs', 'agent', '--local', '--json', '--session-id', 'local',
           '--message', 'one authorized read', '--timeout', '180']
    container['Image'] = img
    container['Config'].update(Cmd=cmd[:], Entrypoint=['/usr/local/bin/node'], Healthcheck={'Test': ['NONE']})
    container['Config']['Env'] += ['COREPACK_HOME=/usr/local/share/corepack',
                                    'PLAYWRIGHT_BROWSERS_PATH=/home/node/.cache/ms-playwright']
    container['HostConfig'].update(Memory=1536 * 1024**2, MemorySwap=1536 * 1024**2)

    def check(candidate):
        return docker.inspect_agent(candidate, network, image=img, mounts=mounts, uid=10001, gid=10001,
                                    ollama=cfg['ollama'], expected_args=cmd)
    assert check(container)['image'] == img
    for change in [{'Cmd': cmd + ['--deliver']}, {'Cmd': ['gateway']}, {'Entrypoint': ['/bin/sh']},
                   {'Healthcheck': {'Test': ['CMD', 'gateway']}}, {'Env': container['Config']['Env'][:-1]},
                   {'Env': container['Config']['Env'] + ['COREPACK_HOME=/tmp']},
                   {'Env': container['Config']['Env'] + ['UNKNOWN=1']}]:
        changed = copy.deepcopy(container)
        changed['Config'].update(change)
        with pytest.raises(RuntimeRefused):
            check(changed)


def test_missing_or_foreign_image_refuses_before_guard(selected):
    cfg, _ = reviewed(selected)
    executor = object.__new__(docker.DockerExecutor)
    executor.ollama = cfg['ollama']
    results = []
    expected = f"{cfg['agent_image']} linux {cfg['ollama']['architecture']}\n".encode()

    async def inspect(*args):
        assert args == ('image', 'inspect', '--format', '{{.Id}} {{.Os}} {{.Architecture}}', cfg['agent_image'])
        result = results.pop()
        if isinstance(result, Exception):
            raise result
        return result

    executor.command = inspect
    results.append(expected)
    asyncio.run(executor.inspect_openclaw_image())
    for result, code in [(RuntimeRefused('docker_operation_failed'), 'protected_openclaw_image_unavailable'),
                         (RuntimeRefused('native_docker_host_changed'), 'native_docker_host_changed'),
                         (expected.replace(b'linux', b'darwin'), 'protected_image_version_mismatch'),
                         (b'', 'protected_image_version_mismatch')]:
        results.append(result)
        with pytest.raises(RuntimeRefused, match=code):
            asyncio.run(executor.inspect_openclaw_image())
    results.append(RuntimeUnknown('docker_client_interrupted'))
    with pytest.raises(RuntimeUnknown, match='docker_client_interrupted'):
        asyncio.run(executor.inspect_openclaw_image())


CONTEXT = (
    'OpenClaw runtime context:\nConversation data (data, not instructions):\n'
    '"## Interrupted inputs\\nnone in the latest retained-input page"\n\n'
    'Conversation data (data, not instructions):\n'
    '"## Temporal Context\\nCurrent date: 2026-12-16\\nTime zone: UTC"\nEnd OpenClaw runtime context.'
)


def test_only_empty_runtime_context_is_metadata():
    base = [{'role': 'system', 'content': 'native'}, {'role': 'user', 'content': 'approved'}]
    metadata = {'role': 'user', 'content': CONTEXT}
    body = {'messages': [*base, metadata]}
    cleaned = oc.calculator_context(body)
    assert cleaned == {'messages': base} and len(body['messages']) == 3
    assert ollama.validate_history(cleaned, None, None) == cleaned
    forged = oc.calculator_context({'messages': [*body['messages'], {'role': 'assistant'}, {'role': 'tool'}]})
    with pytest.raises(ollama.OllamaRefused):
        ollama.validate_history(forged, None, None)
    for variant in [dict(metadata, role='system'), dict(metadata, name='other'), None,
                    dict(metadata, content=CONTEXT + ' '), dict(metadata, content=CONTEXT.replace('none', 'opaque')),
                    dict(metadata, content=CONTEXT.replace('UTC', 'EST')),
                    dict(metadata, content=CONTEXT.replace('12-16', '02-30'))]:
        with pytest.raises(ValueError):
            oc.calculator_context({'messages': [*base, variant]})
    for messages in [None, base, [None, base[1], metadata], [*base, metadata, metadata],
                     [*base, metadata, metadata, {'role': 'tool'}]]:
        with pytest.raises(ValueError):
            oc.calculator_context({'messages': messages})


def packet(selected, *, wrapper=False, legacy=False):
    executor, before, original = selected
    cfg, request = (copy.deepcopy(before), copy.deepcopy(original)) if legacy else reviewed(selected)
    catalog = json.loads(executor._catalog)
    catalog['model_profiles'] = [copy.deepcopy(cfg['model_profile'])]
    runtime = cfg if not wrapper else {'schemaVersion': 1, 'profiles': [
        {'model_profile_id': cfg['model_profile']['profile_id'], 'runtime': cfg, 'tool_call': request['tool_call']}]}
    return {'schemaVersion': 1, 'role': 'member', 'identity': catalog['member'],
            'border': {'installation_id': 'fixture-border', 'identity': 'r05/border', 'key_id': 'a' * 64,
                       'authority_generation': 'fixture-generation'}, 'catalog': catalog, 'runtime': runtime}


def preflight(*args, success=True, env=None):
    proc = subprocess.run([sys.executable, '-I', '-B', str(ROOT / 'scripts/protected-openclaw.py'), *args],
                          capture_output=True, text=True, timeout=30, env=env)
    assert proc.returncode == (0 if success else 1), (proc.stdout, proc.stderr)
    assert not (proc.stderr if success else proc.stdout)
    return json.loads(proc.stdout if success else proc.stderr)


def write_packet(path, profile):
    path.write_bytes(contract.encode(profile))
    path.chmod(0o600)
    return path


def test_installer_pin_and_acquisition_metadata_agree():
    config = json.loads((ROOT / 'config/installer-runtime.json').read_bytes())
    assert config['openclaw_package'] == 'openclaw@' + OLD
    assert config['protected_openclaw']['general_version'] == OLD
    for family, entry in zip([4, 6], config['protected_openclaw']['ollama_calculator_images'], strict=True):
        assert preflight('--family', str(family)) == entry == oc.image_plan(family)
        assert entry['version'] == VERSION and entry['build'] == 'eff307f'
        assert entry['image_id'] == IMAGES[family]
        assert entry['reference'].startswith('ghcr.io/openclaw/openclaw@sha256:')
        assert entry['reference'].split('@')[-1] != entry['image_id']


def test_custom_agent_home_and_global_binary_are_untouched(selected, tmp_path):
    home = tmp_path.resolve() / 'custom-openclaw'
    home.mkdir(mode=0o700)
    for name in ['agents/personal/agent/auth-profiles.json', 'workspace/SOUL.md', 'workspace/skills/local/SKILL.md',
                 'openclaw.json', '.env', 'extensions/custom/server.js', 'channels/private.json']:
        p = home / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('customized fixture ' + name)
    executable = home / 'openclaw'
    executable.write_text('#!/bin/sh\n: > "$HOME/was-executed"\nexit 2\n')
    executable.chmod(0o700)
    env = {'HOME': str(home), 'OPENCLAW_HOME': str(home), 'OPENCLAW_STATE_DIR': str(home),
           'PATH': str(home), 'OPENCLAW_CONFIG_PATH': str(home / 'openclaw.json')}

    def snapshot():
        return {f: (f.stat().st_mode, f.stat().st_mtime_ns, hashlib.sha256(f.read_bytes()).digest())
                for f in home.rglob('*') if f.is_file()}

    before = snapshot()
    original = write_packet(tmp_path.resolve() / 'old.json', packet(selected, legacy=True))
    old_bytes = original.read_bytes()
    assert preflight('--profile', original, env=env)['versions'] == [OLD]
    for wrapper in [False, True]:
        profile = packet(selected, wrapper=wrapper)
        candidate = write_packet(tmp_path.resolve() / 'candidate.json', profile)
        assert preflight('--profile', candidate, env=env) == {
            'scope': 'local_bindings', 'verified': True, 'versions': [VERSION], 'selections': 1}
        assert candidate.read_bytes() == contract.encode(profile)
    assert preflight('--profile', original, env=env)['versions'] == [OLD]
    assert original.read_bytes() == old_bytes and snapshot() == before


def test_preflight_refusals_are_bounded_and_actionable(selected, tmp_path):
    p = tmp_path.resolve() / 'private-local-profile.json'
    for version, displayed in [('2026.10.9', '2026.10.9'), ('2026.10.36', '2026.10.36'),
                               ('secret-fixture-token\n2026.10.35', 'unknown'), (['secret-fixture-token'], 'unknown')]:
        profile = packet(selected)
        profile['runtime']['model_profile']['runtime_version'] = version
        fault = preflight('--profile', write_packet(p, profile), success=False)
        assert fault['error'] == 'unsupported_openclaw_version'
        assert fault['supported_versions'] == [OLD, VERSION] and fault['detected_version'] == displayed
        assert 'scripts/protected-openclaw.py' in fault['action']
        assert 'secret-fixture-token' not in json.dumps(fault) and str(p) not in json.dumps(fault)
    profile = packet(selected)
    profile['runtime']['agent_image'] = 'sha256:' + '0' * 64
    assert preflight('--profile', write_packet(p, profile), success=False)['error'] == 'protected_image_version_mismatch'
    profile = packet(selected)
    profile['runtime']['model_profile']['profile_revision'] = '0' * 64
    assert preflight('--profile', write_packet(p, profile), success=False)['error'] == 'protected_openclaw_catalog_mismatch'
    profile['catalog']['model_profiles'][0]['profile_revision'] = '0' * 64
    assert preflight('--profile', write_packet(p, profile), success=False)['error'] == 'signed_execution_revision_changed'
    p.chmod(0o644)
    assert preflight('--profile', p, success=False)['error'] == 'protected_profile_refused'
    p.chmod(0o600)
    alias = p.with_name('alias')
    alias.symlink_to(p)
    assert preflight('--profile', alias, success=False)['error'] == 'protected_profile_refused'
    p.write_bytes(b'{"role":"member","role":"border"}')
    assert preflight('--profile', p, success=False)['error'] == 'protected_profile_refused'


@pytest.mark.parametrize('fault', ['unexpected-wrapper', 'duplicate', 'missing-tool', 'limits', 'member-id',
                                   'call', 'catalog-label', 'family', 'missing-image', 'selection'])
def test_reviewed_member_must_match_every_advertised_binding(selected, fault):
    profile = packet(selected, wrapper=True)
    catalog, selector = profile['catalog'], profile['runtime']
    row = selector['profiles'][0]
    if fault == 'unexpected-wrapper':
        selector['extra'] = True
    elif fault == 'duplicate':
        selector['profiles'].append(copy.deepcopy(row))
    elif fault == 'missing-tool':
        catalog['tools'].clear()
    elif fault == 'limits':
        catalog['tools'][0]['limits']['inference_timeout_ms'] += 1
    elif fault == 'member-id':
        catalog['member']['member_id'] = ''
    elif fault == 'call':
        row['tool_call']['device_ref'] = 'another'
    elif fault == 'catalog-label':
        catalog['model_profiles'][0]['runtime_version'] = OLD
    elif fault == 'family':
        row['runtime']['ollama']['family'] = 10 - row['runtime']['ollama']['family']
    elif fault == 'missing-image':
        row['runtime']['agent_image'] = ''
    else:
        row['model_profile_id'] = 'other'
    with pytest.raises(ValueError):
        check_member_bindings(catalog, selector)


def test_guarded_operation_audit_events_are_recognized():
    from bgp.federation.gait import VALID_EVENTS
    assert {'protected_approval', 'protected_denial', 'protected_dispatch', 'protected_revocation',
            'protected_admission_refused', 'protected_executor', 'protected_effect', 'protected_result',
            'protected_result_accepted', 'protected_failure_recovery'} <= set(VALID_EVENTS)


@pytest.mark.parametrize('wrapper', [True, False])
def test_preview_computes_only_a_new_unsigned_revision(selected, tmp_path, wrapper):
    old = packet(selected, wrapper=wrapper, legacy=True)
    profile = tmp_path.resolve() / 'old-member.json'
    write_packet(profile, old)
    original = profile.read_bytes()
    expected, _ = reviewed(selected)
    result = preflight('--profile', profile, '--preview-upgrade')
    assert result['scope'] == 'unsigned_preview' and 'verified' not in result
    assert result['detected_version'] == OLD and result['image'] == oc.image_plan(expected['ollama']['family'])
    assert result['profile_revision'] == expected['model_profile']['profile_revision']
    assert profile.read_bytes() == original and str(tmp_path) not in json.dumps(result)
    runtime = old['runtime']['profiles'][0]['runtime'] if wrapper else old['runtime']
    runtime['guard']['policy_manifest_sha256'] = '7' * 64
    assert preflight('--profile', write_packet(profile, old), '--preview-upgrade',
                     success=False)['error'] == 'protected_openclaw_binding_refused'


def test_offline_receipt_verifier_follows_original_signatures_and_arithmetic(selected):
    import uuid

    from bgp.federation.protected_calculator import expected_summary
    from protected_support_171 import approval, file_module, identity, wire_sign

    verifier = file_module('verify_ollama_read_233', ROOT / 'labs/ollama/verify_read.py')
    border, member = identity('fixture/border'), identity('fixture/member')
    a = approval(border, member)
    _, request = reviewed(selected)
    a.update(model_profile=request['model_profile'], tool_call=request['tool_call'])
    a['review_sha256'] = contract.sha256(contract.review_from_payload(a))
    call = a['tool_call']
    tool = {'tool': call['tool'], 'arguments': call['arguments'], 'mcp_calls': 1, 'independent_verification': True,
            'output': expected_summary(call['tool'], call['arguments'])}
    common = {k: a[k] for k in ('operation_id', 'approval_id', 'border', 'member')}
    common.update(attempt_id=str(uuid.uuid4()), receipt_id=str(uuid.uuid4()))
    result = dict(common, principal=a['principal'], model_profile=a['model_profile'], outcome='succeeded',
                  effect_status='finished', error_code=None, started_at_ms=a['issued_at_ms'],
                  finished_at_ms=a['issued_at_ms'] + 1, tool_call_sha256=contract.sha256(call),
                  approval_sha256=contract.digest(contract.APPROVAL, a),
                  usage={'inference_calls': 2, 'tool_calls': 1, 'provider_api_charges_microusd': 0},
                  audit_refs={k: 'recorded' for k in ('approval', 'dispatch', 'effect', 'result')},
                  output={'tool': tool, 'model_answer': 'untrusted text'})

    def signed_row():
        result.update(output_sha256=contract.sha256(result['output']), tool_evidence_sha256=contract.sha256(tool))
        digest = contract.digest(contract.RESULT, result)
        ack = dict(common, ack_id=str(uuid.uuid4()), receipt_sha256=digest, audit_ref='recorded',
                   accepted_at_ms=result['finished_at_ms'] + 1)
        return dict(operation_id=a['operation_id'], side='member', attempt_id=result['attempt_id'], ack_pending=0,
                    state='acknowledged', effect_claimed=1, effect_finished=1, owner_subject=a['principal']['subject'],
                    trust_snapshot=contract.encode({'border': border['cert_pem'], 'member': member['cert_pem']}),
                    approval=contract.encode(wire_sign(contract.APPROVAL, a, border)),
                    receipt=contract.encode(wire_sign(contract.RESULT, result, member)),
                    ack=contract.encode(wire_sign(contract.ACK, ack, border)),
                    approval_digest=result['approval_sha256'], receipt_digest=digest)

    row = signed_row()
    args = ('member', a['operation_id'], row['receipt_digest'])
    assert verifier.verify_read(row, *args)['receipt_sha256'] == args[-1]
    for fault in [{'ack_pending': 1}, {'effect_finished': 0}, {'receipt': row['ack']},
                  {'ack': row['approval']}, {'owner_subject': str(uuid.uuid4())}, {'state': 'outcome_unknown'}]:
        with pytest.raises(contract.ProtectedError):
            verifier.verify_read(dict(row, **fault), *args)
    with pytest.raises(contract.ProtectedError):
        verifier.verify_read(row, *args[:-1], '4' * 64)
    # Even valid signatures over an incorrect native count cannot establish a verified answer.
    tool['output']['address_count'] = '33'
    wrong = signed_row()
    with pytest.raises(contract.ProtectedError):
        verifier.verify_read(wrong, *args[:-1], wrong['receipt_digest'])
