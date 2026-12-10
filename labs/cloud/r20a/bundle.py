#!/usr/bin/env python3
"""Spec 209 T057: build the private bundle for an R20A identity-plane Border (offline, no cloud calls).

  bundle.py standalone --run RUN --site NAME --origin https://HOST[:PORT] --provider FILE...
      One protected Border with its own local identity authority (topology T1).
  bundle.py group --run RUN --site NAME --nodes 1|3 --origin https://LOGIN --host HOST... --address ADDR...
                  --provider FILE...
      A named-local group (T2..T5): signed manifest with identity_policy named-local-v1 and one
      installation_id per node, etcd and rqlite PKI, cohort files and one site directory per node.

Everything private is written under ~/.local/share/netclaw/r20a-<run>/<site>/ (0700 directories,
0600 files): passwords, keys, the grants key, provider secrets (by file reference only) and the
offline enrollment root key, which never enters a node directory. The repository holds no output.

Each node directory `node<i>/` is what one VM receives: `home/` (the Border home), `secrets/`,
`sso.json`, `site.json` and, for a group, `ha` material. `site.py` starts it.

R17: the bundle seeds the resource policy and binds the provider's `staff` group to Viewer
(read, diagnose) and Auditor (audit), and denies audit to `contractors`, matching the Keycloak
fixture realm. `--bindings FILE`
replaces that default with a private JSON array.
"""
import argparse
import ipaddress
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REPO), str(REPO / 'mcp-servers/protocol-mcp')]
PRIVATE_ROOT = Path(os.environ.get('NETCLAW_R20A_PRIVATE', Path.home() / '.local/share/netclaw'))
SSO_KINDS = ('oidc', 'entra', 'google', 'github', 'apple')
POLICY_DAYS = 30


