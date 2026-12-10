#!/usr/bin/env python3
"""R09 local HA execution member (Mac, arm64): private-file builder, one step per subcommand.

This only generates and validates private files. It never starts Docker, a model, a guard, a Border
connection or any role process, never touches the offline enrollment key (`identity/root.key` of the
Border deployment is not read; a member needs only the public anchor certificate), and never modifies
product files. The member attaches OUTBOUND: it dials every manifest node's `endpoints.in2n`
(host=public IP, port=7444, TLS server_name=the node DNS name) trusting only `transport-ca.crt`. There is
no per-member address, env or profile field for this; the signed manifest and `transport_ca_file` in
`ha-config.json` are the whole dial configuration (ha/internal.py MemberAttachments.connect).

Usage (all take --root; `identity` creates it fresh, 0700):
  r09_member.py plan                         print the ordered runbook (what you and the parent run)
  r09_member.py identity --root R            member key/cert/binding + public cluster inputs
  r09_member.py freeze --root R              closed, read-only member source closure + manifest
  r09_member.py python-env --root R          reuse the verified immutable 3.12 env (or --build via uv)
  r09_member.py artifacts --root R           model store copy, guard config/env/capability, native source
  (owner runs the printed `qualify.py prepare` to start the confined model namespace)
  r09_member.py materialize --root R         home, ha-config, profile, catalog, schema-3 contract
  r09_member.py validate --root R            the production role validator + closure import check
NetBox flavor (hosted Sonnet via the DefenseClaw guard + the exact reviewed NetBox read; spec 182):
  r09_member.py identity --root R --flavor netbox      (everything after reads the flavor from state.json)
  r09_member.py freeze / python-env --root R           (unchanged)
  r09_member.py netbox-env --root R [--build --yes-network | --env VENV]   immutable fastmcp<3 env for the NetBox MCP
  NETBOX_TOKEN=... ANTHROPIC_API_KEY=... r09_member.py artifacts --root R [--netbox-url URL]   (secrets from the
        environment only, written 0600 to guard.env / the credential file, never printed, logged or stored in state)
  r09_member.py materialize / validate --root R        (no model namespace and no qualify.py for this flavor)
pyATS flavor (hosted Sonnet via the guard + the exact reviewed `show version` of ONE IOS-XE IOL device, e.g. a CML node; spec 182):
  r09_member.py identity --root R --flavor pyats ; freeze ; python-env           (freeze also pins the broker + adapter scripts)
  r09_member.py pyats-env --root R [--env VENV] [--device R1]    verify + record the R02 pyATS env (25.2, mcp 2.x, pinned Unicon digest)
  ANTHROPIC_API_KEY=... r09_member.py artifacts --root R [--pyats-testbed TB] [--known-hosts-file KH]   (device credentials are read from
        the owner testbed and written 0600 to artifacts/pyats-credential; the strict host key is scanned unless a file is given)
  r09_member.py materialize / validate --root R
  The pyats flavor's artifacts/materialize/validate import the tool-contract schema, which needs the mcp SDK: run them with the
  member's own 3.12 environment python (R04A venv), not the 3.10 builder venv.
Files whose raw bytes the launcher pins (ha-config, profile, manifests, contract) are written in canonical
JSON and digested over those exact bytes. All *_file paths are absolute, canonical, symlink-free.
"""
import argparse
import copy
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
import uuid
from datetime import date

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
HOME = Path.home()
DEFAULT_DEPLOYMENT = HOME / '.local/share/netclaw/r09-20261109'
R05 = HOME / '.local/share/netclaw/roadmap-r05-20261105/local-member'
R04A = HOME / '.local/share/netclaw/roadmap-r04a-owner-20261104/local-member'
SOURCE_TREES = ('mcp-servers/protocol-mcp',)
SOURCE_EXTRA = ('scripts/federation-control.py', 'scripts/protected-role.py', 'scripts/lib/protected_role.py',
                'scripts/write-env.py', 'scripts/runtime-selection.py', 'config/hermes-hud-compatibility.json',
                'labs/ollama/qualify.py')
SKIP_DIRS = {'tests', '__pycache__', '.pytest_cache'}
SKIP_SUFFIX = ('.md', '.pyc')
MEMBER_REQUIREMENTS = ['cryptography==50.0.2', 'pyOpenSSL==26.4.0', 'service-identity==26.1.0', 'httpx>=0.27',
                       'websockets>=12.0,<17', 'PyYAML>=6.0', 'h2>=4.1', 'qrcode>=7.4',
                       # The executor imports these lazily, after claiming an operation.
                       # Pin the qualified runtime here as well as in reused Mac homes.
                       'mcp==2.3.0', 'fastmcp==4.0.11', 'uvicorn==0.54.0', 'starlette==1.10.0']
TOOL_LIMITS = {'inference_timeout_ms': 60000, 'tool_timeout_ms': 30000, 'max_inference_calls': 2,
               'max_tool_calls': 1, 'max_output_bytes': 262144}
GUARD_ENV_VARIABLE = 'DEFENSECLAW_GATEWAY_TOKEN'
GUARD_TOKEN_ENV = 'NETCLAW_R09_GUARD_TOKEN'
FLAVORS = ('ollama', 'netbox', 'pyats', 'subnet')
# pyATS flavor (spec 182): the exact reviewed `show version` read of ONE IOS-XE IOL device (a CML node on the owner's LAN) over
# strict-host-key SSH, as an HA member on the same hosted Sonnet profile. The pinned pyATS/genie/unicon 25.2 environment is
# the R02 runtime already on this Mac; the effect runs behind the same HA effect admission as the other tools.
R02_PYATS_RUNTIME = HOME / '.local/share/netclaw/roadmap-r02-r05-20261102/pyats-runtime'
PYATS_UPSTREAM_FILES = ('pyats_mcp_server.py', 'pyats_testbed_builder.py', 'pyats_tasks.py')
PYATS_CLOSURE_EXTRA = ('scripts/protected-tool-broker.py', 'scripts/lib/protected_pyats.py',
                       'scripts/named-device-tool-broker.py')
PYATS_DEFAULT_TESTBED = REPO / 'testbed/testbed.yaml'
PYATS_DEVICE = 'R1'
PYATS_ARGUMENTS = {'device_name': PYATS_DEVICE, 'command': 'show version', 'timeout': 30, 'retries': 1}
PYATS_CREDENTIAL_NAMES = ('PYATS_R02_USERNAME', 'PYATS_R02_PASSWORD', 'PYATS_R02_ENABLE_PASSWORD')
PYATS_TOOL_LIMITS = dict(TOOL_LIMITS, tool_timeout_ms=120000)  # SSH login + one command through an IOL node, with margin
PYATS_SSH_PREFIX = '-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o UserKnownHostsFile='
# NetBox flavor. The MCP server pins fastmcp<3 (mcp 1.x), so it needs its own immutable env, separate from the
# member env that runs mcp 2.x. Tool arguments are the single exact reviewed read; id 27 exists on demo.netbox.dev.
NETBOX_MCP_REQUIREMENTS = ['fastmcp>=2.14.0,<3', 'requests>=2.31.0', 'httpx>=0.28.1', 'pydantic>=2.0',
                           'pydantic-settings>=2.0']
NETBOX_FIELDS = ['id', 'name', 'status', 'site', 'device_type', 'last_updated']
NETBOX_ARGUMENTS = {'object_type': 'dcim.device', 'object_id': 27, 'fields': NETBOX_FIELDS, 'brief': False}
HOSTED_MODEL = 'claude-sonnet-4-6'  # the model the existing guard image pins; see protected_hosted.GUARD_IMAGE_MODEL
HOSTED_LIMITS = {'max_output_tokens': 1024, 'call_timeout_seconds': 60, 'task_timeout_seconds': 180}
PROVIDER_KEY_ENV = 'ANTHROPIC_API_KEY'
NETBOX_TOKEN_ENV = 'NETBOX_TOKEN'
NETBOX_URL_ENV = 'NETBOX_URL'
HARNESS_VERSION = '2026.7.1-2'
# protected_docker.guard_health_probe(None) (every non-Ollama guard) queries the guard's management API on this port.
# The R05 DefenseClaw config the hosted config is derived from uses 18970 (the Ollama probe port), so it is rewritten.
HOSTED_GUARD_API_PORT = 4001


class MemberRefused(SystemExit):
    pass


