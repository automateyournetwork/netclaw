#!/usr/bin/env python3
"""Provision two standalone protected services on a private Linux qualification host.

Run each phase explicitly. Only "probe" makes a billable model request. Never retry an unknown.
The production role launcher revalidates the immutable source, Python, profile and registry.
"""
import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mcp-servers/protocol-mcp'))
EXTRA = ('scripts/protected-enroll.py', 'scripts/protected-owner.py', 'scripts/protected-openclaw.py',
         'config/installer-runtime.json', 'config/enterprise-budgets.json',
         'scripts/protected-analysis-tool-broker.py', 'scripts/lib/protected_pyats_analysis.py')


def module(name):
    spec = importlib.util.spec_from_file_location(Path(name).stem, ROOT / name)
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private(path, folder=False):
    path = Path(path).absolute()
    info = path.lstat()
    kind = stat.S_ISDIR if folder else stat.S_ISREG
    require(path.resolve() == path and kind(info.st_mode) and info.st_uid == os.getuid()
            and not info.st_mode & 0o077 and (folder or info.st_nlink == 1), 'private_path_required')
    return path


def read(path):
    return json.loads(private(path).read_bytes())


def put(path, value):
    private(path.parent, True)
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True).encode()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600), 'wb') as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return path


def freeze(root):
    """Pin controlled runtime modules only, never recursively copy a workspace or its state."""
    builder = module('labs/ha/r09_member.py')
    files = {name: ROOT / name for name in (*builder.SOURCE_EXTRA, *builder.PYATS_CLOSURE_EXTRA, *EXTRA)}
    for item in (ROOT / 'mcp-servers/protocol-mcp').rglob('*.py'):
        name = item.relative_to(ROOT)
        if not any(part in builder.SKIP_DIRS or part.startswith('.') for part in name.parts):
            files[str(name)] = item
    dest = root / 'source'
    dest.mkdir(mode=0o700)
    manifest = {}
    for name, src in sorted(files.items()):
        require(src.is_file() and src.resolve() == src and src.stat().st_uid in (0, os.getuid())
                and not src.stat().st_mode & 0o022, 'unsafe_pinned_source')
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, target)
        target.chmod(0o400)
        manifest[name] = digest(target)
    for directory, _, _ in os.walk(dest, topdown=False):
        Path(directory).chmod(0o500)
    file = put(root / 'source-manifest.json', {'schemaVersion': 1, 'files': manifest})
    builder.role_module().validate_source(dest, file, digest(file))
    return {'source_root': str(dest), 'source_manifest': str(file), 'source_manifest_sha256': digest(file)}


def locked(name):
    return ['--require-hashes', '--only-binary=:all:', '--link-mode=copy', '-r',
            str(ROOT / f'labs/foundry/{name}-linux-amd64.txt')]


def build(root):
    builder = module('labs/ha/r09_member.py')
    roles = root / 'roles'
    roles.mkdir(mode=0o700)
    venv, manifest = builder.build_env(roles, locked('roles'), label='frozen', base_python=sys.executable)
    file = put(roles / 'python-manifest.json', manifest)
    env = builder.verify_env(venv / 'bin/python', venv, file, digest(file), digest(venv / 'bin/python'))
    put(roles / 'env.json', env)


def calculator(root):
    module('scripts/apply-subnet-summary.py').apply(root / 'calc')
    venv = root / 'cvenv'
    venv.mkdir(mode=0o700)
    subprocess.run([sys.executable, '-I', '-B', '-m', 'venv', '--without-pip', venv], check=True)
    python = venv / 'bin/python'
    subprocess.run(['uv', 'pip', 'install', '--python', python, *locked('calculator')], check=True)
    subprocess.run([python, '-I', '-B', ROOT / 'labs/foundry/qualify_member.py', 'schema', root],
                   cwd=root, timeout=60, check=True, stdout=subprocess.DEVNULL)
    # uv can leave a 0666 .lock. Freeze the entire fresh copy, never chmod a shared installer cache.
    for directory, _, names in os.walk(venv, topdown=False):
        for name in names:
            path = Path(directory) / name
            if not path.is_symlink():
                require(path.is_file() and path.stat().st_nlink == 1, 'calculator_file_refused')
                path.chmod(0o500 if os.access(path, os.X_OK) else 0o400)
        Path(directory).chmod(0o500)
    profile = module('scripts/protected-mcp-profile.py').materialize(
        kind='subnet_summary', python=python, source=root / 'calc',
        skill=root / 'skill/subnet-calculator/SKILL.md', arguments={'cidr': '192.0.2.0/26'},
        input_schema=read(root / 'schema.json'), output=root / 'mcp-profile.json')
    require(profile['input_schema_sha256'] == '9ffaa707cb607c81dc02e055b8d6aa81fe31c296ed0e8c505df788f51c44f14d',
            'calculator_schema_changed')


