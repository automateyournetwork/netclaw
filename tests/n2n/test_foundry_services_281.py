"""Offline regression tests for the public qualification inputs and live-session guardrails."""
import base64
import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[2]
service = runpy.run_path(str(ROOT / 'scripts/enterprise/foundry-services.py'))
build = service['module']('scripts/lib/foundry_build.py')
role = service['module']('scripts/lib/protected_role.py')
device = service['module']('labs/foundry/prepare_device.py')


def test_manifest_and_public_inputs_have_exact_bytes():
    for name, digest in build.SOURCES.items():
        assert service['digest'](ROOT / name) == digest
        build.source(name)
    raw = build.source(build.TEMPLATE)
    assert raw.count(b'openai/__DEPLOYMENT__') == 3
    assert raw.count(b'http://127.0.0.1:18888') == 2
    assert b'FOUNDRY_API_KEY' not in raw and b'api_key:' not in raw
    for name in ('guard', 'relay'):
        recipe = build.source('labs/foundry/Dockerfile.' + name).decode()
        assert re.search(r'^FROM python:3\.12-slim-bookworm@sha256:[a-f0-9]{64}$', recipe, re.M)
        assert 'COPY .' not in recipe and 'ADD ' not in recipe and 'ARG ' not in recipe
    assert all(re.fullmatch('sha256:[0-9a-f]{64}', v) for v in build.EXPECTED.values())
    assert all(url.startswith('https://') for url, _ in build.PUBLIC.values())
    assert len(set(build.EXPECTED.values())) == 3


@pytest.mark.parametrize('name', ['roles', 'calculator', 'device'])
def test_locked_inputs_are_public_exact_and_hash_checked(name):
    packages = {}
    for line in (ROOT / f'labs/foundry/{name}-linux-amd64.txt').read_text().splitlines():
        if line.startswith('#'):
            continue
        spec = re.fullmatch(r'([A-Za-z0-9._-]+)==([a-zA-Z0-9._+-]+) --hash=sha256:[0-9a-f]{64}', line)
        assert spec and spec[1] not in packages
        packages[spec[1]] = spec[2]
    assert packages['mcp'] == '2.3.0'
    if name != 'device':
        assert packages['fastmcp'] == '4.1.2'
    else:
        assert packages['pyats'] == packages['genie'] == packages['unicon'] == '25.2'


@pytest.mark.parametrize('name', ['defenseclaw/_data/policies/../../escape', 'defenseclaw/_data/policies/a.yaml',
                                  'defenseclaw/_data/policies/./b', 'defenseclaw/_data/policies/a\\b'])
def test_unreviewed_or_escaping_wheel_rejected_before_writes(name):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as out:
        out.writestr(name, 'altered')
    with zipfile.ZipFile(data, 'r') as wheel, pytest.raises(ValueError):
        build.policies(wheel)


def test_tamper_fails_before_extraction_or_docker(tmp_path, monkeypatch):
    directory = tmp_path.resolve()
    (directory / build.ARCHIVE).write_bytes(b'not the archive')
    with pytest.raises(ValueError, match='input_digest_mismatch'):
        build.contexts(directory, directory)
    assert not (directory / 'guard').exists()
    monkeypatch.setattr(build, 'inspect', lambda *_: pytest.fail('inspected unexpected ID'))
    with pytest.raises(ValueError, match='unqualified_image_set'):
        build.check_images(dict(build.EXPECTED, guard_image='latest'))


@pytest.mark.parametrize('invalid', ['http://localhost:48205', 'https://localhost:443',
    'https://localhost:0', 'https://localhost:65536', 'https://localhost:048205',
    'https://localhost:48205/', 'https://localhost:48205#', 'https://localhost:48205?x',
    'https://a.b:48205', 'https://localhost.evil.test:48205', 'https://@localhost:48205',
    'https://127.0.0.1:48205', 'https://local host', 'https://localhost:', None])