def need(value, code):
    if not value:
        raise MemberRefused('refused:' + code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_private(path, value):
    """Create-only 0600 file. Dict/list values are written canonically; bytes verbatim."""
    raw = value if isinstance(value, bytes) else canonical(value)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    return sha(raw)


def read_private(path, maximum=8 * 1024 * 1024):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077, 'private_file_required')
        return stream.read(maximum + 1)


def private_dir(path):
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    need(path.resolve() == path and path.stat().st_uid == os.getuid(), 'canonical_private_directory_required')
    return path


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def secret_from_environment(name, environ=None):
    """A credential value from the process environment only. Never printed, logged or stored; refusals name the
    variable, never the value. The value is written once to a 0600 create-only file by the caller."""
    value = (os.environ if environ is None else environ).get(name)
    need(isinstance(value, str) and value != '', 'secret_missing:' + name)
    need(value.isascii() and value.strip() == value and '\n' not in value and '\r' not in value
         and 8 <= len(value) <= 4096 and all(32 < ord(ch) < 127 for ch in value), 'secret_shape:' + name)
    return value


def write_hosted_guard_env(path, provider_key, token):
    """guard.env exactly as protected-guard.py (hosted mode) loads it: the two reviewed names, distinct values."""
    need(provider_key != token, 'distinct_guard_credentials_required')
    return write_private(path, (PROVIDER_KEY_ENV + '=' + provider_key + '\n' + GUARD_ENV_VARIABLE + '=' + token + '\n').encode())


def hosted_profile(model=HOSTED_MODEL):
    return {'schema_version': 1, 'provider': 'anthropic', 'model': model, 'egress_host': 'api.anthropic.com',
            **HOSTED_LIMITS}


# The Anthropic Sonnet 4.6 DefenseClaw guard configuration that was qualified for the hosted member (R04A cloud plan,
# config_version 9). Its hash is the one that directory's manifest.json pins. A config derived from the Ollama config
# was refused by the real guard (`provider "" is not supported by DefenseClaw guardrail`): it lacked llm_role
# judge_and_agent, the llm/api_key_env/forward_custom_headers shape, gateway.fleet_mode/token_env and ai_discovery,
# and set allow_empty_providers/allow_unknown_llm_domains false. So hosted flavors use the qualified file verbatim.
QUALIFIED_GUARD_CONFIG = HOME / '.local/share/netclaw/roadmap-r04a-20261103/cloud-plan/member-inputs/guard-config.yaml'
QUALIFIED_GUARD_CONFIG_SHA256 = '1fdc7ab50a660051a1f5283eec65ff3d947f05b6518602157d8e455a8f7fa26b'
QUALIFIED_GUARD_MODEL = 'claude-sonnet-4-6'


def load_qualified_guard_config(path=None):
    path = Path(path or QUALIFIED_GUARD_CONFIG)
    need(path.is_file(), 'qualified_guard_config_missing:' + str(path))
    raw = path.read_bytes()
    need(sha(raw) == QUALIFIED_GUARD_CONFIG_SHA256, 'qualified_guard_config_changed')
    return raw


def hosted_guard_config(raw_config, model):
    """The hosted guard configuration: the qualified Anthropic file, unchanged unless a different model is requested.

    protected-guard.py (hosted mode) demands: every `base_url` is the loopback provider fence, every `api_key_env` is
    DEFENSECLAW_LLM_KEY, every `model:` is anthropic/<model the guard image pins>, `data_dir` is /guard, no inline key
    and `forward_custom_headers` false; protected_docker.guard_health_probe(None) needs gateway.api_port 4001. All hold
    in the qualified file, so it is returned byte for byte for its own model (config_sha256 then equals the qualified
    pin). Only the model string is substituted for another model, which also needs a rebuilt guard image. The real
    key is never in this file: it reaches only guard.env."""
    need(isinstance(raw_config, bytes) and b'api_key:' not in raw_config, 'guard_config_shape')
    text = raw_config.decode('utf-8', 'strict')
    need(text.count('anthropic/' + QUALIFIED_GUARD_MODEL) == 3, 'guard_config_model_shape')
    if model != QUALIFIED_GUARD_MODEL:
        text = text.replace('anthropic/' + QUALIFIED_GUARD_MODEL, 'anthropic/' + model)
    for required in ('data_dir: /guard\n', '  llm_role: judge_and_agent\n', '  api_port: %d\n' % HOSTED_GUARD_API_PORT,
                     '  fleet_mode: disabled\n', '  token_env: DEFENSECLAW_GATEWAY_TOKEN\n', '  base_url: http://127.0.0.1:18888\n'):
        need(required in text, 'guard_config_shape')
    return text.encode()


_ROLE = []


def role_module():
    if not _ROLE:
        _ROLE.append(load_module('r09_member_protected_role', REPO / 'scripts/lib/protected_role.py'))
    return _ROLE[0]


def use_source(root):
    """Compute bindings against the frozen closure when it exists (never a mixed source process)."""
    frozen = Path(root) / 'source/mcp-servers/protocol-mcp'
    directory = frozen if frozen.is_dir() else REPO / 'mcp-servers/protocol-mcp'
    if 'bgp' not in sys.modules and str(directory) not in sys.path:
        sys.path.insert(0, str(directory))


def state_path(root):
    return Path(root) / 'state.json'


def load_state(root):
    root = Path(root).resolve()
    need(root.is_dir() and (root / 'state.json').exists(), 'run_root_required')
    return root, json.loads(read_private(root / 'state.json'))


def save_state(root, state):
    path = Path(root) / 'state.json'
    tmp = Path(root) / 'state.json.new'
    if tmp.exists():
        tmp.unlink()
    write_private(tmp, state)
    os.replace(tmp, path)


def closure_files(flavor=None):
    files = {}
    for base in SOURCE_TREES:
        for path in sorted((REPO / base).rglob('*')):
            relative = path.relative_to(REPO)
            if (path.is_file() and not path.is_symlink() and not any(p in SKIP_DIRS for p in relative.parts)
                    and not path.name.endswith(SKIP_SUFFIX) and path.name != 'pytest.ini'):
                files[str(relative)] = path
    for name in SOURCE_EXTRA + (PYATS_CLOSURE_EXTRA if flavor == 'pyats' else ()):
        need((REPO / name).is_file(), 'closure_file_missing:' + name)
        files[name] = REPO / name
    return files


# --------------------------------------------------------------------------------------------- identity
def cmd_identity(args):
    use_source(args.root)
    from bgp.federation import protected_contract as c
    from bgp.federation.certs import create_self_signed
    from bgp.federation.ha.config import verify_manifest
    deployment = Path(args.deployment).absolute()
    inputs = {'manifest': deployment / 'identity/manifest.json', 'anchor': deployment / 'identity/root.crt',
              'transport_ca': deployment / 'transport/transport-ca.crt', 'summary': deployment / 'summary.json'}
    for label, path in inputs.items():
        need(path.is_file(), 'deployment_input_missing:' + label)
    root = Path(args.root).resolve()  # macOS: /tmp and /var are symlinks; the launcher needs canonical paths
    need(not root.exists(), 'fresh_root_required')
    private_dir(root)
    cluster = private_dir(root / 'cluster')
    # Public inputs only. The offline `root.key` is deliberately never opened.
    anchor = inputs['anchor'].read_text()
    manifest_raw = inputs['manifest'].read_bytes()
    verified = verify_manifest(manifest_raw, anchor, expected_key_id=c.key_id(anchor))
    write_private(cluster / 'manifest.json', manifest_raw)
    write_private(cluster / 'root.crt', anchor.encode())
    write_private(cluster / 'transport-ca.crt', inputs['transport_ca'].read_bytes())
    identity = private_dir(root / 'identity')
    suffix = secrets.token_hex(16)  # spec 211 F-014: 128-bit member-id suffix (was 24-bit, birthday-collides ~5k)
    certificate, key = create_self_signed('r09/member-' + suffix, days=args.days)
    write_private(identity / 'member.crt', certificate.encode())
    write_private(identity / 'member.key', key.encode())
    flavor = getattr(args, 'flavor', 'ollama')
    need(flavor in FLAVORS, 'flavor_refused')
    binding = {'installation_id': str(uuid.uuid4()),
               'member_id': {'netbox': 'nc182-r09/netbox-', 'pyats': 'nc182-r09/pyats-', 'subnet': 'nc182-r09/hsubnet-'}.get(flavor, 'nc182-r09/mac-subnet-') + suffix,
               'key_id': c.key_id(certificate), 'enrollment_generation': str(uuid.uuid4())}
    c.validate_binding(binding, 'member')
    need(all(binding['installation_id'] != n['installation_id'] and binding['key_id'] != n['key_id']
             for n in verified.nodes), 'member_border_identity_collision')
    write_private(identity / 'member.json', {'binding': binding, 'certificate': certificate})
    name = 'netclaw-r08-r09m-' + suffix  # qualify.py (spec 179) requires this exact owner-name shape
    dial = [{'node': n['identity'], 'host': n['endpoints']['in2n']['host'], 'port': n['endpoints']['in2n']['port'],
             'server_name': n['endpoints']['in2n']['server_name']} for n in verified.nodes]
    save_state(root, {'schema_version': 1, 'name': name, 'deployment': str(deployment), 'binding': binding,
                      'cluster_id': verified.cluster_id, 'generation': verified.generation, 'steps': ['identity'],
                      'flavor': flavor})
    return {'root': str(root), 'member': binding, 'flavor': flavor, 'enrollment_packet': str(identity / 'member.json'),
            'outbound_dial': dial, 'anchor_key_id': c.key_id(anchor), 'name': name}


