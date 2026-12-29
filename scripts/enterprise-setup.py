#!/usr/bin/env python3
"""NetClaw 2.0 guided enterprise setup: the steps behind `setup.sh` -> "NetClaw 2.0: multi-user and SSO".

    enterprise-setup.py provision-border --home DIR --origin https://HOST[:PORT] [--risk-name NAME]
    enterprise-setup.py steps         --kind KIND --origin URL --id ID
    enterprise-setup.py add-provider  --home DIR --kind KIND --id ID --label TEXT --client-id ID
                                      [--issuer URL] [--tenant GUID] [--allow JSON] [--jit|--no-jit]
                                      [--secret-stdin | --secret-file PATH] [--private-key-file PATH]
                                      [--key-id ID] [--team-id ID] [--ca-file PATH]
    enterprise-setup.py hud-config    --home DIR [--dist DIR] [--port N]
    enterprise-setup.py summary       --home DIR
    enterprise-setup.py start-border  --home DIR        (runs the Border's federation daemon in the foreground)
    enterprise-setup.py run           --answers FILE

Every step can be re-run: it checks what exists and changes only what is missing or different.
Secrets are never printed, logged or put in configuration. A client secret is read from standard
input (or copied from a private file), trimmed, refused when empty or malformed, and written 0600
to <home>/netclaw-hud/sso/<id>.secret; the configuration holds only that path.

A protected Border is control-only, so it gets its own home (default ~/.netclaw/border), separate
from the single-user runtime home. Open-lab and multi-user are exclusive (open_lab_conflict).
"""
import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mcp-servers/protocol-mcp'))

KINDS = ('oidc', 'entra', 'google', 'github', 'apple')
ISSUERS = {'google': 'https://accounts.google.com', 'apple': 'https://appleid.apple.com',
           'github': 'https://github.com'}
GUID = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')
PROVIDER_ID = re.compile(r'^[a-z][a-z0-9_-]{0,31}$')

STEPS = {
    'entra': [
        'Microsoft Entra admin center -> App registrations -> New registration.',
        'Supported account types: this organization only. Platform: Web.',
        'Redirect URI: {callback}',
        'Certificates & secrets -> New client secret. Copy the secret Value (shown once).',
        'Token configuration -> Add groups claim (security groups) if you grant roles by group.',
        'Note the Application (client) ID and the Directory (tenant) ID.',
    ],
    'google': [
        'Google Cloud console -> APIs & Services -> Credentials -> Create credentials -> OAuth client ID.',
        'Application type: Web application.',
        'Authorized redirect URI: {callback}',
        'Copy the client ID and client secret.',
        'To grant roles by Google group, enable the Cloud Identity API (groups are read with the user\'s consent).',
    ],
    'github': [
        'GitHub -> Settings -> Developer settings -> OAuth Apps -> New OAuth App (use an organization-owned app).',
        'Homepage URL: {origin}',
        'Authorization callback URL: {callback}',
        'Generate a new client secret and copy it.',
        'Note the numeric organization id (https://api.github.com/orgs/<name>) for the allow list.',
    ],
    'apple': [
        'Apple Developer -> Certificates, Identifiers & Profiles -> Identifiers -> Services IDs -> new Services ID.',
        'Enable Sign in with Apple; Return URL: {callback}',
        'Keys -> new key with Sign in with Apple; download the .p8 file (once) and note the Key ID.',
        'Note your Team ID. Apple gives no groups: users are prelinked to accounts you create first.',
    ],
    'oidc': [
        'In your OpenID Connect provider (for example Keycloak), create a confidential client.',
        'Valid redirect URI: {callback}',
        'Add a "groups" claim to the ID token if you grant roles by group.',
        'Copy the issuer URL, client ID and client secret.',
    ],
}


class SetupError(Exception):
    pass


def fail(code):
    raise SetupError(code)