def guard_token(path):
    env = private(path)
    require(env.stat().st_size < 8192 and ',' not in str(env), 'guard_file_refused')
    lines = env.read_bytes().splitlines()
    fields = dict(line.partition(b'=')[::2] for line in lines)
    key = fields.get(b'FOUNDRY_API_KEY', b'')
    token = fields.get(b'DEFENSECLAW_GATEWAY_TOKEN', b'')
    require(len(lines) == 2 and re.fullmatch(rb'[!-~]{16,4096}', key) and key[:1] not in (b"'", b'"')
            and re.fullmatch(rb'[A-Za-z0-9_-]{43}', token) and token != key, 'guard_credential_refused')
    return token.decode('ascii')


def stage_key(key_file, secret_dir, capability=None):
    """Generate a guard-only bind on tmpfs. Existing two-field secret files can be referenced directly."""
    directory = private(secret_dir, True)
    require(directory.is_relative_to('/dev/shm') and
            subprocess.check_output(['/usr/bin/stat', '-f', '-c', '%T', directory]).strip() == b'tmpfs',
            'tmpfs_required')
    key_file = private(key_file)
    require(key_file.stat().st_size <= 4097, 'guard_credential_refused')
    key = key_file.read_bytes().removesuffix(b'\n')
    token = private(capability).read_bytes() if capability else secrets.token_urlsafe(32).encode()
    require(re.fullmatch(rb'[!-~]{16,4096}', key) and key[:1] not in (b"'", b'"')
            and re.fullmatch(rb'[A-Za-z0-9_-]{43}', token) and token != key, 'guard_credential_refused')
    put(directory / 'guard.env', b'FOUNDRY_API_KEY=' + key + b'\nDEFENSECLAW_GATEWAY_TOKEN=' + token + b'\n')


def profile(root, a):
    from bgp.federation import protected_docker as docker, protected_hosted as hosted, protected_openclaw as oc
    inputs = module('scripts/lib/foundry_build.py')
    deployment = a.deployment
    model = dict(schema_version=1, provider=hosted.FOUNDRY_PROVIDER, model=deployment, egress_host=a.host,
                 max_output_tokens=a.output_tokens, call_timeout_seconds=a.call_seconds, task_timeout_seconds=a.task_seconds)
    hosted.validate_profile(model)
    guard_token(a.guard_env)
    images = read(root / 'images.json')
    inputs.check_images(images)
    template = inputs.source(inputs.TEMPLATE)
    config = put(root / 'guard-config.yaml', template.replace(b'__DEPLOYMENT__', deployment.encode('ascii')))
    runtime = dict(state_dir=str(root / 'execution'), docker='/usr/bin/docker', docker_host='unix:///run/docker.sock',
                   agent_image=images['agent_image'], relay_image=images['relay_image'], relay_transport='unix',
                   sandbox_address_pool='198.18.0.0/15', guard_token_env='NETCLAW_R04_GUARD_TOKEN',
                   hosted=model, mcp=read(root / 'mcp-profile.json'),
                   guard=dict(image=images['guard_image'], config_file=str(config), config_sha256=digest(config),
                              policy_manifest_sha256=inputs.POLICY, env_file=str(private(a.guard_env))),
                   model_profile=dict(provider=model['provider'], model=deployment, runtime_kind='openclaw',
                                      runtime_version=oc.CURRENT, profile_id=hosted.profile_id(model),
                                      guard_policy_sha256='0' * 64, profile_revision='0' * 64))
    if a.device_config:
        runtime['pyats'] = read(a.device_config)
    docker.validate_runtime_fields(runtime)
    pins = docker.revision_bindings(runtime)
    runtime['model_profile'].update({k: pins[k] for k in ('guard_policy_sha256', 'profile_revision')})
    docker.analysis_binding(runtime)
    put(root / 'runtime.json', runtime)