# ----------------------------------------------------------------------------------------------- freeze
def cmd_freeze(args):
    root, state = load_state(args.root)
    need(not (root / 'source').exists(), 'source_already_frozen')
    files = closure_files(state.get('flavor'))
    need(1 <= len(files) <= 20000 and sum(p.stat().st_size for p in files.values()) <= 64 * 1024 * 1024, 'source_bound')
    manifest = {'schemaVersion': 1, 'files': {name: sha(path.read_bytes()) for name, path in files.items()}}
    destination = private_dir(root / 'source')
    for name, path in files.items():
        target = destination / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        os.chmod(target, 0o500 if os.access(path, os.X_OK) else 0o400)
    for directory, _, _ in os.walk(destination, topdown=False):
        os.chmod(directory, 0o500)
    manifest_sha = write_private(root / 'source-manifest.json', manifest)
    state['source_manifest_sha256'] = manifest_sha
    state['steps'].append('freeze')
    save_state(root, state)
    return {'source_files': len(files), 'source_manifest_sha256': manifest_sha}


# ------------------------------------------------------------------------------------------- python env
def env_manifest(venv):
    venv = Path(venv)
    files, links = {}, {}
    for directory, dirs, names in os.walk(venv, followlinks=False):
        for name in dirs + names:
            p = Path(directory) / name
            relative = str(p.relative_to(venv))
            if p.is_symlink():
                links[relative] = os.readlink(p)
            elif p.is_file():
                files[relative] = sha(p.read_bytes())
    return {'schemaVersion': 1, 'files': files, 'symlinks': links}


def verify_env(python, env, manifest_file, manifest_sha, python_sha):
    cfg = {'python': str(python), 'python_env': str(env), 'python_env_manifest': str(manifest_file),
           'python_env_manifest_sha256': manifest_sha, 'python_sha256': python_sha}
    role_module().validate_python_environment(cfg)
    return cfg


def build_env(root, requirements=None, label='python', base_python=None):
    """Network step (uv/pip). Immutable 3.12 env recipe used by R04A: a read-only copy of the
    interpreter, a venv whose bin/python links to it, every file hashed, nothing writable."""
    base = Path(base_python or '/opt/homebrew/opt/python@3.12/bin/python3.12').resolve()
    need(base.exists(), 'python312_missing:brew install python@3.12')
    probe = subprocess.run([str(base), '-I', '-c', 'import sys; print("%d.%d" % sys.version_info[:2])'],
                           capture_output=True, text=True, check=True)
    need(probe.stdout.strip() == '3.12', 'python312_required')
    work = private_dir(Path(root) / label)
    native = private_dir(work / 'native')
    target = native / 'python3.12'
    shutil.copyfile(base, target)
    os.chmod(target, 0o500)
    venv = work / 'venv'
    subprocess.run([str(base), '-m', 'venv', '--without-pip', str(venv)], check=True)
    uv = shutil.which('uv')
    need(uv, 'uv_missing')
    subprocess.run([uv, 'pip', 'install', '--python', str(venv / 'bin/python'), *(requirements or MEMBER_REQUIREMENTS)], check=True)
    for name in ('python', 'python3', 'python3.12'):
        link = venv / 'bin' / name
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(target if name == 'python' else 'python')
    for directory, _, names in os.walk(venv, topdown=False, followlinks=False):
        for name in names:
            p = Path(directory) / name
            if not p.is_symlink():
                os.chmod(p, 0o500 if os.access(p, os.X_OK) else 0o400)
        os.chmod(directory, 0o500)
    os.chmod(native, 0o500)
    return venv, env_manifest(venv)


def cmd_python_env(args):
    root, state = load_state(args.root)
    need(not (root / 'python-env.json').exists(), 'python_env_already_recorded')
    if args.build:
        need(args.yes_network, 'build_needs_--yes-network')
        venv, manifest = build_env(root, base_python=args.base_python)
        raw = canonical(manifest)
        source_env, source_manifest = venv, None
        manifest_sha = write_private(root / 'python-env-manifest.json', raw)
    else:
        source_env = Path(args.env or R04A / 'venv')
        source_manifest = Path(args.env_manifest or R04A / 'python-env-manifest.json')
        raw = source_manifest.read_bytes()
        manifest_sha = write_private(root / 'python-env-manifest.json', raw)
    python = source_env / 'bin/python'
    python_sha = sha(python.resolve().read_bytes())
    verify_env(python, source_env, root / 'python-env-manifest.json', manifest_sha, python_sha)
    record = {'python': str(python), 'sha256': python_sha, 'environment': str(source_env),
              'manifest_file': str(root / 'python-env-manifest.json'), 'manifest_sha256': manifest_sha}
    write_private(root / 'python-env.json', record)
    state['steps'].append('python-env')
    save_state(root, state)
    return record


# ------------------------------------------------------------------------------------------ netbox env
def cmd_netbox_env(args):
    """Immutable Python env for the NetBox MCP server (fastmcp<3), recorded for the artifacts step."""
    root, state = load_state(args.root)
    need(state.get('flavor') == 'netbox', 'netbox_flavor_required')
    need(not (root / 'netbox-env.json').exists(), 'netbox_env_already_recorded')
    if args.build:
        need(args.yes_network, 'build_needs_--yes-network')
        venv, _ = build_env(root, NETBOX_MCP_REQUIREMENTS, 'netbox-python', base_python=args.base_python)
    else:
        need(args.env, 'netbox_env_or_build_required')
        venv = Path(args.env).resolve()
    python = venv / 'bin/python'
    need(python.exists() and python.parent.resolve() == python.parent, 'netbox_env_python_missing')
    record = {'python': str(python), 'environment': str(venv)}
    write_private(root / 'netbox-env.json', record)
    state['steps'].append('netbox-env')
    save_state(root, state)
    return record


_SCHEMA_LISTING = """import asyncio, json, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
python, home, source, policy, origin = sys.argv[1:6]
async def main():
    env = {'PATH': '/usr/bin:/bin', 'HOME': home, 'PYTHONPATH': source, 'PYTHONDONTWRITEBYTECODE': '1',
           'PYTHON_DOTENV_DISABLED': '1', 'LOG_LEVEL': 'ERROR', 'TRANSPORT': 'stdio', 'VERIFY_SSL': 'true',
           'NETBOX_URL': origin, 'NETBOX_TOKEN': 'nbt_schemalisting.placeholder', 'NETCLAW_NETBOX_POLICY': policy}
    params = StdioServerParameters(command=python, args=['-B', '-m', 'netbox_mcp_server.server', '--transport', 'stdio'],
                                   env=env, cwd=home)
    with open('/dev/null', 'w') as errors:
        async with stdio_client(params, errlog=errors) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                await session.initialize()
                listing = await session.list_tools()
                tools = [t for t in listing.tools if t.name == 'netbox_get_object_by_id']
                assert len(tools) == 1
                print(json.dumps(tools[0].inputSchema, sort_keys=True))
asyncio.run(main())
"""


def list_netbox_schema(python, source_root, scratch, origin):
    """Actual tools/list from the real server process. tools/list contacts no NetBox: the token is a placeholder
    and the policy file only names the one URL a later real call would be allowed to read."""
    scratch = private_dir(scratch)
    policy = scratch / 'http-policy.json'
    write_private(policy, {'schemaVersion': 1, 'url': origin + '/api/dcim/devices/27/', 'params': {'fields': ','.join(NETBOX_FIELDS)}})
    done = subprocess.run([python, '-B', '-c', _SCHEMA_LISTING, python, str(scratch), str(Path(source_root) / 'src'),
                           str(policy), origin], capture_output=True, text=True, timeout=120, cwd=str(scratch),
                          env={'PATH': '/usr/bin:/bin', 'HOME': str(scratch)})
    need(done.returncode == 0 and done.stdout.strip(), 'netbox_schema_listing_failed:' + done.stderr.strip()[-200:])
    schema = json.loads(done.stdout)
    need(isinstance(schema, dict) and schema.get('type') == 'object', 'netbox_schema_shape')
    return schema


