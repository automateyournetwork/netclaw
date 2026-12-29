"""Spec 211 cluster E regression tests: labs, scripts, installer config, captures, .specify, testbed
and the comfyui-topology-viz skill. Each test names the finding it pins."""
import base64
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zlib

import pytest

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / 'workspace/skills/comfyui-topology-viz'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def png_bytes():
    def chunk(kind, data):
        return len(data).to_bytes(4, 'big') + kind + data + zlib.crc32(kind + data).to_bytes(4, 'big')
    ihdr = (1).to_bytes(4, 'big') + (1).to_bytes(4, 'big') + bytes([8, 0, 0, 0, 0])
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(b'\x00\x00'))
            + chunk(b'IEND', b''))


# F-007 ---------------------------------------------------------------------------------------------
@pytest.fixture
def node_run(tmp_path, monkeypatch):
    module = load('r09a_node_run_211', 'labs/ha/r09a_node_run.py')
    logs = tmp_path / 'logs'
    logs.mkdir()
    monkeypatch.setattr(module, 'LOGS', logs)
    ctl = tmp_path / 'CTL'
    ctl.mkdir()
    real_run = subprocess.run
    monkeypatch.setattr(module.subprocess, 'run', lambda argv, **kw: real_run(argv, **{**kw, 'cwd': str(tmp_path)}))
    return module, ctl, tmp_path


def test_f007_planted_run_script_is_deleted_unrun_without_launch_flag(node_run, monkeypatch):
    module, ctl, tmp = node_run
    monkeypatch.delenv(module.LAB_RUN_SCRIPT_ENV, raising=False)
    (ctl / 'run-script').write_text(f'touch {tmp}/PWNED\n')
    assert module.run_ctl_script(ctl) is False
    assert not (ctl / 'run-script').exists() and not (tmp / 'PWNED').exists()
    assert b'refused' in (tmp / 'logs/script.log').read_bytes()


def test_f007_symlinked_run_script_refused_even_when_enabled(node_run, monkeypatch):
    module, ctl, tmp = node_run
    monkeypatch.setenv(module.LAB_RUN_SCRIPT_ENV, '1')
    target = tmp / 'elsewhere.sh'
    target.write_text(f'touch {tmp}/PWNED\n')
    (ctl / 'run-script').symlink_to(target)
    assert module.run_ctl_script(ctl) is False
    assert not (tmp / 'PWNED').exists() and target.exists()


def test_f007_lab_hook_runs_only_with_launch_flag(node_run, monkeypatch):
    module, ctl, tmp = node_run
    monkeypatch.setenv(module.LAB_RUN_SCRIPT_ENV, '1')
    (ctl / 'run-script').write_text(f'touch {tmp}/RAN\n')
    assert module.run_ctl_script(ctl) is True
    assert (tmp / 'RAN').exists() and not (ctl / 'run-script').exists()
    launcher = (ROOT / 'scripts/ha-cloud/ha-r09a-node-recreate.sh').read_text()
    assert 'NETCLAW_R09A_LAB_RUN_SCRIPT=1' in launcher
    assert 'run_ctl_script' not in (ROOT / 'labs/ha/r10_node_run.py').read_text()


# F-009 ---------------------------------------------------------------------------------------------
def test_f009_bootstrap_scripts_verify_every_downloaded_installer():
    for name in ('ha-r09-vm-bootstrap.sh', 'ha-r09a-vm-bootstrap.sh'):
        text = (ROOT / 'scripts/ha-cloud' / name).read_text()
        code = '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith('#'))
        assert not re.search(r'\|\s*(env [^|]*)?\b(ba)?sh\b', code), name
        assert 'get.docker.com' not in code and 'OpenShell/main' not in code and 'astral.sh/uv/install.sh' not in code
        assert 'sha256sum -c' in code or 'fingerprint' in code
    r09 = (ROOT / 'scripts/ha-cloud/ha-r09-vm-bootstrap.sh').read_text()
    assert re.search(r'UV_SHA256="\$\{UV_SHA256:-[0-9a-f]{64}\}"', r09)
    r09a = (ROOT / 'scripts/ha-cloud/ha-r09a-vm-bootstrap.sh').read_text()
    assert 'c0bbac200db9a4cf691b0bc6dd23e1cf03c0e8156dd71f368ae6bf8e48405fe6' in r09a
    assert 'c0bbac200db9a4cf691b0bc6dd23e1cf03c0e8156dd71f368ae6bf8e48405fe6' in (
        ROOT / 'labs/cloud/aws/spec199/bootstrap.sh').read_text()