def launch_spec(root, role):
    home = root / role
    state = home / 'netclaw-federation'
    border = role == 'border'
    profile = state / 'protected-profile.json'
    reg = state / ('endpoints.json' if border else 'member-registry.json')
    ports = (48179, 48180) if border else (48181, 48182)
    contract = {**read(root / 'frozen.json'), 'schemaVersion': 1 if border else 2,
                'installation_id': read(profile)['identity']['installation_id'], 'role': role,
                'runtime_kind': 'openclaw', 'control_only': border, 'home': str(home),
                'origin': read(home / 'netclaw-hud/enterprise.json')['origin'] if border else None,
                'environment': {'BGP_API_PORT': str(ports[0]), 'BGP_LISTEN_PORT': str(ports[1])},
                'registry': str(reg), 'registry_sha256': digest(reg), 'profile_sha256': digest(profile)}
    if not border:
        contract['guard_token_file'] = str(state / 'guard-capability')
    path = put(root / (role + '.json'), contract)
    module('scripts/lib/protected_role.py').validate(path)


def role_args(root, role, action):
    path = root / (role + '.json')
    cfg, _ = module('scripts/lib/protected_role.py').validate(path)
    require(cfg['role'] == role and cfg['home'] == str(root / role), 'wrong_service')
    return [cfg['python'], '-I', '-S', '-B', str(root / 'source/scripts/protected-role.py'),
            '--contract', str(path), action]


def provision(root, origin, password_file):
    from bgp.federation import certs
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    setup = module('scripts/enterprise-setup.py')
    require(module('scripts/lib/protected_role.py').standalone_origin(origin, {}), 'exact_https_origin_required')
    password = private(password_file)
    require(not (root / 'border').exists() and not (root / 'member').exists(), 'fresh_homes_required')
    env = read(root / 'roles/env.json')
    module('scripts/lib/protected_role.py').validate_python_environment(env)
    put(root / 'frozen.json', {**env, **freeze(root)})
    home = root / 'border'
    setup.provision_border(home, origin, 'foundry')
    state = home / 'netclaw-federation'
    identity = read(state / 'protected-profile.json')['identity']
    mgr = FederationManager(base_dir=str(home / 'n2n'))
    try:
        app_ca, _ = RiskManager(mgr).ensure_risk_ca()
    finally:
        mgr.close()
    name = 'border.foundry.test'
    ca, signer = certs.create_risk_ca('foundry-transport')
    cert, key = certs.issue_cert(ca, signer, name, san=name)
    caf, crt, pem = [put(home / n, v.encode()) for n, v in
                     [('ca.pem', ca), ('transport.crt', cert), ('transport.key', key)]]
    entries = []
    for service, port in [('in2n', 48183), ('en2n', 48184)]:
        internal = service == 'in2n'
        entries.append(dict(id=service, service=service, direction='listen', transport='direct_tcp',
                            bind_host='127.0.0.1', bind_port=port, routing_host='127.0.0.1', routing_port=port,
                            tls_server_name=name, ca_file=str(caf), cert_file=str(crt), key_file=str(pem),
                            profile='in2n-tls-exporter-v1' if internal else 'en2n-tls13-v1', address_ref=service,
                            application_identity=identity['identity'] if internal else 'as65001-4.4.4.4',
                            application_trust=app_ca if internal else certs.key_fingerprint(cert)))
    put(state / 'endpoints.json', dict(schemaVersion=2, installationId=identity['installation_id'],
                                      revision=1, entries=entries))
    entry = {k: v for k, v in entries[0].items() if k not in ('bind_host', 'bind_port', 'cert_file', 'key_file')}
    put(root / 'packet.json', dict(schemaVersion=1, runtime_kind='openclaw', member_id='foundry/analysis',
                                  border=identity, registration=dict(entry, direction='dial')))
    subprocess.run([env['python'], '-I', '-B', root / 'source/scripts/protected-owner.py', '--home', home,
                    'bootstrap-local', '--name', 'owner', '--display-name', 'Qualification owner',
                    '--password-file', password], check=True, stdout=subprocess.DEVNULL)
    launch_spec(root, 'border')


def checked_runtime(root, runtime_file):
    from bgp.federation import protected_docker as docker, protected_hosted as hosted, protected_openclaw as oc
    inputs = module('scripts/lib/foundry_build.py')
    runtime = read(runtime_file)
    require(docker.validate_runtime_fields(runtime) in ('combined', 'mcp') and hosted.is_foundry(runtime['hosted'])
            and runtime['model_profile']['runtime_version'] == oc.CURRENT
            and runtime['state_dir'] == str(root / 'execution') and runtime['mcp'] == read(root / 'mcp-profile.json')
            and runtime['guard_token_env'] == 'NETCLAW_R04_GUARD_TOKEN', 'foundry_runtime_required')
    binding = docker.revision_bindings(runtime)
    require(all(binding[k] == runtime['model_profile'][k] for k in ('guard_policy_sha256', 'profile_revision')),
            'runtime_pin_changed')
    guard = runtime['guard']
    inputs.check_images(dict(agent_image=runtime['agent_image'], relay_image=runtime['relay_image'],
                             guard_image=guard['image']))
    raw = private(guard['config_file']).read_bytes()
    expected = inputs.source(inputs.TEMPLATE).replace(b'__DEPLOYMENT__', runtime['hosted']['model'].encode('ascii'))
    require(raw == expected and hashlib.sha256(raw).hexdigest() == guard['config_sha256']
            and guard['policy_manifest_sha256'] == inputs.POLICY, 'guard_configuration_changed')
    return runtime, guard_token(guard['env_file'])