def artifacts_netbox(root, state, args):
    for step in ('freeze', 'python-env', 'netbox-env'):
        need(step in state['steps'], step + '_first')
    use_source(root)
    from bgp.federation import protected_hosted as hosted
    from bgp.federation import protected_mcp as mcp_source  # import before the profile script: keeps one source closure
    template = json.loads(Path(args.template or R05 / 'runtime-template.json').read_text())
    runtime = copy.deepcopy(template['runtime'])
    origin = (args.netbox_url or os.environ.get(NETBOX_URL_ENV) or '').rstrip('/')
    need(origin, 'netbox_url_required:' + NETBOX_URL_ENV)
    mcp_source.origin(origin)  # exact https origin or refused
    model = args.hosted_model
    need(model in hosted.ALLOWED_MODELS, 'hosted_model_refused')
    need(model == hosted.GUARD_IMAGE_MODEL or args.guard_image, 'model_needs_rebuilt_guard_image:pass --guard-image sha256:<new digest>')
    if args.guard_image:
        need(re.fullmatch('sha256:[0-9a-f]{64}', args.guard_image), 'guard_image_digest_shape')
        runtime['guard']['image'] = args.guard_image
    hosted.validate_profile(hosted_profile(model))
    provider_key = secret_from_environment(PROVIDER_KEY_ENV)
    netbox_token = secret_from_environment(NETBOX_TOKEN_ENV)
    need(provider_key != netbox_token and not provider_key.startswith('nbt_'), 'provider_key_shape')
    env_python = json.loads(read_private(root / 'netbox-env.json'))
    artifacts = private_dir(root / 'artifacts')
    # Guard: derived public config pinned by hash; secrets only in guard.env (read-only mount, guard process only).
    guard_raw = hosted_guard_config(load_qualified_guard_config(), model)
    need(provider_key.encode() not in guard_raw, 'provider_key_in_guard_config')
    guard_sha = write_private(artifacts / 'guard-config.yaml', guard_raw)
    os.chmod(artifacts / 'guard-config.yaml', 0o400)
    token = secrets.token_urlsafe(32)
    need(re.fullmatch('[A-Za-z0-9_-]{43}', token) and token != provider_key, 'guard_token_shape')
    write_hosted_guard_env(artifacts / 'guard.env', provider_key, token)
    write_private(artifacts / 'guard-capability', token.encode())
    # NetBox MCP: reviewed upstream package + the managed HTTP compatibility patch, frozen read-only.
    native = private_dir(artifacts / 'native-netbox')
    package = private_dir(native / 'src/netbox_mcp_server')
    upstream = REPO / 'mcp-servers/netbox-mcp-server/src/netbox_mcp_server'
    for path in sorted(upstream.glob('*.py')):
        shutil.copyfile(path, package / path.name)
    compat = load_module('r09_netbox_compat', REPO / 'scripts/netbox-compat.py')
    compat.apply(str(native))  # refuses any unreviewed netbox_client.py; copies lib/netbox_http.py as netclaw_http.py
    for directory, dirs, names in os.walk(native):
        for name in names:
            os.chmod(Path(directory) / name, 0o400)
    for directory, _, _ in os.walk(native, topdown=False):
        os.chmod(directory, 0o500)
    skill_dir = private_dir(artifacts / 'netbox-reconcile')
    skill = (REPO / 'workspace/skills/netbox-reconcile/SKILL.md').read_bytes()
    write_private(skill_dir / 'SKILL.md', skill)
    os.chmod(skill_dir / 'SKILL.md', 0o400)
    credential = artifacts / 'netbox-credential'
    write_private(credential, ('NETBOX_TOKEN=' + netbox_token + '\n').encode())
    schema = list_netbox_schema(env_python['python'], native, artifacts / 'schema-listing', origin)
    write_private(artifacts / 'netbox-input-schema.json', schema)
    profile_script = load_module('r09_mcp_profile', REPO / 'scripts/protected-mcp-profile.py')
    binding = profile_script.materialize(kind='netbox', python=env_python['python'], source=str(native), skill=str(skill_dir / 'SKILL.md'),
                                         arguments=NETBOX_ARGUMENTS, input_schema=schema, output=artifacts / 'mcp-netbox.json',
                                         netbox_origin=origin, credential_file=str(credential))
    mcp_source.validate_binding(binding, arguments=NETBOX_ARGUMENTS)  # full file/closure/env/credential validation now
    home = root / 'home'
    runtime.pop('ollama', None)
    runtime.update(state_dir=str(home / 'netclaw-federation/runtime'), guard_token_env=GUARD_TOKEN_ENV,
                   hosted=hosted_profile(model), mcp=binding)
    runtime['guard'].update(config_file=str(artifacts / 'guard-config.yaml'), env_file=str(artifacts / 'guard.env'),
                            config_sha256=guard_sha)
    runtime['model_profile'] = {'provider': 'anthropic', 'model': model, 'runtime_kind': 'openclaw',
                                'runtime_version': HARNESS_VERSION, 'profile_id': hosted.profile_id(hosted_profile(model)),
                                'guard_policy_sha256': '0' * 64, 'profile_revision': '0' * 64}
    write_private(root / 'runtime-template.json', runtime)
    shutil.rmtree(artifacts / 'schema-listing', ignore_errors=True)
    state['hosted_model'] = model
    state['netbox_origin'] = origin
    state['steps'].append('artifacts')
    save_state(root, state)
    return {'artifacts': str(artifacts), 'netbox_origin': origin, 'hosted_model': model,
            'guard_config_sha256': guard_sha, 'selection_sha256': binding['selection_sha256'],
            'secrets': 'written 0600 to artifacts/guard.env and artifacts/netbox-credential; not printed or stored in state',
            'model_namespace': 'none (hosted flavor): do not run qualify.py'}



# ------------------------------------------------------------------------------------------- pyats env
_PYATS_ENV_CHECK = """import importlib.metadata as m, importlib.util, json, sys
sys.path.insert(0, sys.argv[1])
import protected_pyats as p
for name, want in p.NATIVE_VERSIONS.items():
    assert m.version(name) == want, name
from mcp.server.mcpserver import MCPServer  # the broker child serves with the mcp 2.x server
p.validate_native_policy({'devices': {sys.argv[2]: {'os': 'iosxe', 'platform': 'iol'}}}, sys.argv[2])
print('pyats-env-ok')
"""


def cmd_pyats_env(args):
    """Record the immutable R02 pyATS environment after proving it matches the pinned Unicon source digest."""
    root, state = load_state(args.root)
    need(state.get('flavor') == 'pyats', 'pyats_flavor_required')
    need(not (root / 'pyats-env.json').exists(), 'pyats_env_already_recorded')
    # The R02 runtime path is a symlink to its generation directory; the product requires canonical, symlink-free paths.
    env = Path(args.env or R02_PYATS_RUNTIME).resolve()
    need(env.is_absolute() and env.is_dir(), 'pyats_env_path_not_a_directory')
    python = env / 'bin/python'
    need(python.exists() and os.access(python, os.X_OK), 'pyats_env_python_missing')
    config = (env / 'pyvenv.cfg').read_text()
    need(re.search(r'^include-system-site-packages\s*=\s*false\s*$', config, re.M | re.I), 'pyats_env_system_site_refused')
    resolved = python.resolve()
    need(not resolved.stat().st_mode & 0o022 and resolved.stat().st_uid in (0, os.getuid()), 'pyats_env_python_writable')
    upstream = env / 'upstream'
    sources = {}
    for name in PYATS_UPSTREAM_FILES:
        path = upstream / name
        need(path.is_file() and not path.is_symlink() and not path.stat().st_mode & 0o022, 'pyats_upstream_missing:' + name)
        sources[name] = sha(path.read_bytes())
    done = subprocess.run([str(python), '-I', '-B', '-c', _PYATS_ENV_CHECK, str(REPO / 'scripts/lib'), args.device],
                          capture_output=True, text=True, timeout=180, env={'PATH': '/usr/bin:/bin', 'HOME': str(root)})
    need(done.returncode == 0 and done.stdout.strip() == 'pyats-env-ok', 'pyats_env_unqualified:' + done.stderr.strip()[-240:])
    record = {'python': str(python), 'environment': str(env), 'python_sha256': sha(resolved.read_bytes()),
              'upstream': str(upstream / 'pyats_mcp_server.py'), 'source_sha256': sources,
              'upstream_sha256': sources['pyats_mcp_server.py'], 'native_policy': 'pass', 'device': args.device}
    write_private(root / 'pyats-env.json', record)
    state['steps'].append('pyats-env')
    save_state(root, state)
    return record