def test_local_origin_exception_is_exact(invalid):
    assert not role.standalone_origin(invalid, {})
    assert role.standalone_origin('https://localhost:48205', {})
    assert role.standalone_origin('https://border.example.org', {'N2N_EDGE_WS_PORT': '42001'})
    assert not role.standalone_origin('https://localhost:48205', {'N2N_EDGE_WS_PORT': '42001'})


def test_secret_reference_is_exact_and_cannot_escape(tmp_path):
    root = tmp_path.resolve()
    raw = b'FOUNDRY_API_KEY=' + b'p'*40 + b'\nDEFENSECLAW_GATEWAY_TOKEN=' + b'g'*43 + b'\n'
    path = service['put'](root / 'env', raw)
    assert service['guard_token'](path) == 'g'*43
    with pytest.raises(FileExistsError):
        service['put'](path, b'override')
    for value in (raw+b'EXTRA=1\n', raw+raw, raw.replace(b'p'*40, b''), raw.replace(b'p'*40, b'g'*43)):
        path.write_bytes(value)
        with pytest.raises(ValueError, match='^guard_credential_refused$'):
            service['guard_token'](path)
    path.write_bytes(raw)
    (root / 'link').symlink_to(path)
    with pytest.raises(ValueError, match='private_path_required'):
        service['guard_token'](root / 'link')
    path.chmod(0o640)
    with pytest.raises(ValueError, match='private_path_required'):
        service['guard_token'](path)
    with pytest.raises(ValueError, match='tmpfs_required'):
        service['stage_key'](path, root)


def test_enrollment_and_probe_refuse_replay_before_reading_runtime(tmp_path):
    root = tmp_path.resolve()
    for command, marker, error in [('enroll', 'enrollment-attempt.json', 'never_replay_enrollment'),
                                   ('probe', 'probe-attempt.json', 'probe_not_replayable')]:
        service['put'](root / marker, {})
        with pytest.raises(ValueError, match=error):
            if command == 'enroll':
                service['enroll'](root, root / 'absent')
            else:
                service['probe'](root)
    p = subprocess.run([sys.executable, '-I', '-B', ROOT / 'scripts/enterprise/foundry-services.py', '--root', root, 'probe'],
                       capture_output=True, text=True)
    assert p.returncode == 2 and '--confirm' in p.stderr


def test_no_sensitive_data_or_unconfirmed_calls_in_public_report():
    tool = dict(independent_verification=True, mcp_calls=1, arguments={'cidr': '192.0.2.0/26'},
                output=dict(first_address='192.0.2.0', last_address='192.0.2.63', extra='private'))
    result = dict(tool_evidence=tool, usage={'tool_calls': 1, 'inference_calls': 2}, secret='private')
    receipt = dict(operation_id='private-operation', upstream_attempt_count=2,
                   requests=[dict(state='finished', upstream_status=200, upstream_attempt_count=1, model='private')
                             for _ in range(2)])
    def check():
        return service['probe_report']('private-operation', result, receipt, ['subnet_calculator'], 2.345)
    assert 'private' not in json.dumps(check()) and check()['status'] == 'completed'
    receipt['requests'][1]['upstream_status'] = 429
    with pytest.raises(ValueError, match='provider_receipt_unverified'):
        check()
    tool['independent_verification'] = False
    with pytest.raises(ValueError, match='calculator_result_unverified'):
        check()


def test_only_trusted_exact_device_endpoint_keys(tmp_path):
    key = base64.b64encode(b'\x00\x00\x00\x0bssh-ed25519\x00\x00\x00\x20' + b'x'*32).decode()
    f = tmp_path.resolve() / 'trusted'
    f.write_text(f'[192.0.2.1]:2222 ssh-ed25519 {key} private comment\n')
    f.chmod(0o600)
    assert device.host_keys(f, '192.0.2.1', 2222) == [f'[192.0.2.1]:2222 ssh-ed25519 {key}']
    for host, port in [('192.0.2.1', 22), ('192.0.2.2', 2222), ('--help', 22)]:
        with pytest.raises(ValueError):
            device.host_keys(f, host, port)
    f.write_text(f'* ssh-ed25519 {key}\n')
    with pytest.raises(ValueError):
        device.host_keys(f, '192.0.2.1', 22)