def probe_report(operation, result, receipt, calls, elapsed):
    """Only counts, fixed status, public hashes and protocol information may leave the host."""
    requests = receipt.get('requests', [])
    tool = result['tool_evidence']
    require(calls == ['subnet_calculator'] and result['usage']['tool_calls'] == 1
            and result['usage']['inference_calls'] == 2 and isinstance(tool, dict)
            and tool.get('independent_verification') is True and tool.get('mcp_calls') == 1
            and tool['arguments'] == {'cidr': '192.0.2.0/26'}
            and tool['output']['first_address'] == '192.0.2.0' and tool['output']['last_address'] == '192.0.2.63',
            'calculator_result_unverified')
    require(receipt.get('operation_id') == operation and receipt.get('upstream_attempt_count') == 2
            and len(requests) == 2 and all(row.get('state') == 'finished' and row.get('upstream_status') == 200
                                           and row.get('upstream_attempt_count') == 1 for row in requests),
            'provider_receipt_unverified')
    return dict(status='completed', seconds=round(elapsed, 2), tool_calls=1, inference_calls=2,
                upstream_attempts=2, independent_verification=True)


def probe(root):
    """A single fixed, billable preflight. Never accepts arbitrary prompts, tools or device bindings."""
    from bgp.federation import protected_docker as docker
    require(not any(os.path.lexists(root / name) for name in ('probe-attempt.json', 'probe-report.json',
                                                              'member', 'enrollment-attempt.json')),
            'probe_not_replayable')
    runtime, token = checked_runtime(root, root / 'runtime.json')
    require(docker.validate_runtime_fields(runtime) == 'mcp' and 'analysis_skills' not in runtime
            and runtime['mcp']['kind'] == 'subnet_summary', 'calculator_only_required')
    payload = module('labs/foundry/qualify_member.py').calculator_payload(runtime, '192.0.2.0/26')
    operation = payload['operation_id']
    calls = []

    async def gate(proposed, invoke):
        require(not calls and proposed == payload['tool_call'] and proposed['tool'] == 'subnet_calculator',
                'unexpected_tool_request')
        calls.append(proposed['tool'])
        return await invoke()

    os.environ[runtime['guard_token_env']] = token
    try:
        executor = docker.DockerExecutor(runtime, manager=SimpleNamespace())
    finally:
        del os.environ[runtime['guard_token_env']]
    start = time.monotonic()
    report = dict(schemaVersion=1, scope='local-executor', provider='microsoft-foundry', api='responses',
                  images=module('scripts/lib/foundry_build.py').EXPECTED,
                  policy_manifest_sha256=runtime['guard']['policy_manifest_sha256'])
    try:
        put(root / 'probe-attempt.json', dict(operation_id=operation, replay_allowed=False))
        try:
            result = asyncio.run(executor.run(payload, gate))
            receipt = read(root / 'execution' / operation / 'guard/provider-receipt.json')
            report.update(probe_report(operation, result, receipt, calls, time.monotonic() - start))
        except Exception as exc:
            code = getattr(exc, 'code', None)
            if type(exc) is ValueError:
                code = str(exc)
            report.update(status='refused_or_unknown', seconds=round(time.monotonic() - start, 2),
                          gate_calls=len(calls), code=code if isinstance(code, str) and
                          re.fullmatch('[a-z_]{3,80}', code) else 'unconfirmed')
        put(root / 'probe-report.json', report)
        print(json.dumps(report, sort_keys=True))
        require(report['status'] == 'completed', 'probe_incomplete')
    finally:
        executor.fence.close()