def read_testbed_credentials(path, device):
    """(document, username, password, enable) from the owner's testbed; values never leave this function except
    into the 0600 credential file. Refuses a testbed that does not carry the three reviewed credentials."""
    import yaml
    document = yaml.safe_load(Path(path).read_text())
    need(isinstance(document, dict) and device in (document.get('devices') or {}), 'pyats_device_missing:' + device)
    credentials = (document.get('testbed') or {}).get('credentials') or {}
    try:
        username, password = credentials['default']['username'], credentials['default']['password']
        enable = credentials['enable']['password']
    except (KeyError, TypeError):
        raise MemberRefused('refused:pyats_testbed_credentials_missing') from None
    for value in (username, password, enable):
        need(isinstance(value, str) and value and value.isascii() and '\n' not in value and '\r' not in value
             and not any(ord(ch) < 32 for ch in value), 'pyats_credential_shape')
    return document, username, password, enable


def device_endpoint(document, device):
    connections = document['devices'][device].get('connections') or {}
    names = [n for n in connections if n != 'defaults']
    need(len(names) == 1 and isinstance(connections[names[0]], dict), 'pyats_single_connection_required')
    connection = connections[names[0]]
    need(connection.get('protocol') == 'ssh' and connection.get('ip'), 'pyats_ssh_connection_required')
    import ipaddress
    host = str(ipaddress.ip_address(str(connection['ip'])))
    port = int(connection.get('port', 22))
    need(1 <= port <= 65535, 'pyats_port')
    return host, port


def scan_known_hosts(host, port):
    done = subprocess.run(['ssh-keyscan', '-T', '8', '-p', str(port), '-t', 'rsa,ecdsa,ed25519', host],
                          capture_output=True, text=True, timeout=60)
    lines = [line for line in done.stdout.splitlines() if line and not line.startswith('#')]
    need(lines, 'pyats_host_key_scan_empty')
    return ('\n'.join(lines) + '\n').encode()


def artifacts_pyats(root, state, args):
    for step in ('freeze', 'python-env', 'pyats-env'):
        need(step in state['steps'], step + '_first')
    use_source(root)
    from bgp.federation import protected_hosted as hosted
    from bgp.federation import protected_docker  # import before the profile script: keeps one source closure
    pyats_adapter = load_module('r09_protected_pyats', root / 'source/scripts/lib/protected_pyats.py')
    template = json.loads(Path(args.template or R05 / 'runtime-template.json').read_text())
    runtime = copy.deepcopy(template['runtime'])
    model = args.hosted_model
    need(model in hosted.ALLOWED_MODELS, 'hosted_model_refused')
    need(model == hosted.GUARD_IMAGE_MODEL or args.guard_image, 'model_needs_rebuilt_guard_image:pass --guard-image sha256:<new digest>')
    if args.guard_image:
        need(re.fullmatch('sha256:[0-9a-f]{64}', args.guard_image), 'guard_image_digest_shape')
        runtime['guard']['image'] = args.guard_image
    hosted.validate_profile(hosted_profile(model))
    provider_key = secret_from_environment(PROVIDER_KEY_ENV)
    env_record = json.loads(read_private(root / 'pyats-env.json'))
    device = env_record['device']
    source_testbed = Path(args.pyats_testbed or PYATS_DEFAULT_TESTBED)
    need(source_testbed.is_file(), 'pyats_testbed_missing')
    document, username, password, enable = read_testbed_credentials(source_testbed, device)
    need(provider_key not in (username, password, enable), 'provider_key_shape')
    host, port = device_endpoint(document, device)
    artifacts = private_dir(root / 'artifacts')
    # Guard (hosted): derived public config pinned by hash; the provider key reaches only guard.env.
    guard_raw = hosted_guard_config(load_qualified_guard_config(), model)
    need(provider_key.encode() not in guard_raw, 'provider_key_in_guard_config')
    guard_sha = write_private(artifacts / 'guard-config.yaml', guard_raw)
    os.chmod(artifacts / 'guard-config.yaml', 0o400)
    token = secrets.token_urlsafe(32)
    need(re.fullmatch('[A-Za-z0-9_-]{43}', token) and token != provider_key, 'guard_token_shape')
    write_hosted_guard_env(artifacts / 'guard.env', provider_key, token)
    write_private(artifacts / 'guard-capability', token.encode())
    # Strict host key policy: a pre-scanned file (--known-hosts-file) or a scan of the device now; pinned by hash.
    known_raw = Path(args.known_hosts_file).read_bytes() if args.known_hosts_file else scan_known_hosts(host, port)
    need(known_raw.strip() and len(known_raw) <= 16384 and b'\0' not in known_raw, 'pyats_known_hosts_shape')
    known_hosts = artifacts / 'known_hosts'
    known_sha = write_private(known_hosts, known_raw)
    # The reviewed minimal testbed: credential references only (the values go to the 0600 credential file).
    connections = {'defaults': {'class': 'unicon.Unicon'},
                   'ssh': {'protocol': 'ssh', 'ip': host, 'port': port, 'ssh_options': PYATS_SSH_PREFIX + str(known_hosts)}}
    reviewed = {'testbed': {'name': 'r09-pyats-member', 'credentials': {
                    'default': {'username': '%ENV{PYATS_R02_USERNAME}', 'password': '%ENV{PYATS_R02_PASSWORD}'},
                    'enable': {'password': '%ENV{PYATS_R02_ENABLE_PASSWORD}'}}},
                'devices': {device: {'os': 'iosxe', 'platform': 'iol', 'type': 'router', 'connections': connections}}}
    import yaml
    testbed_raw = yaml.safe_dump(reviewed, sort_keys=False).encode()
    testbed_sha = write_private(artifacts / 'testbed.yaml', testbed_raw)
    from types import SimpleNamespace
    pyats_adapter.validate_document(reviewed, device)  # the adapter's own gate, before anything is signed
    endpoint = pyats_adapter.endpoint_identity(device, SimpleNamespace(os='iosxe', connections=connections))
    endpoint_sha = sha(json.dumps(endpoint, sort_keys=True, separators=(',', ':')).encode())
    credential = artifacts / 'pyats-credential'
    write_private(credential, ('PYATS_R02_USERNAME=%s\nPYATS_R02_PASSWORD=%s\nPYATS_R02_ENABLE_PASSWORD=%s\n'
                               % (username, password, enable)).encode())
    frozen_scripts = root / 'source/scripts'
    pyats = {'python': env_record['python'], 'upstream': env_record['upstream'], 'upstream_sha256': env_record['upstream_sha256'],
             'source_sha256': env_record['source_sha256'],
             'adapter_sha256': {'protected-tool-broker.py': sha((frozen_scripts / 'protected-tool-broker.py').read_bytes()),
                                'lib/protected_pyats.py': sha((frozen_scripts / 'lib/protected_pyats.py').read_bytes())},
             'testbed': str(artifacts / 'testbed.yaml'), 'testbed_sha256': testbed_sha,
             'known_hosts': str(known_hosts), 'known_hosts_sha256': known_sha, 'endpoint_sha256': endpoint_sha,
             'credential_env': sorted(PYATS_CREDENTIAL_NAMES), 'credential_file': str(credential)}
    home = root / 'home'
    for key in ('ollama', 'mcp', 'relay_transport'):
        runtime.pop(key, None)
    runtime.update(state_dir=str(home / 'netclaw-federation/runtime'), guard_token_env=GUARD_TOKEN_ENV,
                   hosted=hosted_profile(model), pyats=pyats)
    runtime['guard'].update(config_file=str(artifacts / 'guard-config.yaml'), env_file=str(artifacts / 'guard.env'),
                            config_sha256=guard_sha)
    runtime['model_profile'] = {'provider': 'anthropic', 'model': model, 'runtime_kind': 'openclaw',
                                'runtime_version': HARNESS_VERSION, 'profile_id': hosted.profile_id(hosted_profile(model)),
                                'guard_policy_sha256': '0' * 64, 'profile_revision': '0' * 64}
    protected_docker.validate_runtime_fields(runtime)  # exact field set + hosted profile now
    write_private(root / 'runtime-template.json', runtime)
    state['hosted_model'] = model
    state['pyats_device'] = {'name': device, 'host': host, 'port': port}
    state['steps'].append('artifacts')
    save_state(root, state)
    return {'artifacts': str(artifacts), 'device': {'name': device, 'host': host, 'port': port, 'os': 'iosxe', 'platform': 'iol'},
            'hosted_model': model, 'guard_config_sha256': guard_sha, 'testbed_sha256': testbed_sha,
            'endpoint_sha256': endpoint_sha, 'known_hosts_sha256': known_sha,
            'secrets': 'device credentials from the owner testbed and the provider key written 0600 to artifacts/pyats-credential '
                       'and artifacts/guard.env; not printed or stored in state',
            'model_namespace': 'none (hosted flavor): do not run qualify.py'}