def directory(path):
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def private(path, data):
    path = Path(path)
    directory(path.parent)
    if not isinstance(data, (bytes, str)):
        data = json.dumps(data, indent=1, sort_keys=True) + '\n'
    if isinstance(data, str):
        data = data.encode()
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(data)
    os.replace(tmp, path)
    return path


def read_json(path):
    return json.loads(Path(path).read_text())


def check_origin(origin):
    url = urlsplit(origin or '')
    if url.scheme != 'https' or not url.hostname or url.path not in ('', '/') or url.query or url.username \
            or url.fragment:
        fail('invalid_origin')
    return f'https://{url.hostname}' + (f':{url.port}' if url.port else '')


def callback(origin, provider_id):
    return check_origin(origin) + '/auth/sso/callback/' + provider_id


def clean_secret(raw):
    """Trim surrounding whitespace; refuse empty, multi-line, control or inner-space values."""
    if isinstance(raw, bytes):
        try:
            raw = raw.decode('utf-8')
        except UnicodeDecodeError:
            fail('secret_malformed')
    value = raw.strip()
    if not value:
        fail('secret_empty')
    if len(value) > 4096 or any(ord(c) < 33 or ord(c) == 127 for c in value):
        fail('secret_malformed')
    return value


def private_source(path):
    """A file supplied by the admin (key or secret): must be a regular file not readable by others."""
    path = Path(path)
    info = os.lstat(path)
    if not path.is_file() or path.is_symlink() or info.st_mode & 0o077:
        fail('secret_file_not_private')
    return path.read_bytes()


# ---------------------------------------------------------------- Border home

def open_lab(home):
    for name in ('netclaw-hud/protected-hud.json',):
        file = Path(home) / name
        if file.exists():
            try:
                if read_json(file).get('access', {}).get('mode') == 'open-lab':
                    return True
            except (ValueError, OSError):
                pass
    return False


def provision_border(home, origin, risk_name='netclaw', ports=None):
    """Create (or confirm) a standalone protected Border home. Idempotent."""
    from bgp.federation import protected_contract as c
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    origin = check_origin(origin)
    home = Path(home).expanduser().absolute()
    if open_lab(home):
        fail('open_lab_conflict')
    if (home / 'openclaw.json').exists():
        try:
            if read_json(home / 'openclaw.json').get('netclaw', {}).get('controlOnly') is not True:
                fail('border_home_in_use')
        except ValueError:
            fail('border_home_in_use')
    os.umask(0o077)
    directory(home)
    installation_file = home / 'netclaw-hud/installation.json'
    state = home / 'netclaw-federation'
    created = False
    if installation_file.exists():
        installation = read_json(installation_file)['installationId']
    else:
        installation = str(uuid.uuid4())
        private(installation_file, {'schemaVersion': 1, 'installationId': installation})
        created = True
    if not (state / 'protected-profile.json').exists():
        manager = FederationManager(base_dir=str(home / 'n2n'))
        try:
            risk = RiskManager(manager)
            risk.set_role('border', risk_name=risk_name, enabled_stacks='in2n')
            cert, _ = risk.hub_credential()
        finally:
            manager.close()
        binding = {'installation_id': installation, 'identity': f'{risk_name}/border', 'key_id': c.key_id(cert),
                   'authority_generation': str(uuid.uuid4())}
        if not (home / 'openclaw.json').exists():
            private(home / 'openclaw.json', {'netclaw': {'controlOnly': True}})
        private(state / 'protected-profile.json', {'schemaVersion': 1, 'role': 'border', 'identity': binding})
        private(state / 'owner.json', {'schemaVersion': 1, 'installationId': installation, 'kind': 'openclaw',
                                       'home': str(home)})
        private(state / 'protected-operator.env',
                ('NETCLAW_PROTECTED_OPERATOR_TOKEN=' + secrets.token_urlsafe(40) + '\n').encode())
        created = True
    site = home / 'netclaw-hud/enterprise.json'
    current = read_json(site) if site.exists() else {}
    wanted = {'schemaVersion': 1, 'origin': origin, 'installationId': installation, 'riskName': risk_name,
              'ports': current.get('ports') or ports or {'bgpApi': 48179, 'bgp': 48180}}
    if current != wanted:
        private(site, wanted)
    return {'home': str(home), 'installationId': installation, 'origin': origin, 'created': created}