# F-014 ---------------------------------------------------------------------------------------------
def test_f014_member_suffix_has_128_bits():
    source = (ROOT / 'labs/ha/r09_member.py').read_text()
    assert 'suffix = secrets.token_hex(16)' in source and 'token_hex(3)' not in source


# F-023 ---------------------------------------------------------------------------------------------
QUOTE_DIR = "gen'root;touch PWNED;'"


def test_f023_scripts_never_paste_paths_into_python_source():
    for path in sorted([*(ROOT / 'scripts').glob('*.sh'), *(ROOT / 'scripts').glob('*/*.sh')]):
        for number, line in enumerate(path.read_text().splitlines(), 1):
            for match in re.finditer(r'python3(?:\.\d+)?\s+-c\s+"([^"]*)"', line):
                assert '$' not in match.group(1), f'{path.name}:{number}'


def test_f023_quoted_gen_root_is_data_not_code(tmp_path):
    gen = tmp_path / QUOTE_DIR
    gen.mkdir()
    (gen / 'summary.json').write_text(json.dumps({'nodes': [{'code': 'nne1', 'dns': 'a.example', 'installation_id': 'X'}]}))
    line = next(l for l in (ROOT / 'scripts/ha-cloud/ha-r09-deploy-workspace.sh').read_text().splitlines()
                if l.startswith('node_json()'))
    script = f'G={json.dumps(str(gen))}\n{line.replace("python3.10", sys.executable)}\nnode_json nne1\n'
    result = subprocess.run(['bash', '-c', script], cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'X' and not (tmp_path / 'PWNED').exists()


# F-026 ---------------------------------------------------------------------------------------------
@pytest.fixture
def federated(tmp_path, monkeypatch):
    sys.path.insert(0, str(SKILL))
    import federated_generation
    import output
    from generation_model import GenerationFailure
    from topology_model import Device, DeviceRole, SourceKind, TopologySnapshot
    monkeypatch.setattr(output, 'OUTPUT_DIR', tmp_path / 'out')
    snapshot = TopologySnapshot(snapshot_id='snap', source_kind=SourceKind.CML,
                                devices=[Device(hostname='r1', role=DeviceRole.ROUTER)])
    return federated_generation, GenerationFailure, snapshot, tmp_path / 'out'


@pytest.mark.parametrize('value', [None, '', 123, 'not base64!!', base64.b64encode(b'GIF89a' + b'\0' * 40).decode(),
                                   base64.b64encode(b'\x89PNG\r\n\x1a\n' + b'\0' * 40).decode()])
def test_f026_peer_image_rejected_before_any_write(federated, value):
    module, failure, snapshot, out = federated
    with pytest.raises(failure):
        module._write_federated_image(snapshot, value, 'm', 'req')
    assert not out.exists() or not any(out.iterdir())


def test_f026_oversized_peer_image_rejected_before_decoding(federated, monkeypatch):
    module, failure, snapshot, out = federated
    monkeypatch.setattr(module.base64, 'b64decode', lambda *a, **k: pytest.fail('decoded oversized input'))
    with pytest.raises(failure, match='limit'):
        module._write_federated_image(snapshot, 'A' * (module._MAX_PEER_IMAGE_B64 + 4), 'm', 'req')


def test_f026_valid_png_written(federated):
    module, _, snapshot, out = federated
    image = module._write_federated_image(snapshot, base64.b64encode(png_bytes()).decode(), 'm', 'req')
    assert Path(image.file_path).read_bytes() == png_bytes() and Path(image.file_path).parent == out


def test_f026_non_object_tool_result_is_a_federation_error(federated, monkeypatch):
    module = federated[0]

    class Response:
        status_code = 200
        def json(self):
            return {'result': {'content': [{'text': '[1, 2]'}]}}
    monkeypatch.setattr(module, '_daemon_headers', lambda: {})
    monkeypatch.setattr(module.httpx, 'post', lambda *a, **k: Response())
    with pytest.raises(module._FederationCallError):
        module._invoke_tool('peer', 'tool', {})


# F-071 ---------------------------------------------------------------------------------------------
def test_f071_comfyui_child_env_is_allowlisted(monkeypatch):
    sys.path.insert(0, str(SKILL))
    import comfyui_client
    monkeypatch.setenv('NETCLAW_SENTINEL_API_KEY', 'sentinel-secret')
    monkeypatch.setenv('ANTHROPIC_API_KEY', 'sentinel-secret')
    monkeypatch.setenv('COMFYUI_TIMEOUT', '30')
    env = comfyui_client._server_env('http://127.0.0.1:8188')
    assert 'sentinel-secret' not in env.values()
    assert env['COMFYUI_URL'] == 'http://127.0.0.1:8188' and env['COMFYUI_TIMEOUT'] == '30'
    assert env.get('PATH') == os.environ.get('PATH')


# F-033 / F-034 -------------------------------------------------------------------------------------
def test_f033_legacy_installer_uses_the_qualified_openclaw_release():
    runtime = json.loads((ROOT / 'config/installer-runtime.json').read_text())
    assert runtime['openclaw_package'] == 'openclaw@2026.7.1-2'
    policy = load('runtime_policy_211', 'scripts/runtime-policy.py')
    assert policy.npm_args('11.16.0')[:3] == ['install', '-g', 'openclaw@2026.7.1-2']
    assert 'openclaw@latest' not in (ROOT / 'scripts/netclaw-secure-start.sh').read_text()
    assert 'openclaw@2026.7.1-2' in (ROOT / 'docs/CONVERGENCE-LINUX.md').read_text()


def test_f034_drawio_rfc_launch_is_version_pinned_and_bare_names_resolve_to_it():
    access = json.loads((ROOT / 'config/installer-access.json').read_text())
    variants = next(rule['variants'] for rule in access['components'].values()
                    if isinstance(rule, dict) and 'drawio-mcp' in rule.get('variants', {}))
    for server, command in variants.items():
        assert command[:2] == ['npx', '-y'] and re.fullmatch(r'(@[a-z0-9.-]+/)?[a-z0-9.-]+@\d+\.\d+\.\d+', command[-1])
        assert command[-1] in (ROOT / 'scripts/lib/install-steps.sh').read_text()
    launch = load('component_launch_211', 'scripts/component-launch.py')
    assert launch.unpinned(['npx', '-y', '@drawio/mcp@1.13.1']) == ['npx', '-y', '@drawio/mcp']
    assert launch.unpinned(['npx', '-y', '@drawio/mcp']) is None
    found = launch.legacy_component(['npx', '-y', '@drawio/mcp'], {})
    assert found is not None and found[1] == 'drawio-mcp'
    assert launch.legacy_component(['npx', '-y', '@drawio/mcp@latest'], {}) is None


# F-035 ---------------------------------------------------------------------------------------------
def test_f035_subnet_patch_output_must_match_qualified_digest(tmp_path):
    package = load('r06_package_source_211', 'labs/cloud/gcp/r06/package_source.py')
    target = tmp_path / 'server.py'
    target.write_text('print("tampered")\n')
    with pytest.raises(ValueError, match='subnet_patch_output_unqualified'):
        package.verify_subnet_patch(target, {'source_sha256': package.SUBNET_PATCHED_SHA256})
    with pytest.raises(ValueError):
        package.verify_subnet_patch(target, {'source_sha256': package.digest(target)})
    patcher = load('apply_subnet_211', 'scripts/apply-subnet-summary.py')
    assert package.SUBNET_PATCHED_SHA256 in {v for v in vars(patcher).values() if isinstance(v, str)}


# F-044 ---------------------------------------------------------------------------------------------
def test_f044_r05_window_is_relative_like_its_siblings():
    text = (ROOT / 'labs/cloud/gcp/r05/main.tf').read_text()
    conditions = [line for line in text.splitlines() if line.strip().startswith('condition')]
    assert conditions and not any('2026-' in line for line in conditions)
    assert 'timeadd(var.window_started_at, "48h")' in text and 'timeadd(timestamp(), "48h")' in text


# F-055 / F-056 / F-057 -----------------------------------------------------------------------------
def test_f055_catalog_written_by_rename():
    text = (ROOT / 'scripts/dev/build-catalog.mjs').read_text()
    assert 'renameSync(temp, file)' in text and 'writeFileSync(file' not in text


@pytest.fixture
def licenses():
    return load('add_skill_licenses_211', 'scripts/dev/add-skill-licenses.py')


@pytest.mark.parametrize('value', ['Apache-2.0\nevil: true', 'MIT"', "a: b", '', 'x' * 65])
def test_f057_license_must_be_spdx(licenses, value):
    with pytest.raises(Exception):
        licenses.valid_license(value)
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/dev/add-skill-licenses.py'), '--dry-run', '--license', value,
                             '--path', str(ROOT / 'nonexistent-211')], capture_output=True, text=True)
    assert result.returncode != 0