# ---------------------------------------------------------------------------------------------- artifacts
def artifacts_subnet(root, state, args):
    """Hosted subnet-calculator member (spec 185): the qualified native summary calculator (stdlib `ipaddress`, no network,
    no credential) behind the hosted Sonnet guard. Guard pieces as the NetBox flavor; MCP pieces as the Ollama flavor."""
    need('freeze' in state['steps'], 'freeze_first')
    use_source(root)
    from bgp.federation.protected_calculator import SUMMARY_SOURCE_SHA256
    from bgp.federation import protected_hosted as hosted
    template = json.loads(Path(args.template or R05 / 'runtime-template.json').read_text())
    runtime = copy.deepcopy(template['runtime'])
    need(runtime['mcp']['kind'] == 'subnet_summary', 'qualified_native_template_required')
    model = args.hosted_model
    need(model in hosted.ALLOWED_MODELS and model == hosted.GUARD_IMAGE_MODEL, 'hosted_model_refused')
    hosted.validate_profile(hosted_profile(model))
    provider_key = secret_from_environment(PROVIDER_KEY_ENV)
    artifacts = private_dir(root / 'artifacts')
    guard_raw = hosted_guard_config(load_qualified_guard_config(), model)
    need(provider_key.encode() not in guard_raw, 'provider_key_in_guard_config')
    guard_sha = write_private(artifacts / 'guard-config.yaml', guard_raw)
    os.chmod(artifacts / 'guard-config.yaml', 0o400)
    token = secrets.token_urlsafe(32)
    need(re.fullmatch('[A-Za-z0-9_-]{43}', token) and token != provider_key, 'guard_token_shape')
    write_hosted_guard_env(artifacts / 'guard.env', provider_key, token)
    write_private(artifacts / 'guard-capability', token.encode())
    native_source = Path(runtime['mcp']['source_root']) / 'servers/subnetcalculator_mcp.py'
    raw = native_source.read_bytes()
    need(sha(raw) == SUMMARY_SOURCE_SHA256 == runtime['mcp']['source_sha256']['servers/subnetcalculator_mcp.py'], 'native_source_changed')
    native = private_dir(artifacts / 'native-subnet/servers')
    write_private(native / 'subnetcalculator_mcp.py', raw)
    os.chmod(native / 'subnetcalculator_mcp.py', 0o400)
    skill_dir = private_dir(artifacts / 'subnet-calculator')
    skill = (REPO / 'workspace/skills/subnet-calculator/SKILL.md').read_bytes()
    need(sha(skill) == runtime['mcp']['skill']['sha256'], 'skill_changed')
    write_private(skill_dir / 'SKILL.md', skill)
    os.chmod(skill_dir / 'SKILL.md', 0o400)
    manifest = Path(runtime['mcp']['python_manifest']).read_bytes()
    need(sha(manifest) == runtime['mcp']['python_manifest_sha256'], 'mcp_python_manifest_changed')
    write_private(artifacts / 'mcp-python-manifest.json', manifest)
    home = root / 'home'
    runtime.pop('ollama', None)
    runtime.update(state_dir=str(home / 'netclaw-federation/runtime'), guard_token_env=GUARD_TOKEN_ENV, hosted=hosted_profile(model))
    runtime['guard'].update(config_file=str(artifacts / 'guard-config.yaml'), env_file=str(artifacts / 'guard.env'),
                            config_sha256=guard_sha)
    runtime['mcp'].update(source_root=str(artifacts / 'native-subnet'), python_manifest=str(artifacts / 'mcp-python-manifest.json'))
    runtime['mcp']['skill'] = dict(runtime['mcp']['skill'], path=str(skill_dir / 'SKILL.md'))
    runtime['model_profile'] = {'provider': 'anthropic', 'model': model, 'runtime_kind': 'openclaw',
                                'runtime_version': HARNESS_VERSION, 'profile_id': hosted.profile_id(hosted_profile(model)),
                                'guard_policy_sha256': '0' * 64, 'profile_revision': '0' * 64}
    write_private(root / 'runtime-template.json', runtime)
    state['hosted_model'] = model
    state['steps'].append('artifacts')
    save_state(root, state)
    return {'artifacts': str(artifacts), 'hosted_model': model, 'guard_config_sha256': guard_sha,
            'secrets': 'written 0600 to artifacts/guard.env; not printed or stored in state',
            'model_namespace': 'none (hosted flavor): do not run qualify.py'}


def cmd_artifacts(args):
    root, state = load_state(args.root)
    if state.get('flavor') == 'netbox':
        return artifacts_netbox(root, state, args)
    if state.get('flavor') == 'pyats':
        return artifacts_pyats(root, state, args)
    if state.get('flavor') == 'subnet':
        return artifacts_subnet(root, state, args)
    need('freeze' in state['steps'], 'freeze_first')
    use_source(root)
    from bgp.federation import protected_ollama as model
    from bgp.federation.protected_calculator import SUMMARY_SOURCE_SHA256
    template = json.loads(Path(args.template or R05 / 'runtime-template.json').read_text())
    runtime = copy.deepcopy(template['runtime'])
    need(runtime['mcp']['kind'] == 'subnet_summary' and runtime['ollama']['family'] in (4, 6), 'qualified_native_template_required')
    artifacts = private_dir(root / 'artifacts')
    # Guard configuration is a public pinned file; the guard secret is fresh and never reused from R05.
    guard_config = Path(runtime['guard']['config_file']).read_bytes()
    need(sha(guard_config) == runtime['guard']['config_sha256'], 'guard_config_changed')
    write_private(artifacts / 'guard-config.yaml', guard_config)
    os.chmod(artifacts / 'guard-config.yaml', 0o400)
    token = secrets.token_urlsafe(32)
    need(re.fullmatch('[A-Za-z0-9_-]{43}', token), 'guard_token_shape')
    write_private(artifacts / 'guard.env', (GUARD_ENV_VARIABLE + '=' + token + '\n').encode())
    write_private(artifacts / 'guard-capability', token.encode())
    native_source = Path(runtime['mcp']['source_root']) / 'servers/subnetcalculator_mcp.py'
    raw = native_source.read_bytes()
    need(sha(raw) == SUMMARY_SOURCE_SHA256 == runtime['mcp']['source_sha256']['servers/subnetcalculator_mcp.py'], 'native_source_changed')
    native = private_dir(artifacts / 'native-subnet/servers')
    write_private(native / 'subnetcalculator_mcp.py', raw)
    os.chmod(native / 'subnetcalculator_mcp.py', 0o400)
    skill_dir = private_dir(artifacts / 'subnet-calculator')
    skill = (REPO / 'workspace/skills/subnet-calculator/SKILL.md').read_bytes()
    need(sha(skill) == runtime['mcp']['skill']['sha256'], 'skill_changed')
    write_private(skill_dir / 'SKILL.md', skill)
    os.chmod(skill_dir / 'SKILL.md', 0o400)
    manifest = Path(runtime['mcp']['python_manifest']).read_bytes()
    need(sha(manifest) == runtime['mcp']['python_manifest_sha256'], 'mcp_python_manifest_changed')
    write_private(artifacts / 'mcp-python-manifest.json', manifest)
    # Fresh copy of the pinned public model store (streamed, bounded, read-only), as R08 did.
    model.verify_store(runtime['ollama'])
    from labs.ha.real_runtime import copy_model_store
    copy_model_store(runtime['ollama']['model_store'], artifacts / 'models')
    new_model = dict(runtime['ollama'], model_store=str(artifacts / 'models'))
    model.verify_store(new_model)
    home = root / 'home'
    runtime.update(state_dir=str(home / 'netclaw-federation/runtime'), guard_token_env=GUARD_TOKEN_ENV, ollama=new_model)
    runtime['guard'].update(config_file=str(artifacts / 'guard-config.yaml'), env_file=str(artifacts / 'guard.env'))
    runtime['mcp'].update(source_root=str(artifacts / 'native-subnet'), python_manifest=str(artifacts / 'mcp-python-manifest.json'))
    runtime['mcp']['skill'] = dict(runtime['mcp']['skill'], path=str(skill_dir / 'SKILL.md'))
    write_private(root / 'runtime-template.json', runtime)
    state['steps'].append('artifacts')
    save_state(root, state)
    docker, docker_host = runtime['docker'], runtime['docker_host']
    env_python = json.loads(read_private(root / 'python-env.json'))['python'] if (root / 'python-env.json').exists() else sys.executable
    command = [env_python, '-B', str(root / 'source/labs/ollama/qualify.py'), 'prepare', '--docker', docker,
               '--docker-host', docker_host, '--state-dir', str(root / 'model'), '--owner-spec', '179',
               '--owner-name', state['name'], '--image', new_model['model_image'], '--model-store', str(artifacts / 'models'),
               '--name', state['name'] + '-model', '--family', str(new_model['family']), '--guard-uid', str(os.getuid()),
               '--model-uid', str(new_model['model_uid'])]
    return {'artifacts': str(artifacts), 'model_start_command_owner_runs': command}