def border_env(home):
    """The environment the protected Border daemon runs with (no secrets: those stay in files)."""
    home = Path(home).expanduser().absolute()
    site = enterprise(home)
    h = str(home)
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'TMPDIR', 'LANG')}
    env.update(HOME=h, NETCLAW_RUNTIME='openclaw', NETCLAW_INSTALLATION_ID=site['installationId'],
               OPENCLAW_HOME=h, OPENCLAW_STATE_DIR=h, OPENCLAW_CONFIG_PATH=h + '/openclaw.json',
               NETCLAW_RUNTIME_HOME=h, N2N_ROLE='border', N2N_ENABLED='true', N2N_RISK_NAME=site['riskName'],
               N2N_ENABLED_STACKS='in2n', N2N_BASE_DIR=h + '/n2n', N2N_GAIT_DIR=h + '/n2n/gait',
               NETCLAW_MESH_OPEN='false', N2N_PROTECTED_OPERATIONS='1', N2N_DISPLAY_NAME=site['riskName'] + '-border',
               BGP_LISTEN_HOST='127.0.0.1', BGP_API_PORT=str(site['ports']['bgpApi']),
               BGP_LISTEN_PORT=str(site['ports']['bgp']), PYTHONDONTWRITEBYTECODE='1')
    return env


def enterprise(home):
    file = Path(home) / 'netclaw-hud/enterprise.json'
    if not file.exists():
        fail('border_not_provisioned')
    return read_json(file)


# ---------------------------------------------------------------- providers

def provider_registration(kind, provider_id, label, client_id, issuer=None, tenant=None, allow=None, jit=None,
                          key_id=None, team_id=None, ca_file=None):
    if kind not in KINDS:
        fail('unknown_provider_kind')
    if not PROVIDER_ID.match(provider_id or ''):
        fail('invalid_provider_id')
    if not label or len(label) > 80 or not client_id or len(client_id) > 256 or any(ord(c) < 32 for c in client_id):
        fail('invalid_provider_fields')
    if kind == 'entra':
        if not GUID.match(tenant or ''):
            fail('entra_tenant_required')
        issuer = f'https://login.microsoftonline.com/{tenant.lower()}/v2.0'
    elif kind in ISSUERS:
        issuer = ISSUERS[kind]
    elif not issuer or urlsplit(issuer).scheme != 'https':
        fail('oidc_issuer_https_required')
    registration = {'id': provider_id, 'label': label, 'kind': kind, 'issuer': issuer.rstrip('/') if kind == 'oidc'
                    else issuer, 'clientId': client_id}
    if kind == 'apple':
        if not re.match(r'^[A-Z\d]{10}$', key_id or '') or not re.match(r'^[A-Z\d]{10}$', team_id or ''):
            fail('apple_key_and_team_required')
        registration.update({'keyId': key_id, 'teamId': team_id})
        allow = allow or {'prelinked': True}
        jit = False if jit is None else jit
    else:
        if not allow:
            allow = {'tenants': [tenant.lower()]} if kind == 'entra' else None
        if not allow:
            fail('allow_policy_required')
        jit = True if jit is None else jit
    if not isinstance(allow, dict) or not allow:
        fail('allow_policy_required')
    registration['allow'] = allow
    registration['jit'] = bool(jit)
    if ca_file:
        registration['caFile'] = str(Path(ca_file).absolute())
    return registration