def test_f057_generated_frontmatter_has_only_expected_keys(licenses):
    yaml = pytest.importorskip('yaml')
    description = 'Says "hi"\nlicense: GPL-3.0\nauthor: attacker'
    front = licenses.create_frontmatter('evil: name', description, 'MIT OR Apache-2.0')
    parsed = yaml.safe_load(front)
    assert set(parsed) == {'name', 'description', 'version', 'license', 'author'} or 'tags' in parsed
    assert parsed['description'] == description and parsed['license'] == 'MIT OR Apache-2.0'
    assert parsed['name'] == 'evil: name' and parsed['author'] == 'netclaw'


def test_f056_skill_write_is_atomic_and_keeps_mode(licenses, tmp_path, monkeypatch):
    target = tmp_path / 'SKILL.md'
    target.write_text('old')
    target.chmod(0o640)
    licenses.write_atomic(target, 'new')
    assert target.read_text() == 'new' and target.stat().st_mode & 0o777 == 0o640
    monkeypatch.setattr(licenses.os, 'replace', lambda *a: (_ for _ in ()).throw(OSError('crash')))
    with pytest.raises(OSError):
        licenses.write_atomic(target, 'partial')
    assert target.read_text() == 'new' and [p.name for p in tmp_path.iterdir()] == ['SKILL.md']