def enroll(root, runtime_file):
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    from bgp.federation import protected_contract as contract
    home = root / 'member'
    require(not any(os.path.lexists(root / name) for name in
                    ('member', 'enroll.token', 'enrollment-attempt.json', 'enrolled.json')), 'never_replay_enrollment')
    runtime, capability = checked_runtime(root, runtime_file)
    role_args(root, 'border', 'validate')
    env = read(root / 'frozen.json')
    require(not (root / 'probe-attempt.json').exists() or
            read(root / 'probe-report.json').get('status') == 'completed', 'unresolved_probe')
    put(root / 'enrollment-attempt.json', dict(packet_sha256=digest(private(root / 'packet.json')),
                                               runtime_sha256=digest(runtime_file), replay_allowed=False))
    mgr = FederationManager(base_dir=str(root / 'border/n2n'))
    try:
        token = RiskManager(mgr).issue_token(ttl_seconds=300)['token']
        one_use = put(root / 'enroll.token', token.encode())
    finally:
        mgr.close()
    try:
        completed = subprocess.run([env['python'], '-I', '-B', root / 'source/scripts/protected-enroll.py',
                                    '--home', home, 'enroll', '--packet', root / 'packet.json',
                                    '--token-file', one_use], check=True, stdout=subprocess.PIPE, timeout=90)
    finally:
        one_use.unlink()
    receipt = json.loads(completed.stdout.splitlines()[-1])
    put(root / 'enrolled.json', receipt)
    require(receipt['state'] == 'enrolled' and receipt['local_generation_retained']
            and not receipt['replay_allowed'], 'enrollment_unconfirmed')
    identity = {k: receipt[k] for k in ('installation_id', 'member_id', 'enrollment_generation')}
    identity['key_id'] = receipt['member_key_id']
    # v3 permissions come exclusively from the owner's grant. Never advertise a v1 tool.
    catalog = dict(member=identity, model_profiles=[runtime['model_profile']], tools=[])
    contract.validate_catalog_entry(catalog)
    state = home / 'netclaw-federation'
    put(state / 'guard-capability', capability.encode())
    put(state / 'protected-profile.json', dict(schemaVersion=1, role='member', identity=identity,
                                              border=receipt['border'], catalog=catalog, runtime=runtime))
    launch_spec(root, 'member')


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('build')
    commands.add_parser('images')
    commands.add_parser('calculator')
    p = commands.add_parser('probe', help='One calculator operation and up to two billable model calls')
    p.add_argument('--confirm', required=True, choices=['two-model-calls-one-calculator'])
    p = commands.add_parser('stage-key')
    p.add_argument('--key-file', type=Path, required=True)
    p.add_argument('--secret-dir', type=Path, required=True)
    p.add_argument('--capability-file', type=Path)
    p = commands.add_parser('profile')
    p.add_argument('--host', required=True)
    p.add_argument('--deployment', required=True)
    p.add_argument('--guard-env', type=Path, required=True)
    p.add_argument('--device-config', type=Path)
    p.add_argument('--output-tokens', type=int, default=1024)
    p.add_argument('--call-seconds', type=int, default=90)
    p.add_argument('--task-seconds', type=int, default=180)
    p = commands.add_parser('border')
    p.add_argument('--origin', required=True)
    p.add_argument('--password-file', required=True, type=Path)
    commands.add_parser('enroll').add_argument('--runtime', required=True, type=Path)
    for cmd in ('run', 'validate'):
        commands.add_parser(cmd).add_argument('role', choices=('border', 'member'))
    a = parser.parse_args()
    root = private(a.root, True)
    require(not root.is_relative_to(ROOT) and not ROOT.is_relative_to(root), 'separate_state_required')
    if a.command == 'build':
        build(root)
    elif a.command == 'images':
        require(not (root / 'images.json').exists() and not (root / 'calc').exists(), 'fresh_build_required')
        put(root / 'images.json', module('scripts/lib/foundry_build.py').images(root))
    elif a.command == 'calculator':
        calculator(root)
    elif a.command == 'probe':
        probe(root)
    elif a.command == 'stage-key':
        stage_key(a.key_file, a.secret_dir, a.capability_file)
    elif a.command == 'profile':
        profile(root, a)
    elif a.command == 'border':
        provision(root, a.origin, a.password_file)
    elif a.command == 'enroll':
        enroll(root, a.runtime)
    else:
        args = role_args(root, a.role, a.command)
        os.execv(args[0], args)
    print(json.dumps({'phase': a.command, 'completed': True}))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        code = str(exc) if type(exc) is ValueError else getattr(exc, 'code', None)
        reason = code if isinstance(code, str) and re.fullmatch('[a-z_]{3,80}', code) else type(exc).__name__
        print(json.dumps({'error': reason}), file=sys.stderr)
        sys.exit(1)