def add_provider(home, registration, secret=None, key_bytes=None):
    """Store the provider's secret privately and (re)write sso.json with the registration."""
    home = Path(home).expanduser().absolute()
    site = enterprise(home)
    sso_dir = directory(home / 'netclaw-hud/sso')
    pid = registration['id']
    if registration['kind'] == 'apple':
        if key_bytes is None:
            fail('apple_private_key_required')
        if b'BEGIN PRIVATE KEY' not in key_bytes:
            fail('secret_malformed')
        registration['privateKeyFile'] = str(private(sso_dir / f'{pid}.p8', key_bytes))
    else:
        if secret is None:
            fail('secret_empty')
        registration['clientSecretFile'] = str(private(sso_dir / f'{pid}.secret', clean_secret(secret)))
    if registration.get('caFile'):   # keep the Border self-contained: copy the issuer CA into its home
        ca = Path(registration['caFile']).read_bytes()
        if b'BEGIN CERTIFICATE' not in ca or len(ca) > 65536:
            fail('ca_file_invalid')
        registration['caFile'] = str(private(sso_dir / f'{pid}.ca.pem', ca))
    keyfile = sso_dir / 'grants.key'
    if not keyfile.exists():
        private(keyfile, secrets.token_bytes(32))
    config_file = home / 'netclaw-hud/sso.json'
    config = read_json(config_file) if config_file.exists() else \
        {'schemaVersion': 1, 'loginOrigin': site['origin'], 'keyFile': str(keyfile), 'providers': []}
    config['loginOrigin'] = site['origin']
    config['providers'] = [p for p in config['providers'] if p['id'] != pid] + [registration]
    seen = set()
    for p in config['providers']:
        key = (p['issuer'], p['clientId'])
        if key in seen:
            fail('duplicate_provider_registration')
        seen.add(key)
    private(config_file, config)
    return {'provider': pid, 'kind': registration['kind'], 'callback': callback(site['origin'], pid)}


# ---------------------------------------------------------------- HUD configuration

def hud_config(home, dist=None, port=48207):
    """Write the protected HUD configuration and its pinned asset manifest. Needs a built HUD."""
    home = Path(home).expanduser().absolute()
    site = enterprise(home)
    dist = Path(dist or os.environ.get('NETCLAW_HUD_DIST') or ROOT / 'ui/netclaw-visual/dist').absolute()
    if not (dist / '.vite/manifest.json').is_file():
        return {'hud_config': None, 'reason': 'hud_not_built', 'build': 'cd ui/netclaw-visual && npm ci && npm run build'}
    node = shutil.which('node')
    if not node:
        fail('node_required')
    assets = home / 'netclaw-hud/assets.json'
    script = ("import fs from 'node:fs';"
              f"import {{ buildProtectedManifest, sha256 }} from {json.dumps((ROOT / 'ui/netclaw-visual/src/hud-server/protected-assets.js').as_uri())};"
              "const m=buildProtectedManifest(process.argv[1]);"
              "fs.writeFileSync(process.argv[2], JSON.stringify(m,null,1), {mode:0o600});"
              "console.log(sha256(fs.readFileSync(process.argv[2])));")
    out = subprocess.run([node, '--input-type=module', '-e', script, str(dist), str(assets)], capture_output=True,
                         text=True, timeout=60)
    if out.returncode:
        fail('hud_manifest_failed')
    os.chmod(assets, 0o600)
    config = {'schemaVersion': 1, 'installationId': site['installationId'], 'home': str(home), 'kind': 'openclaw',
              'origin': site['origin'], 'host': '127.0.0.1', 'port': int(port), 'dist': str(dist),
              'manifest': str(assets), 'manifestSha256': out.stdout.strip().splitlines()[-1]}
    if (home / 'netclaw-hud/sso.json').exists():
        config['sso'] = {'configFile': str(home / 'netclaw-hud/sso.json')}
    file = private(home / 'netclaw-hud/protected-hud.json', config)
    return {'hud_config': str(file), 'start': f'node {ROOT}/ui/netclaw-visual/protected-server.mjs --config {file}'}