# F-058 / F-079 / Appendix C #24 --------------------------------------------------------------------
def test_f058_f079_decoder_escapes_peer_text_and_survives_non_objects(tmp_path):
    frames = b''
    for payload in (json.dumps({'method': '\x1b]52;c;cHduZWQ=\x07\x1b[2Jhidden'}).encode(), b'[1,2]', b'"x"'):
        frames += len(payload).to_bytes(4, 'big') + b'\0' + payload
    fake = tmp_path / 'bin'
    fake.mkdir()
    (fake / 'tshark').write_text('#!/bin/sh\nprintf "1\\t1.0\\t0\\t10.0.0.1\\t179\\t10.0.0.2\\t5000\\t1\\t%s\\n" '
                                 f'"{frames.hex()}"\n')
    (fake / 'tshark').chmod(0o755)
    result = subprocess.run([sys.executable, str(ROOT / 'captures/analysis-20260714/decode_ncfed.py'), 'x.pcap',
                             str(tmp_path / 'events.json')], capture_output=True, text=True,
                            env={**os.environ, 'PATH': f'{fake}:{os.environ["PATH"]}'})
    assert result.returncode == 0, result.stderr
    assert '\x1b' not in result.stdout and '\x07' not in result.stdout and '\\x1b]52' in result.stdout
    assert 'non-object JSON list' in result.stdout and 'non-object JSON str' in result.stdout