def private(path, data):
    """Create or replace a 0600 file inside a 0700 directory."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not isinstance(data, (bytes, str)):
        data = json.dumps(data, indent=1, sort_keys=True)
    if isinstance(data, str):
        data = data.encode()
    tmp = path.with_name(path.name + '.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as out:
        out.write(data)
    os.replace(tmp, path)
    return path


def directory(path):
    path = Path(path)
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def check_run(run):
    if not run or not all(c.isalnum() or c == '-' for c in run) or len(run) > 40:
        raise SystemExit('run ids are short [A-Za-z0-9-] names')
    return run


def check_origin(origin):
    url = urlsplit(origin)
    if url.scheme != 'https' or not url.hostname or url.path not in ('', '/') or url.query or url.username:
        raise SystemExit('the login origin is https://host[:port] only')
    return f'https://{url.hostname}' + (f':{url.port}' if url.port else '')


def load_providers(files):
    providers = []
    for file in files:
        value = json.loads(Path(file).read_text())
        if value.get('kind') not in SSO_KINDS or not isinstance(value.get('id'), str):
            raise SystemExit(f'{file}: not a HUD provider registration')
        for key in ('clientSecretFile', 'privateKeyFile', 'certificateFile', 'caFile'):
            if key in value and not Path(value[key]).is_absolute():
                raise SystemExit(f'{file}: {key} must be an absolute private path')
        if 'clientSecret' in value:
            raise SystemExit(f'{file}: secrets are referenced by file, never inline')
        providers.append(value)
    if len({p['id'] for p in providers}) != len(providers):
        raise SystemExit('provider ids must be unique')
    return providers


def default_bindings(providers, now_ms):
    until = now_ms + POLICY_DAYS * 86_400_000
    bindings = []
    for p in providers:
        if p['kind'] in ('apple',):
            continue   # Apple is prelinked; its R17 grants are account bindings made after linking.
        subject = {'issuer': p['issuer'], 'client': p['clientId'], 'kind': 'group'}
        bindings.append({'subject': {**subject, 'id': 'staff'}, 'role': 'Viewer', 'actions': ['read', 'diagnose'],
                         'scope': {'other': '*'}, 'effect': 'allow', 'from_ms': 0, 'until_ms': until})
        # Audit is the R17 action a bare Border can serve (diagnose needs members, read needs knowledge),
        # so the live cells exercise it end to end.
        bindings.append({'subject': {**subject, 'id': 'staff'}, 'role': 'Auditor', 'actions': ['audit'],
                         'scope': {'other': '*'}, 'effect': 'allow', 'from_ms': 0, 'until_ms': until})
        bindings.append({'subject': {**subject, 'id': 'contractors'}, 'role': 'Auditor', 'actions': ['audit'],
                         'scope': {'other': '*'}, 'effect': 'deny', 'from_ms': 0, 'until_ms': until})
    return bindings


def owner_cli(home, *args):
    out = subprocess.run([sys.executable, '-B', str(REPO / 'scripts/protected-owner.py'), '--home', str(home), *args],
                         capture_output=True, timeout=120, check=False)
    if out.returncode:
        raise SystemExit('protected-owner ' + args[0] + ' failed: ' + out.stderr.decode()[-300:])
    return json.loads(out.stdout) if out.stdout.strip() else None


def seed_policy(home, secrets_dir, bindings):
    pw = secrets_dir / 'owner.pw'
    owner_cli(home, 'resource-policy', 'seed', '--administrator', 'owner', '--admin-password-file', str(pw),
              '--revision', '0')
    if bindings:
        file = private(secrets_dir / 'bindings.json', bindings)
        owner_cli(home, 'resource-policy', 'replace', '--administrator', 'owner', '--admin-password-file', str(pw),
                  '--revision', '1', '--bindings-file', str(file))


def write_sso(node, origin, providers, cohort_file=None):
    keyfile = node / 'secrets/grants.key'
    if not keyfile.exists():
        private(keyfile, secrets.token_bytes(32))
    sso = {'schemaVersion': 1, 'loginOrigin': origin, 'keyFile': str(keyfile), 'providers': providers}
    if cohort_file:
        sso['cohortFile'] = str(cohort_file)
    return private(node / 'sso.json', sso)


def border_env_ports():
    return {'hud': free_port(), 'bgpApi': free_port(), 'bgp': free_port()}


def standalone(args):
    from bgp.federation import protected_contract as c
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    from bgp.federation.runtime import Runtime
    os.umask(0o077)
    origin, providers = check_origin(args.origin), load_providers(args.provider)
    site = PRIVATE_ROOT / f'r20a-{check_run(args.run)}' / args.site
    if site.exists():
        raise SystemExit(f'{site} exists; bundles are built once per run')
    node = directory(site / 'node0')
    home, sec = directory(node / 'home'), directory(node / 'secrets')
    installation = str(uuid.uuid4())
    private(home / 'netclaw-hud/installation.json', {'schemaVersion': 1, 'installationId': installation})
    manager = FederationManager(base_dir=str(home / 'n2n'))
    try:
        risk = RiskManager(manager)
        risk.set_role('border', risk_name='r20a', enabled_stacks='in2n')
        cert, _ = risk.hub_credential()
    finally:
        manager.close()
    binding = {'installation_id': installation, 'identity': 'r20a/border', 'key_id': c.key_id(cert),
               'authority_generation': str(uuid.uuid4())}
    runtime = Runtime('openclaw', home, home / 'openclaw.json', installation)
    private(home / 'openclaw.json', {'netclaw': {'controlOnly': True}})
    private(runtime.state / 'protected-profile.json', {'schemaVersion': 1, 'role': 'border', 'identity': binding})
    private(runtime.state / 'owner.json', {'schemaVersion': 1, 'installationId': installation, 'kind': 'openclaw',
                                           'home': str(home)})
    private(runtime.state / 'protected-operator.env',
            ('NETCLAW_PROTECTED_OPERATOR_TOKEN=' + secrets.token_urlsafe(40) + '\n').encode())
    private(sec / 'owner.pw', secrets.token_urlsafe(32))
    owner_cli(home, 'bootstrap-local', '--name', 'owner', '--display-name', 'R20A owner',
              '--password-file', str(sec / 'owner.pw'))
    bindings = json.loads(Path(args.bindings).read_text()) if args.bindings else \
        default_bindings(providers, int(time.time() * 1000))
    seed_policy(home, sec, bindings)
    write_sso(node, origin, providers)
    ports = {**border_env_ports(), 'edge': urlsplit(origin).port or 443}
    private(node / 'site.json', {'schemaVersion': 1, 'run': args.run, 'site': args.site, 'mode': 'standalone',
                                 'index': 0, 'origin': origin, 'installationId': installation, 'ports': ports,
                                 'dist': str(Path(args.dist).absolute())})
    print(json.dumps({'site': str(site), 'nodes': 1, 'origin': origin}))


# ---- group (named-local, 1 or 3 nodes) ----

def bind_names(address, listen):
    """Server certificate addresses: the advertised one, loopback and (spec 210 T044) a private bind
    address, so local clients that use it verify. A wildcard bind adds nothing."""
    extra = () if listen in (address, '0.0.0.0', '::') else (listen,)
    return (address, *extra, '127.0.0.1')


def placement_digest(namespace, cohort, data_nodes):
    """The HUD cohort's placement digest (workspace-cohort.js), for the Border's team-knowledge.json."""
    value = [namespace, cohort, sorted(d['location'] for d in data_nodes),
             sorted(([d['id'], d['location'], d['spkiSha256']] for d in data_nodes), key=lambda row: row[0])]
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def workspace_runtime(args, node, dest, index, location, namespace, ws_pki, shared):
    """Spec 210 T045: one single-subject workspace worker per named subject on this node, and the HUD's
    matching runtime.json bindings (mTLS on loopback, server certificate pinned by fingerprint).
    Returns the bindings; writes workspace/w<k>/worker.json (+ PKI, canary, private state)."""
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    from labs.ha.etcd_lab import certificate

    def fingerprint(pem_path):
        cert = x509.load_pem_x509_certificate(pem_path.read_bytes())
        return hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    if not args.workspace_subject:
        return []
    ca_key = serialization.load_pem_private_key((ws_pki / 'workspace-ca.key').read_bytes(), None)
    ca = x509.load_pem_x509_certificate((ws_pki / 'workspace-ca.crt').read_bytes())
    bindings = []
    for k, subject in enumerate(args.workspace_subject):
        local = directory(node / 'workspace' / f'w{k}')
        remote = dest / 'workspace' / f'w{k}'
        directory(local / 'state')
        private(local / 'canary', secrets.token_urlsafe(32))
        private(local / 'ca.crt', (ws_pki / 'workspace-ca.crt').read_bytes())
        certificate(local, 'server', issuer_key=ca_key, issuer=ca, names=('127.0.0.1',))
        certificate(local, 'client', issuer_key=ca_key, issuer=ca, names=('hud',), user=True)
        port = free_port() if shared else 48300 + k
        private(local / 'worker.json', {
            'schema': 1, 'kind': 'openclaw', 'subject': subject, 'location': location, 'authority': namespace,
            'stateDir': str(remote / 'state'), 'privateCanary': str(remote / 'canary'),
            'keyFile': str(remote / 'server.key'), 'certFile': str(remote / 'server.crt'),
            'caFile': str(remote / 'ca.crt'), 'clientFingerprints': [fingerprint(local / 'client.crt')],
            'listen': '127.0.0.1', 'port': port, 'providerUrl': args.workspace_provider_url,
            'model': args.workspace_model, 'runtimeReadRoots': list(args.workspace_read_root),
            'python': args.workspace_python, 'node': args.workspace_node,
            'openclaw': args.workspace_openclaw or str(Path(args.remote_repo or REPO) / 'labs/cloud/r20a/runtime/openclaw-unavailable.mjs')})
        bindings.append({'subject': subject, 'kind': 'openclaw', 'location': location,
                         'url': f'https://127.0.0.1:{port}', 'caFile': str(remote / 'ca.crt'),
                         'certFile': str(remote / 'client.crt'), 'keyFile': str(remote / 'client.key'),
                         'serverFingerprint': fingerprint(local / 'server.crt')})
    return bindings


def group(args):
    from bgp.federation import protected_contract as c
    from bgp.federation.certs import create_self_signed
    from bgp.federation.ha.config import sign_manifest, verify_manifest
    from bgp.federation.ha.internal import border_binding
    from bgp.federation.manager import FederationManager
    from bgp.federation.risk import RiskManager
    from cryptography.hazmat.primitives import serialization

    from labs.ha.etcd_lab import certificate
    os.umask(0o077)
    n = args.nodes
    if n not in (1, 3) or len(args.host) != n or len(args.address) != n:
        raise SystemExit('--nodes 1|3 with one --host and one --address per node')
    # Spec 210 T044: on NAT'd clouds the advertised (public) address is not on the NIC. `--listen`
    # gives each node the address it binds (its private address or 0.0.0.0); peers still dial `--address`.
    listen = list(args.listen) or list(args.address)
    if len(listen) != n:
        raise SystemExit('--listen once per node, in node order, or not at all')
    for value in args.listen:
        ipaddress.ip_address(value)   # an IP literal, as the HA listen override requires
    split = [listen[i] != args.address[i] for i in range(n)]
    if bool(args.team_knowledge_python) != bool(args.team_knowledge_model):
        raise SystemExit('--team-knowledge-python and --team-knowledge-model go together')
    origin, providers = check_origin(args.origin), load_providers(args.provider)
    site = PRIVATE_ROOT / f'r20a-{check_run(args.run)}' / args.site
    if site.exists():
        raise SystemExit(f'{site} exists; bundles are built once per run')
    coordinator = directory(site / 'coordinator')   # offline material: enrollment root key, CAs, admin creds
    cluster_id, generation = str(uuid.uuid4()), str(uuid.uuid4())
    prefix = f'/netclaw/ha/{cluster_id}/{generation}/'
    fixed = {'etcdClient': 12379, 'etcdPeer': 12380, 'rqApi': 4001, 'rqRaft': 4002, 'cluster': 7443, 'in2n': 7444,
             'hud': 48207, 'bgpApi': 48179, 'bgp': 48180, 'edge': 443}
    # Separate VMs use the fixed ports; nodes sharing one address (T2 on loopback) get free ones.
    shared = len(set(args.address)) < n
    node_ports = [{k: (free_port() if shared else v) for k, v in fixed.items()} for _ in range(n)]

    anchor, anchor_key = create_self_signed('r20a/offline-enrollment', days=14)
    private(coordinator / 'root.crt', anchor)
    private(coordinator / 'root.key', anchor_key)
    nodes, keys = [], []
    for i in range(n):
        name = f'r20a/border-{i}'
        cert, key = create_self_signed(name, days=14)
        keys.append((cert, key))
        server = args.host[i]
        # The HUD verifies the manifest's https endpoint against its own origin, port included:
        # nodes sharing one address (T2 on loopback) serve their edge on a free port.
        public = server + ('' if node_ports[i]['edge'] == 443 else f':{node_ports[i]["edge"]}')
        nodes.append({'node_id': str(uuid.uuid4()), 'installation_id': str(uuid.uuid4()), 'identity': name,
                      'key_id': c.key_id(cert), 'certificate': cert, 'role': 'border',
                      'endpoints': {'cluster': {'host': args.address[i], 'port': node_ports[i]['cluster'],
                                                'server_name': server},
                                    'in2n': {'host': args.address[i], 'port': node_ports[i]['in2n'],
                                             'server_name': server},
                                    'https': f'https://{public}', 'wss': f'wss://{public}/mobile/ws'}})
    manifest = {'schema_version': 1, 'cluster_id': cluster_id, 'generation': generation, 'organization': 'r20a',
                'revision': 1, 'identity_policy': 'named-local-v1', 'nodes': nodes,
                'limits': {'leader_lease_s': 12, 'renewal_s': 3, 'admission_ms': 3000,
                           'clock_uncertainty_ms': 250, 'max_operations': 1024, 'max_members': 32}}
    envelope = sign_manifest(manifest, anchor_key)
    verified = verify_manifest(envelope, anchor, expected_key_id=c.key_id(anchor))
    private(coordinator / 'manifest.json', envelope)

    pki = directory(coordinator / 'pki')
    etcd_ca_key, etcd_ca = certificate(pki, 'etcd-client-ca')
    etcd_peer_key, etcd_peer_ca = certificate(pki, 'etcd-peer-ca')
    transport_key, transport_ca = certificate(pki, 'transport-ca')
    rq_api_key, rq_api_ca = certificate(pki, 'rq-api-ca')
    rq_peer_key, rq_peer_ca = certificate(pki, 'rq-peer-ca')
    certificate(pki, 'etcd-admin', issuer_key=etcd_ca_key, issuer=etcd_ca, names=('admin',), user=True)
    certificate(pki, 'rq-operator', issuer_key=rq_api_key, issuer=rq_api_ca, names=('operator',), user=True)
    creds = {'etcd_root': secrets.token_urlsafe(32), 'rq_admin': secrets.token_urlsafe(32),
             'rq_join': secrets.token_urlsafe(32), **{f'border{i}': secrets.token_urlsafe(32) for i in range(n)},
             **{f'svc{i}': secrets.token_urlsafe(32) for i in range(n)}}
    private(coordinator / 'credentials.json', creds)
    private(coordinator / 'owner.pw', secrets.token_urlsafe(32))
    cohort = str(uuid.uuid4())
    namespace = f'group/{cluster_id}/{generation}'
    data_nodes = []
    for i in range(n):
        _, crt = certificate(pki, f'rq-api{i}', issuer_key=rq_api_key, issuer=rq_api_ca,
                             names=bind_names(args.address[i], listen[i]))
        spki = crt.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        data_nodes.append({'id': f'data{i}', 'location': args.location[i] if args.location else f'site-{i}',
                           'origin': f'https://{args.address[i]}:{node_ports[i]["rqApi"]}',
                           'raftAddress': f'{args.address[i]}:{node_ports[i]["rqRaft"]}',
                           'spkiSha256': hashlib.sha256(spki).hexdigest()})
    ws_pki = None
    if args.workspace_subject:
        ws_pki = directory(coordinator / 'workspace-pki')
        certificate(ws_pki, 'workspace-ca')
    rq_auth = [{'username': f'svc{i}', 'password': creds[f'svc{i}'], 'perms': ['query', 'execute', 'status']}
               for i in range(n)] + [
        {'username': 'operator', 'password': creds['rq_admin'], 'perms': ['query', 'execute', 'status']},
        {'username': 'enrollment', 'password': creds['rq_join'], 'perms': ['join']}]
    base = args.remote_base or None
    for i, node_value in enumerate(verified.nodes):
        node = directory(site / f'node{i}')
        home, sec = directory(node / 'home'), directory(node / 'secrets')
        dest = Path(base) if base else node        # where the VM unpacks this directory
        dsec, dhome = dest / 'secrets', dest / 'home'
        names = (args.host[i], *bind_names(args.address[i], listen[i]))
        cert, key = keys[i]
        app_key = serialization.load_pem_private_key(key.encode(), None)
        certificate(sec, 'transport', issuer_key=transport_key, issuer=transport_ca, key=app_key, names=(args.host[i],))
        certificate(sec, 'etcd-server', issuer_key=etcd_ca_key, issuer=etcd_ca, names=(f'v{i}', *names))
        certificate(sec, 'etcd-peer', issuer_key=etcd_peer_key, issuer=etcd_peer_ca, names=(f'v{i}', *names))
        certificate(sec, 'etcd-user', issuer_key=etcd_ca_key, issuer=etcd_ca, names=(f'border{i}',), user=True)
        certificate(sec, 'store-peer', issuer_key=rq_peer_key, issuer=rq_peer_ca, names=names[1:])
        certificate(sec, 'store-client', issuer_key=rq_api_key, issuer=rq_api_ca, names=(f'svc{i}',), user=True)
        for suffix in ('crt', 'key'):
            private(sec / f'store-api.{suffix}', (pki / f'rq-api{i}.{suffix}').read_bytes())
        for src, dst in [('etcd-client-ca.crt', 'etcd-ca.crt'), ('etcd-peer-ca.crt', 'etcd-peer-ca.crt'),
                         ('transport-ca.crt', 'transport-ca.crt'), ('rq-api-ca.crt', 'store-api-ca.crt'),
                         ('rq-peer-ca.crt', 'store-peer-ca.crt')]:
            private(sec / dst, (pki / src).read_bytes())
        private(sec / 'anchor.crt', anchor)
        private(sec / 'manifest.json', envelope)
        private(sec / 'rq-auth.json', rq_auth)
        private(sec / 'store-password', creds[f'svc{i}'])
        private(sec / 'etcd-password', creds[f'border{i}'])
        iid = node_value['installation_id']
        state = directory(home / 'netclaw-federation')
        private(home / 'netclaw-hud/installation.json', {'schemaVersion': 1, 'installationId': iid})
        private(state / 'owner.json', {'schemaVersion': 1, 'installationId': iid, 'kind': 'openclaw',
                                       'home': str(dhome)})
        private(state / 'ha-required.json', {'schema_version': 1, **verified.audience})
        manager = FederationManager(base_dir=str(home / 'n2n'))
        try:
            RiskManager(manager).set_role('border', risk_name='r20a', enabled_stacks='in2n')
        finally:
            manager.close()
        private(home / 'n2n/keys/self.crt', cert)
        private(home / 'n2n/keys/self.key', key)
        ha_config = {'schema_version': 1, 'role': 'border', 'manifest_file': str(dsec / 'manifest.json'),
                     'anchor_certificate_file': str(dsec / 'anchor.crt'), 'anchor_key_id': c.key_id(anchor),
                     'transport_ca_file': str(dsec / 'transport-ca.crt'), 'node_id': node_value['node_id'],
                     'transport_certificate_file': str(dsec / 'transport.crt'),
                     'private_key_file': str(dsec / 'transport.key'),
                     # A split node reaches its own etcd on loopback, never by hairpinning through NAT.
                     'etcd': {'endpoints': [f'https://{"127.0.0.1" if j == i and split[i] else a}:{node_ports[j]["etcdClient"]}'
                                            for j, a in enumerate(args.address)],
                              'ca_file': str(dsec / 'etcd-ca.crt'), 'certificate_file': str(dsec / 'etcd-user.crt'),
                              'private_key_file': str(dsec / 'etcd-user.key'), 'username': f'border{i}',
                              'password_file': str(dsec / 'etcd-password')}}
        if split[i]:
            ha_config['listen'] = {service: {'host': listen[i], 'port': node_ports[i][service]}
                                   for service in ('cluster', 'in2n')}
        raw = json.dumps(ha_config, indent=1, sort_keys=True).encode()
        private(state / 'ha-config.json', raw)
        private(state / 'protected-profile.json', {
            'schemaVersion': 2, 'role': 'border', 'identity': border_binding(verified, node_value['node_id']),
            'access': {'mode': 'named-local'},
            'ha': {'config_file': str(dhome / 'netclaw-federation/ha-config.json'),
                   'config_sha256': hashlib.sha256(raw).hexdigest()}})
        private(home / 'openclaw.json', {'netclaw': {'controlOnly': True}})
        private(state / 'protected-operator.env',
                ('NETCLAW_PROTECTED_OPERATOR_TOKEN=' + secrets.token_urlsafe(40) + '\n').encode())
        cohort_file = private(sec / 'cohort.json', {
            'schemaVersion': 1, 'installationId': iid, 'namespace': namespace, 'cohortId': cohort,
            'approvedLocations': [d['location'] for d in data_nodes], 'nodes': data_nodes,
            'caFile': str(dsec / 'store-api-ca.crt'), 'certFile': str(dsec / 'store-client.crt'),
            'keyFile': str(dsec / 'store-client.key'), 'username': f'svc{i}',
            'passwordFile': str(dsec / 'store-password')})
        bindings = workspace_runtime(args, node, dest, i, data_nodes[i]['location'], namespace, ws_pki, shared)
        private(sec / 'runtime.json', {'schema': 1, 'installationId': iid, 'authority': namespace, 'bindings': bindings})
        if args.team_knowledge_python:
            private(state / 'team-knowledge.json', {'schema': 1, 'collection': 'knowledge:team',
                                                   'placement': placement_digest(namespace, cohort, data_nodes)})
        write_sso(node, origin, providers, cohort_file=dsec / cohort_file.name)
        if base:   # the sso key path is the VM's path
            sso = json.loads((node / 'sso.json').read_text())
            sso['keyFile'] = str(dsec / 'grants.key')
            private(node / 'sso.json', sso)
        team = ({'teamKnowledge': {'cohortFile': str(dsec / 'cohort.json'), 'embeddingPython': args.team_knowledge_python,
                                   'modelDirectory': args.team_knowledge_model}} if args.team_knowledge_python else {})
        private(node / 'site.json', {
            **team, 'workspaces': len(args.workspace_subject),
            'schemaVersion': 1, 'run': args.run, 'site': args.site, 'mode': 'group', 'index': i, 'nodes': n,
            'origin': origin, 'name': args.host[i], 'installationId': iid, 'base': str(dest),
            'cluster': {'cluster_id': cluster_id, 'generation': generation, 'prefix': prefix},
            'hudOrigin': f'https://{args.host[i]}' + ('' if node_ports[i]['edge'] == 443 else f':{node_ports[i]["edge"]}'),
            'peers': [{'name': f'v{j}', 'address': a, **({'listen': listen[j]} if split[j] else {}),
                       'ports': node_ports[j]} for j, a in enumerate(args.address)],
            'ports': node_ports[i], 'dist': args.dist})
    # One-time bootstrap on node 0 (site.py bootstrap): etcd RBAC, the rqlite cohort row, the owner
    # account and the R17 policy. site.py deletes this directory once the bootstrap is recorded.
    boot = directory(site / 'node0/secrets/bootstrap')
    for name in ('etcd-admin', 'rq-operator'):
        for suffix in ('crt', 'key'):
            private(boot / f'{name}.{suffix}', (pki / f'{name}.{suffix}').read_bytes())
    private(boot / 'credentials.json', {'etcd_root': creds['etcd_root'], 'rq_admin': creds['rq_admin'],
                                        'borders': {f'border{i}': creds[f'border{i}'] for i in range(n)}})
    private(boot / 'owner.pw', (coordinator / 'owner.pw').read_bytes())
    bindings = json.loads(Path(args.bindings).read_text()) if args.bindings else \
        default_bindings(providers, int(time.time() * 1000))
    private(boot / 'bindings.json', bindings)
    private(boot / 'cohort.json', {'cohortId': cohort, 'namespace': namespace})
    print(json.dumps({'site': str(site), 'nodes': n, 'origin': origin}))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    for name in ('standalone', 'group'):
        s = sub.add_parser(name)
        s.add_argument('--run', required=True)
        s.add_argument('--site', required=True)
        s.add_argument('--origin', required=True)
        s.add_argument('--provider', action='append', default=[], required=True)
        s.add_argument('--bindings')
        s.add_argument('--dist', default=str(REPO / 'ui/netclaw-visual/dist'))
    g = sub.choices['group']
    g.add_argument('--nodes', type=int, required=True)
    g.add_argument('--host', action='append', default=[], help='per-node public name, in node order')
    g.add_argument('--address', action='append', default=[], help='per-node address the peers use')
    g.add_argument('--listen', action='append', default=[],
                   help="per-node bind address when --address is NAT'd (private address or 0.0.0.0)")
    g.add_argument('--location', action='append', default=[])
    g.add_argument('--remote-base', help='directory the VM unpacks node<i>/ into (absolute)')
    # Spec 210 T045: provision the private workspace runtime and, optionally, team knowledge.
    g.add_argument('--workspace-subject', action='append', default=[],
                   help='named account subject that gets a workspace worker on every node')
    g.add_argument('--remote-repo', help='NetClaw checkout on the VM (default: this one), for the no-model stub')
    g.add_argument('--workspace-python', default='/usr/bin/python3')
    g.add_argument('--workspace-node', default='/usr/bin/node')
    g.add_argument('--workspace-openclaw', help='harness entry point on the VM (default: the no-model stub)')
    g.add_argument('--workspace-read-root', action='append', default=[],
                   help='extra read-only root for the sandbox (the harness and its dependencies)')
    g.add_argument('--workspace-provider-url', default='http://127.0.0.1:9/v1')
    g.add_argument('--workspace-model', default='none')
    g.add_argument('--team-knowledge-python', help='encoder interpreter on the VM (enables team knowledge)')
    g.add_argument('--team-knowledge-model', help='staged encoder model directory on the VM')
    args = p.parse_args(argv)
    {'standalone': standalone, 'group': group}[args.cmd](args)


if __name__ == '__main__':
    main()