def summary(home):
    home = Path(home).expanduser().absolute()
    site = enterprise(home)
    sso_file = home / 'netclaw-hud/sso.json'
    providers = read_json(sso_file)['providers'] if sso_file.exists() else []
    hud = home / 'netclaw-hud/protected-hud.json'
    return {'border_home': str(home), 'origin': site['origin'],
            'callbacks': {p['id']: callback(site['origin'], p['id']) for p in providers},
            'hud_config': str(hud) if hud.exists() else None,
            'next': [f'Start the Border daemon: python3 {ROOT}/scripts/enterprise-setup.py start-border --home {home}',
                     'Put a TLS front (certificate for the origin host) before the loopback HUD; see docs/LOCAL-ACCESS-KEYS.md',
                     f'Start the HUD: node {ROOT}/ui/netclaw-visual/protected-server.mjs --config {hud}',
                     'Register each callback above at its provider (exactly as shown).',
                     f'Grant roles: python3 {ROOT}/scripts/protected-owner.py --home {home} resource-policy ...',
                     'Members run device tools on behalf of the signed-in person (named execution) by default in 2.0; '
                     'to turn it off for an installation, see docs/ADMIN-GUIDE.md section 7.']}


# ---------------------------------------------------------------- non-interactive run

def run_owner(home, *args):
    out = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/protected-owner.py'), '--home', str(home), *args],
                         capture_output=True, text=True, timeout=180)
    if out.returncode:
        try:
            return {'error': json.loads(out.stdout or out.stderr).get('error', 'protected_owner_failed')}
        except ValueError:
            return {'error': 'protected_owner_failed'}
    return json.loads(out.stdout) if out.stdout.strip() else {}


def run(answers_file):
    """Apply an answers file (secrets by path only). Same steps as the interactive menu."""
    answers = read_json(answers_file)
    out = {'steps': []}
    role = answers.get('role', 'single-user')
    if role not in ('single-user', 'border', 'member'):
        fail('invalid_role')
    runtime_home = Path(answers.get('runtimeHome') or os.environ.get('OPENCLAW_STATE_DIR')
                        or Path.home() / '.openclaw').expanduser()
    if role == 'single-user':
        out['steps'].append({'role': 'single-user', 'changed': False})
        return out
    if role == 'member':
        out['steps'].append({'role': 'member', 'next': f'python3 -I -B {ROOT}/scripts/protected-enroll.py --help'})
        record(runtime_home, ['--role', 'member'])
        return out
    home = Path(answers.get('borderHome') or Path.home() / '.netclaw/border').expanduser().absolute()
    if open_lab(home) or answers.get('openLab'):
        fail('open_lab_conflict')
    out['steps'].append({'border': provision_border(home, answers['origin'], answers.get('riskName', 'netclaw'))})
    for p in answers.get('providers', []):
        reg = provider_registration(p['kind'], p['id'], p.get('label', p['id']), p['clientId'], p.get('issuer'),
                                    p.get('tenant'), p.get('allow'), p.get('jit'), p.get('keyId'), p.get('teamId'),
                                    p.get('caFile'))
        secret = clean_secret(private_source(p['secretFile'])) if p.get('secretFile') else None
        key = private_source(p['privateKeyFile']) if p.get('privateKeyFile') else None
        out['steps'].append(add_provider(home, reg, secret, key))
    admin = answers.get('admin')
    if admin:
        result = run_owner(home, 'bootstrap-local', '--name', admin['name'], '--display-name',
                           admin.get('displayName', admin['name']), '--password-file', admin['passwordFile'])
        if result.get('error') == 'already_initialized':
            result = {'admin': 'exists'}
        elif 'error' in result:
            fail('admin_' + result['error'])
        else:
            result = {'admin': admin['name']}
        out['steps'].append(result)
    retention = answers.get('retention', {})
    args = [sys.executable, '-B', str(ROOT / 'scripts/retention-config.py'), 'write', '--home', str(home),
            '--days', str(retention.get('days', 90))]
    for store in ('conversations', 'memory', 'audit', 'knowledge'):
        if store in retention:
            args += [f'--{store}', str(retention[store])]
    if subprocess.run(args, capture_output=True, timeout=60).returncode:
        fail('retention_invalid')
    out['steps'].append({'retention': retention.get('days', 90)})
    if answers.get('hud', True):
        out['steps'].append(hud_config(home, answers.get('dist'), answers.get('hudPort', 48207)))
    if answers.get('defenseclaw'):
        out['steps'].append({'defenseclaw': 'run scripts/integrations/defenseclaw-enable.sh interactively'})
    if runtime_home.is_dir():
        record(runtime_home, ['--role', 'border', '--multi-user', '--border-home', str(home)])
    out['summary'] = summary(home)
    return out