# -------------------------------------------------------------------------------------------- materialize
def subnet_tool_selection(runtime):
    family = runtime.get('ollama', {}).get('family', 4)
    need(type(family) is int and family in (4, 6), 'qualified_native_family_required')
    tool = 'subnet_calculator' if family == 4 else 'subnet_calculator_v6'
    need(runtime['mcp']['tool'] == tool, 'native_tool_family_changed')
    return tool, {'cidr': '192.0.2.0/26' if family == 4 else '2001:db8::/64'}


def cmd_materialize(args):
    root, state = load_state(args.root)
    flavor = state.get('flavor', 'ollama')
    netbox, pyats = flavor == 'netbox', flavor == 'pyats'
    hosted_flavor = netbox or pyats or flavor == 'subnet'
    for step in ('identity', 'freeze', 'python-env', 'artifacts') + (('netbox-env',) if netbox else ()) + (('pyats-env',) if pyats else ()):
        need(step in state['steps'], step + '_first')
    if not hosted_flavor:
        need((root / 'model/profile.json').exists(), 'model_profile_missing:run the qualify.py prepare command first')
    need(not (root / 'home').exists(), 'home_already_materialized')
    use_source(root)
    from bgp.federation import protected_contract as c
    from bgp.federation.ha.config import verify_manifest
    from bgp.federation.manager import FederationManager
    from bgp.federation.protected_docker import revision_bindings, validate_runtime_fields
    from bgp.federation.risk import RiskManager
    cluster, identity = root / 'cluster', root / 'identity'
    anchor = (cluster / 'root.crt').read_text()
    manifest = verify_manifest(read_private(cluster / 'manifest.json'), anchor, expected_key_id=c.key_id(anchor))
    binding = state['binding']
    runtime = json.loads(read_private(root / 'runtime-template.json'))
    if not hosted_flavor:
        runtime['ollama'] = json.loads(read_private(root / 'model/profile.json'))
    bindings = revision_bindings(runtime)
    runtime['model_profile'].update({k: bindings[k] for k in ('guard_policy_sha256', 'profile_revision')})
    validate_runtime_fields(runtime)
    if pyats:
        arguments = dict(PYATS_ARGUMENTS, device_name=state['pyats_device']['name'])
        tool = {'tool': 'pyats_run_show_command', 'tool_schema_sha256': bindings['tool_schema_sha256'], 'arguments': arguments,
                'arguments_sha256': sha(canonical(arguments)), 'device_ref': arguments['device_name'],
                'inventory_revision': runtime['pyats']['testbed_sha256'], 'endpoint_sha256': runtime['pyats']['endpoint_sha256'],
                'limits': dict(PYATS_TOOL_LIMITS)}
    else:
        selected_tool, arguments = ('netbox_get_object_by_id', dict(NETBOX_ARGUMENTS)) if netbox else subnet_tool_selection(runtime)
        tool = {'tool': selected_tool,
                'tool_schema_sha256': bindings['tool_schema_sha256'], 'arguments': arguments,
                'arguments_sha256': sha(canonical(arguments)),
                'device_ref': 'dcim.device:%d' % arguments['object_id'] if netbox else arguments['cidr'],
                'inventory_revision': runtime['mcp']['selection_sha256'], 'endpoint_sha256': runtime['mcp']['endpoint_sha256'],
                'limits': dict(TOOL_LIMITS)}
    catalog = {'member': binding, 'model_profiles': [runtime['model_profile']], 'tools': [tool]}
    c.validate_catalog_entry(catalog)
    home = private_dir(root / 'home')
    for child in ('n2n', 'netclaw-federation', 'netclaw-hud'):
        private_dir(home / child)
    federation = home / 'netclaw-federation'
    write_private(home / 'netclaw-hud/installation.json', {'schemaVersion': 1, 'installationId': binding['installation_id']})
    write_private(federation / 'owner.json', {'schemaVersion': 1, 'installationId': binding['installation_id'],
                                              'kind': 'openclaw', 'home': str(home)})
    write_private(federation / 'ha-required.json', {'schema_version': 1, **manifest.audience})
    old = os.umask(0o077)
    try:
        db = FederationManager(base_dir=str(home / 'n2n'))
        RiskManager(db).set_role('member', risk_name=state['name'], enabled_stacks='in2n', self_member_id=binding['member_id'])
        db._conn.close()
    finally:
        os.umask(old)
    write_private(home / 'n2n/keys/self.crt', read_private(identity / 'member.crt'))
    write_private(home / 'n2n/keys/self.key', read_private(identity / 'member.key'))
    write_private(federation / 'guard-capability', read_private(root / 'artifacts/guard-capability'))
    config = {'schema_version': 1, 'role': 'member', 'manifest_file': str(cluster / 'manifest.json'),
              'anchor_certificate_file': str(cluster / 'root.crt'), 'anchor_key_id': c.key_id(anchor),
              'transport_ca_file': str(cluster / 'transport-ca.crt'),
              'certificate_file': str(identity / 'member.crt'), 'private_key_file': str(identity / 'member.key')}
    config_sha = write_private(federation / 'ha-config.json', config)
    profile = {'schemaVersion': 2, 'role': 'member', 'identity': binding, 'catalog': catalog, 'runtime': runtime,
               'ha': {'config_file': str(federation / 'ha-config.json'), 'config_sha256': config_sha}}
    profile_sha = write_private(federation / 'protected-profile.json', profile)
    python = json.loads(read_private(root / 'python-env.json'))
    contract = {'schemaVersion': 3, 'installation_id': binding['installation_id'], 'role': 'member', 'runtime_kind': 'openclaw',
                'control_only': False, 'home': str(home), 'source_root': str(root / 'source'),
                'python': python['python'], 'python_sha256': python['sha256'], 'python_env': python['environment'],
                'python_env_manifest': python['manifest_file'], 'python_env_manifest_sha256': python['manifest_sha256'],
                'source_manifest': str(root / 'source-manifest.json'),
                'source_manifest_sha256': state['source_manifest_sha256'], 'profile_sha256': profile_sha,
                'origin': None, 'guard_token_file': str(federation / 'guard-capability'),
                'environment': {'NETCLAW_LOCAL_AS': '65191' if pyats else '65190' if netbox else '65189',
                                'NETCLAW_ROUTER_ID': '127.0.0.11' if pyats else '127.0.0.10' if netbox else '127.0.0.9',
                                'N2N_DISPLAY_NAME': 'R09 pyATS member' if pyats else 'R09 NetBox member' if netbox else 'R09 Mac member',
                                'BGP_API_PORT': '18191' if pyats else '18190' if netbox else '18189', 'N2N_INVENTORY_REFRESH_S': '0'}}
    write_private(root / 'contract.json', contract)
    state['steps'].append('materialize')
    save_state(root, state)
    return {'contract': str(root / 'contract.json'), 'profile_sha256': profile_sha, 'ha_config_sha256': config_sha,
            'tool': {'tool': tool['tool'], 'arguments': arguments}}