# F-077 / F-078 -------------------------------------------------------------------------------------
def test_f077_qualification_checks_survive_optimize_flag():
    code = ('import ast,sys;src=open(sys.argv[1]).read();tree=ast.parse(src);'
            'assert not any(isinstance(n,ast.Assert) for n in ast.walk(tree)),"bare assert";'
            'ns={};exec(compile(ast.Module([n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="require"],[]),"q","exec"),ns);'
            'ns["require"](True,"ok")\ntry:\n    ns["require"](False,"wrong_code")\nexcept AssertionError as e:\n    print("raised",e)')
    result = subprocess.run([sys.executable, '-O', '-c', code, str(ROOT / 'labs/ha/qualify.py')],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == 'raised wrong_code'


def test_f078_transport_drop_is_not_recorded_as_quorum_proof():
    text = (ROOT / 'labs/ha/qualify.py').read_text()
    assert 'quorum_verified = isinstance(exc, HAError)' in text and "'quorum_loss_verified'" in text


# Appendix C #28 ------------------------------------------------------------------------------------
def test_c28_owned_subnet_uses_4096_buckets_inside_198_19():
    import ipaddress
    module = load('ollama_qualify_211', 'labs/ollama/qualify.py')
    subnets = {module.owned_subnet(f'netclaw-r05-{i}') for i in range(300)}
    assert all(ipaddress.ip_network(s).subnet_of(ipaddress.ip_network('198.19.0.0/16')) for s in subnets)
    assert all(ipaddress.ip_network(s).prefixlen == 28 for s in subnets)
    assert len(subnets) >= 285  # 256 buckets could never exceed 256 distinct subnets


# F-049 ---------------------------------------------------------------------------------------------
def test_f049_nso_defaults_to_https_and_legacy_http_form_still_migrates():
    sys.path.insert(0, str(ROOT / 'scripts/lib'))
    from mcp_environment import defaults_for, migrate_known_value
    assert defaults_for('nso-mcp')['NSO_SCHEME'] == 'https' and defaults_for('nso-mcp')['NSO_PORT'] == '443'
    assert migrate_known_value('nso-mcp', '${NSO_SCHEME:-http}', '${NSO_SCHEME}', '${NSO_SCHEME}') == '${NSO_SCHEME}'
    assert migrate_known_value('nso-mcp', '${NSO_PORT:-8080}', '${NSO_PORT}', '${NSO_PORT}') == '${NSO_PORT}'
    assert migrate_known_value('nso-mcp', 'http', '${NSO_SCHEME}', '${NSO_SCHEME}') == 'http'  # explicit stays
    with pytest.raises(ValueError):
        migrate_known_value('nso-mcp', '${NSO_SCHEME:-ftp}', '${NSO_SCHEME}', '${NSO_SCHEME}')


# F-031 / F-072 / F-080 -----------------------------------------------------------------------------
def test_f031_frr_image_has_no_baked_password_and_refuses_to_start_without_one(tmp_path):
    lab = ROOT / 'labs/multivendor-r1'
    assert 'chpasswd' not in (lab / 'frr-ssh/Dockerfile').read_text()
    assert 'netops123' not in (lab / 'README.md').read_text() + (ROOT / 'tests/multivendor/integration-lab.sh').read_text()
    result = subprocess.run(['bash', str(lab / 'frr-ssh/start.sh')], capture_output=True, text=True,
                            env={'PATH': os.environ['PATH'], 'NETOPS_PASSWORD': 'short'})
    assert result.returncode == 1 and 'NETOPS_PASSWORD' in result.stderr


def test_f072_f080_lab_credentials_are_not_committed_for_reuse():
    yaml = pytest.importorskip('yaml')
    assert 'never reuse it on a real device' in (ROOT / 'labs/multivendor-r1/srl-lab.clab.yml').read_text()
    testbed = yaml.safe_load((ROOT / 'testbed/testbed.yaml').read_text())
    creds = testbed['testbed']['credentials']
    assert creds['default']['password'] == '%ENV{NETCLAW_PASSWORD}' and creds['enable']['password'].startswith('%ENV{')
    sandbox = testbed['devices']['SANDBOX-R1']['connections']['ssh']['ssh_options']
    assert 'StrictHostKeyChecking=no' not in sandbox and '/dev/null' not in sandbox


# F-059 / F-068 -------------------------------------------------------------------------------------
def git_repo(tmp_path):
    shutil.copytree(ROOT / '.specify/extensions/git', tmp_path / '.specify/extensions/git')
    for argv in (['init', '-q'], ['config', 'user.email', 't@example.invalid'], ['config', 'user.name', 't'],
                 ['commit', '-q', '--allow-empty', '-m', 'init']):
        subprocess.run(['git', *argv], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


def test_f059_branch_json_is_escaped_without_jq_or_common_sh(tmp_path):
    repo = git_repo(tmp_path)
    bin_dir = tmp_path / 'nojq'
    bin_dir.mkdir()
    for tool in ('git', 'bash', 'sed', 'tr', 'grep', 'head', 'basename', 'dirname', 'mkdir', 'cat', 'printf', 'date', 'ls',
                 'sort', 'cut', 'wc', 'awk', 'find', 'cp', 'touch', 'tail', 'echo', 'test', 'readlink', 'pwd', 'xargs', 'uname'):
        found = shutil.which(tool)
        if found:
            (bin_dir / tool).symlink_to(found)
    name = 'feat"x\\y'
    result = subprocess.run(['bash', '.specify/extensions/git/scripts/bash/create-new-feature.sh', '--json', '--dry-run',
                             'demo feature'], cwd=repo, capture_output=True, text=True,
                            env={'PATH': str(bin_dir), 'HOME': str(tmp_path), 'GIT_BRANCH_NAME': name})
    line = [l for l in result.stdout.splitlines() if l.startswith('{')]
    assert line, result.stdout + result.stderr
    assert json.loads(line[-1])['BRANCH_NAME'] == name


def test_f068_auto_commit_refuses_secret_like_files(tmp_path):
    repo = git_repo(tmp_path)
    config = repo / '.specify/extensions/git/git-config.yml'
    config.write_text('auto_commit:\n  default: true\n')
    (repo / '.env').write_text('API_KEY=secret\n')
    (repo / 'notes.md').write_text('ok\n')
    script = '.specify/extensions/git/scripts/bash/auto-commit.sh'
    result = subprocess.run(['bash', script, 'after_specify'], cwd=repo, capture_output=True, text=True)
    assert result.returncode == 1 and '.env' in result.stderr
    log = subprocess.run(['git', 'log', '--oneline'], cwd=repo, capture_output=True, text=True).stdout
    assert len(log.splitlines()) == 1
    (repo / '.env').unlink()
    result = subprocess.run(['bash', script, 'after_specify'], cwd=repo, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert 'notes.md' in subprocess.run(['git', 'show', '--name-only'], cwd=repo, capture_output=True, text=True).stdout


# Appendix C #21 ------------------------------------------------------------------------------------
@pytest.mark.parametrize('value', ['example.com\nN2N_CERT_MODE=off', 'x\rY=1', 'a\0b'])
def test_c21_systemd_env_writer_refuses_line_injection(tmp_path, value):
    env = tmp_path / 'mesh.systemd.env'
    env.write_text('N2N_CERT_MODE=on\n')
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/write-env.py'), '--systemd', str(env), 'N2N_CLAW_DOMAIN'],
                            input=value, capture_output=True, text=True)
    assert result.returncode == 1 and env.read_text() == 'N2N_CERT_MODE=on\n'


def test_c21_systemd_env_writer_quotes_specials(tmp_path):
    env = tmp_path / 'mesh.systemd.env'
    subprocess.run([sys.executable, str(ROOT / 'scripts/write-env.py'), '--systemd', str(env), 'N2N_ACME_DNS_PROVIDER'],
                   input='godaddy" X=$(id)', check=True, capture_output=True, text=True)
    assert env.read_text() == 'N2N_ACME_DNS_PROVIDER="godaddy\\" X=$(id)"\n'