def record(runtime_home, extra):
    subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/netclaw-upgrade.py'), '--home', str(runtime_home),
                    'record', *extra], capture_output=True, timeout=60)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    cmd = sub.add_parser('provision-border')
    cmd.add_argument('--home', required=True)
    cmd.add_argument('--origin', required=True)
    cmd.add_argument('--risk-name', default='netclaw')
    cmd = sub.add_parser('steps')
    cmd.add_argument('--kind', required=True, choices=KINDS)
    cmd.add_argument('--origin', required=True)
    cmd.add_argument('--id', required=True)
    cmd = sub.add_parser('add-provider')
    cmd.add_argument('--home', required=True)
    cmd.add_argument('--kind', required=True, choices=KINDS)
    cmd.add_argument('--id', required=True)
    cmd.add_argument('--label', required=True)
    cmd.add_argument('--client-id', required=True)
    cmd.add_argument('--issuer')
    cmd.add_argument('--tenant')
    cmd.add_argument('--allow', help='JSON object, for example {"groups":["netclaw-users"]}')
    cmd.add_argument('--jit', dest='jit', action='store_true', default=None)
    cmd.add_argument('--no-jit', dest='jit', action='store_false')
    cmd.add_argument('--secret-stdin', action='store_true')
    cmd.add_argument('--secret-file')
    cmd.add_argument('--private-key-file')
    cmd.add_argument('--key-id')
    cmd.add_argument('--team-id')
    cmd.add_argument('--ca-file')
    cmd = sub.add_parser('hud-config')
    cmd.add_argument('--home', required=True)
    cmd.add_argument('--dist')
    cmd.add_argument('--port', type=int, default=48207)
    sub.add_parser('summary').add_argument('--home', required=True)
    sub.add_parser('start-border').add_argument('--home', required=True)
    sub.add_parser('run').add_argument('--answers', required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'provision-border':
            result = provision_border(args.home, args.origin, args.risk_name)
        elif args.command == 'steps':
            cb = callback(args.origin, args.id)
            result = {'kind': args.kind, 'callback': cb,
                      'steps': [s.format(callback=cb, origin=check_origin(args.origin)) for s in STEPS[args.kind]]}
        elif args.command == 'add-provider':
            try:
                allow = json.loads(args.allow) if args.allow else None
            except ValueError:
                fail('allow_policy_invalid')
            reg = provider_registration(args.kind, args.id, args.label, args.client_id, args.issuer, args.tenant,
                                        allow, args.jit, args.key_id, args.team_id, args.ca_file)
            secret = key = None
            if args.kind == 'apple':
                key = private_source(args.private_key_file) if args.private_key_file else None
            elif args.secret_stdin:
                secret = sys.stdin.buffer.read(8192)
            elif args.secret_file:
                secret = private_source(args.secret_file)
            result = add_provider(args.home, reg, secret, key)
        elif args.command == 'hud-config':
            result = hud_config(args.home, args.dist, args.port)
        elif args.command == 'summary':
            result = summary(args.home)
        elif args.command == 'start-border':
            env = border_env(args.home)
            os.chdir(env['HOME'])
            os.execve(sys.executable, [sys.executable, '-B', str(ROOT / 'scripts/federation-control.py'), 'run'], env)
        else:
            result = run(args.answers)
    except SetupError as error:
        print(json.dumps({'error': str(error)}))
        return 2
    except (KeyError, OSError, ValueError) as error:
        print(json.dumps({'error': 'setup_failed', 'detail': type(error).__name__}))
        return 1
    print(json.dumps(result, indent=1, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