# ------------------------------------------------------------------------------------------------ validate
def cmd_validate(args):
    root, state = load_state(args.root)
    need('materialize' in state['steps'], 'materialize_first')
    contract = root / 'contract.json'
    role = role_module()
    result = {'role_validate': None, 'closure_import': None}
    try:
        cfg, _ = role.validate(contract)
        result['role_validate'] = 'valid'
        result['control_only'] = cfg['control_only']
    except role.RoleRefused as exc:  # exact failing check, in-process (the launcher hides it by design)
        result['role_validate'] = 'refused:' + str(exc)
    if not args.skip_import_check and result['role_validate'] == 'valid':
        cfg = json.loads(read_private(contract))
        modules = ('bgp.federation.ha.factory, bgp.federation.ha.member, bgp.federation.protected_docker, '
                   'bgp.federation.protected_hosted, bgp.federation.ha.hosted_model_transport, bgp.federation.protected_mcp'
                   if state.get('flavor') in ('netbox', 'subnet') else
                   'bgp.federation.ha.factory, bgp.federation.ha.member, bgp.federation.protected_docker, '
                   'bgp.federation.protected_runtime, bgp.federation.protected_hosted, bgp.federation.ha.hosted_model_transport, '
                   'bgp.federation.ha.mcp_transport'
                   if state.get('flavor') == 'pyats' else
                   'bgp.federation.ha.factory, bgp.federation.ha.member, bgp.federation.protected_docker, '
                   'bgp.federation.protected_ollama, bgp.federation.protected_mcp')
        code = ("import sys; sys.path.insert(0, %r); import %s; "
                "from mcp.server.mcpserver import MCPServer; "
                "from starlette.responses import JSONResponse, Response; import uvicorn; print('closure-ok')"
                % (str(root / 'source/mcp-servers/protocol-mcp'), modules))
        done = subprocess.run([cfg['python'], '-I', '-B', '-c', code], capture_output=True, text=True, timeout=120)
        result['closure_import'] = 'ok' if done.returncode == 0 and done.stdout.strip() == 'closure-ok' else 'failed:' + done.stderr.strip()[-400:]
    return result


def cmd_plan(args):
    if getattr(args, 'flavor', 'ollama') == 'pyats':
        return {'order': [
            {'who': 'builder', 'step': 'identity --flavor pyats, freeze (adds the broker and adapter scripts), python-env (offline)'},
            {'who': 'builder', 'step': 'pyats-env: verify the R02 pyATS environment (versions 25.2, mcp 2.x, pinned Unicon digest) and record it'},
            {'who': 'owner', 'step': 'CML: lab NetClaw-Full-Topo started with R1 (IOS-XE IOL, SSH reachable from this Mac); '
                                     'source ~/netclaw/.env for ANTHROPIC_API_KEY then artifacts (reads device credentials from the owner testbed, '
                                     'scans the strict host key, writes 0600 files, prints no value)'},
            {'who': 'builder', 'step': 'materialize, validate'},
            {'who': 'parent', 'step': 'ENROLL: stop 3 Borders, wait for lease expiry, one-shot enroll_member with identity/member.json, restart Montreal first'},
            {'who': 'owner', 'step': 'start the member with the production launcher on the Mac'},
            {'who': 'parent', 'step': 'verify 3 attachments, then prepare/approve pyats_run_show_command R1 `show version` from the HUD or VS Code'}]}
    if getattr(args, 'flavor', 'ollama') == 'subnet':
        return {'order': [
            {'who': 'builder', 'step': 'identity --flavor subnet, freeze, python-env (offline)'},
            {'who': 'owner', 'step': 'source ~/netclaw/.env (ANTHROPIC_API_KEY into this shell only), then artifacts: guard.env 0600; no model namespace'},
            {'who': 'builder', 'step': 'materialize, validate'},
            {'who': 'parent', 'step': 'ENROLL as for the other members, start the member, verify attachments, run subnet_calculator 192.0.2.0/26'}]}
    if getattr(args, 'flavor', 'ollama') == 'netbox':
        return {'order': [
            {'who': 'builder', 'step': 'identity --flavor netbox, freeze, python-env (offline)'},
            {'who': 'owner', 'step': 'netbox-env --build --yes-network (uv installs fastmcp<3 etc. into an immutable env) or --env <prepared venv>'},
            {'who': 'owner', 'step': 'source ~/.openclaw/.env (exports NETBOX_URL, NETBOX_TOKEN, ANTHROPIC_API_KEY into this shell only), then '
                                     'artifacts: writes guard.env and the NetBox credential file 0600; no value is printed or stored'},
            {'who': 'builder', 'step': 'materialize, validate (no qualify.py and no model namespace for this flavor)'},
            {'who': 'parent', 'step': 'ENROLL: stop 3 Borders, wait 15 s, one-shot enroll_member with identity/member.json, restart Borders'},
            {'who': 'owner', 'step': 'start the member with the production launcher (same command as the calculator member)'},
            {'who': 'parent', 'step': 'verify 3 attachments, then prepare/approve netbox_get_object_by_id dcim.device 27 from the HUD or VS Code'}]}
    return {'order': [
        {'who': 'builder', 'step': 'identity, freeze, python-env, artifacts (this script, offline)'},
        {'who': 'owner', 'step': 'run the labs/ollama/qualify.py prepare command printed by `artifacts` (Docker; measures confinement)'},
        {'who': 'builder', 'step': 'materialize, validate'},
        {'who': 'parent', 'step': 'ENROLL: stop 3 Borders, wait 15 s, one-shot Authority.campaign + OperationLedger.enroll_member '
                                  'with identity/member.json as Border 0 on nne1, restart Borders (costs one epoch)'},
        {'who': 'owner', 'step': 'start the member: python-env/bin/python -I -B <root>/source/scripts/protected-role.py '
                                 '--contract <root>/contract.json run  (cwd=home, env PATH=/usr/bin:/bin HOME=<home>)'},
        {'who': 'parent', 'step': 'verify 3 attachments (journal/status), then HUD/VS Code subnet_calculator 192.0.2.0/26'}]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    plan = sub.add_parser('plan')
    plan.add_argument('--flavor', choices=FLAVORS, default='ollama')
    for name in ('identity', 'freeze', 'python-env', 'netbox-env', 'pyats-env', 'artifacts', 'materialize', 'validate'):
        p = sub.add_parser(name)
        p.add_argument('--root', required=True)
        if name == 'identity':
            p.add_argument('--deployment', default=str(DEFAULT_DEPLOYMENT))
            p.add_argument('--days', type=int, default=7)
            p.add_argument('--flavor', choices=FLAVORS, default='ollama')
        if name == 'netbox-env':
            p.add_argument('--env'); p.add_argument('--build', action='store_true'); p.add_argument('--yes-network', action='store_true')
            p.add_argument('--base-python', help='explicit host Python3.12 for a fresh immutable environment')
        if name == 'pyats-env':
            p.add_argument('--env', help='immutable pyATS venv (default: the R02 runtime on this Mac)')
            p.add_argument('--device', default=PYATS_DEVICE)
        if name == 'python-env':
            p.add_argument('--env'); p.add_argument('--env-manifest')
            p.add_argument('--base-python', help='explicit host Python3.12 for a fresh immutable environment')
            p.add_argument('--build', action='store_true'); p.add_argument('--yes-network', action='store_true')
        if name == 'artifacts':
            p.add_argument('--template')
            p.add_argument('--netbox-url', help='https origin (default: $NETBOX_URL); NetBox flavor only')
            p.add_argument('--hosted-model', default=HOSTED_MODEL, help='NetBox flavor; default is the model the existing guard image pins')
            p.add_argument('--guard-image', help='sha256 digest of a rebuilt guard image (required for any other model)')
            p.add_argument('--pyats-testbed', help='owner testbed with the device and reviewed credentials (default: repo testbed/testbed.yaml); pyATS flavor')
            p.add_argument('--known-hosts-file', help='pre-scanned known_hosts for the device (default: ssh-keyscan now); pyATS flavor')
        if name == 'validate':
            p.add_argument('--skip-import-check', action='store_true')
    args = parser.parse_args(argv)
    command = {'plan': cmd_plan, 'identity': cmd_identity, 'freeze': cmd_freeze, 'python-env': cmd_python_env,
               'netbox-env': cmd_netbox_env, 'pyats-env': cmd_pyats_env, 'artifacts': cmd_artifacts, 'materialize': cmd_materialize, 'validate': cmd_validate}[args.action]
    result = command(args)
    print(json.dumps(result, indent=2, sort_keys=True))
    if args.action == 'validate' and (result['role_validate'] != 'valid' or
            not args.skip_import_check and result['closure_import'] != 'ok'):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
