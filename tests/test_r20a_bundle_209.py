"""Spec 209 T057: R20A node bundles (offline) and the site tooling around them."""
import importlib.util
import json
import stat
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / 'mcp-servers/protocol-mcp')]


def load(name):
    spec = importlib.util.spec_from_file_location('r20a_' + name, REPO / f'labs/cloud/r20a/{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bundle, site = load('bundle'), load('site')


@pytest.fixture
def provider(tmp_path, monkeypatch):
    monkeypatch.setattr(bundle, 'PRIVATE_ROOT', tmp_path / 'private')
    secret = tmp_path / 'client-secret'
    secret.write_text('x')
    file = tmp_path / 'provider.json'
    file.write_text(json.dumps({'id': 'keycloak', 'kind': 'oidc', 'label': 'Keycloak (R20A matrix)',
                                'issuer': 'https://kc.example.test/realms/netclaw-r20a', 'clientId': 'netclaw-border',
                                'clientSecretFile': str(secret), 'allow': {'groups': ['staff']},
                                'resourceEntitlements': {'groups': ['staff', 'contractors']}, 'jit': True}))
    return file


def group(provider, *extra, nodes=3, addresses=('127.0.0.1',) * 3):
    hosts = [f'r20a-ha{i + 1}.example.test' for i in range(nodes)]
    argv = ['group', '--run', 'unit', '--site', 't2', '--nodes', str(nodes), '--origin', 'https://r20a-ha.example.test',
            '--provider', str(provider), *extra]
    for h, a in zip(hosts, addresses[:nodes]):
        argv += ['--host', h, '--address', a]
    bundle.main(argv)
    return bundle.PRIVATE_ROOT / 'r20a-unit/t2'


def modes(root):
    for path in root.rglob('*'):
        if path.is_symlink():
            continue
        mode = stat.S_IMODE(path.stat().st_mode)
        yield path, mode


def test_group_bundle_is_signed_named_local_and_private(provider):
    from bgp.federation import protected_contract as c
    from bgp.federation.ha.config import verify_manifest
    root = group(provider)
    anchor = (root / 'coordinator/root.crt').read_text()
    envelope = json.loads((root / 'coordinator/manifest.json').read_text())
    manifest = verify_manifest(envelope, anchor, expected_key_id=c.key_id(anchor))
    assert envelope['manifest']['identity_policy'] == 'named-local-v1'
    installations = set()
    for i, node in enumerate(manifest.nodes):
        d = root / f'node{i}'
        profile = json.loads((d / 'home/netclaw-federation/protected-profile.json').read_text())
        assert profile['access'] == {'mode': 'named-local'} and profile['schemaVersion'] == 2
        assert profile['identity']['installation_id'] == node['installation_id']
        assert json.loads((d / 'home/netclaw-hud/installation.json').read_text())['installationId'] == node['installation_id']
        raw = (d / 'home/netclaw-federation/ha-config.json').read_bytes()
        import hashlib
        assert profile['ha']['config_sha256'] == hashlib.sha256(raw).hexdigest()
        sso = json.loads((d / 'sso.json').read_text())
        assert sso['loginOrigin'] == 'https://r20a-ha.example.test' and sso['cohortFile'].endswith('secrets/cohort.json')
        assert not list(d.rglob('root.key')), 'the enrollment key never enters a node'
        installations.add(node['installation_id'])
        site_doc = json.loads((d / 'site.json').read_text())
        assert site_doc['hudOrigin'].startswith(f'https://r20a-ha{i + 1}.example.test:')   # loopback: own edge port
        # W0 (2026-12-06): the HUD compares the manifest's https endpoint with its origin, port
        # included; without the port every loopback node answered cluster_unavailable.
        assert node['endpoints']['https'] == site_doc['hudOrigin']
        assert node['endpoints']['wss'] == site_doc['hudOrigin'].replace('https://', 'wss://') + '/mobile/ws'
    assert len(installations) == 3
    # Loopback nodes get distinct ports.
    ports = [json.loads((root / f'node{i}/site.json').read_text())['ports'] for i in range(3)]
    assert len({p['etcdClient'] for p in ports}) == 3 and len({p['edge'] for p in ports}) == 3
    for path, mode in modes(root):
        assert mode == (0o700 if path.is_dir() else 0o600) or path.suffix == '.crt' and mode & 0o077 == 0, (path, oct(mode))
    assert (root / 'node0/secrets/bootstrap/owner.pw').exists() and not (root / 'node1/secrets/bootstrap').exists()
    binds = json.loads((root / 'node0/secrets/bootstrap/bindings.json').read_text())
    assert {(b['subject']['id'], b['effect'], b['role']) for b in binds} == {
        ('staff', 'allow', 'Viewer'), ('staff', 'allow', 'Auditor'), ('contractors', 'deny', 'Auditor')}


def test_separate_vms_use_fixed_ports_and_the_remote_base(provider):
    root = group(provider, '--remote-base', '/opt/netclaw-r20a', nodes=1, addresses=('10.0.0.4',))
    doc = json.loads((root / 'node0/site.json').read_text())
    assert doc['ports']['etcdClient'] == 12379 and doc['ports']['edge'] == 443
    assert doc['hudOrigin'] == 'https://r20a-ha1.example.test'
    envelope = json.loads((root / 'coordinator/manifest.json').read_text())
    assert envelope['manifest']['nodes'][0]['endpoints']['https'] == 'https://r20a-ha1.example.test'
    ha =json.loads((root / 'node0/home/netclaw-federation/ha-config.json').read_text())
    assert ha['manifest_file'] == '/opt/netclaw-r20a/secrets/manifest.json'
    assert json.loads((root / 'node0/sso.json').read_text())['keyFile'] == '/opt/netclaw-r20a/secrets/grants.key'


def test_bundles_refuse_inline_secrets_relative_paths_and_reuse(provider, tmp_path):
    value = json.loads(provider.read_text())
    bad = tmp_path / 'bad.json'
    bad.write_text(json.dumps({**value, 'clientSecret': 'inline'}))
    with pytest.raises(SystemExit, match='never inline'):
        bundle.load_providers([bad])
    bad.write_text(json.dumps({**value, 'clientSecretFile': 'relative'}))
    with pytest.raises(SystemExit, match='absolute'):
        bundle.load_providers([bad])
    with pytest.raises(SystemExit, match='https'):
        bundle.check_origin('http://r20a-local.example.test')
    group(provider, nodes=1, addresses=('127.0.0.1',))
    with pytest.raises(SystemExit, match='exists'):
        group(provider, nodes=1, addresses=('127.0.0.1',))


def test_site_units_and_edge_config(provider, tmp_path, monkeypatch):
    fake = tmp_path / 'bin'
    fake.mkdir()
    (fake / 'etcd').write_text('')
    monkeypatch.setenv('NETCLAW_R20A_BIN', str(fake))
    root = group(provider, '--remote-base', '/opt/netclaw-r20a', nodes=1, addresses=('10.0.0.4',))
    node = site.Node(root / 'node0')
    node.units(tmp_path / 'units', 'netclaw')
    units = {p.name: p.read_text() for p in (tmp_path / 'units').iterdir()}
    assert set(units) == {f'r20a-{n}.service' for n in ('etcd', 'store', 'border', 'hud', 'edge')}
    assert 'AmbientCapabilities=CAP_NET_BIND_SERVICE' in units['r20a-edge.service']
    assert 'CapabilityBoundingSet=\n' in units['r20a-border.service']
    assert 'After=r20a-etcd.service' in units['r20a-border.service']
    with pytest.raises(SystemExit, match='absolute'):
        node.edge_config('edge.pem', '/k', '0.0.0.0')
    node.edge_config('/c/edge.pem', '/c/edge.key', '0.0.0.0')
    edge = json.loads((root / 'node0/edge.json').read_text())
    assert edge['listen'] == {'host': '0.0.0.0', 'port': 443} and edge['upstream']['host'] == '127.0.0.1'
    assert stat.S_IMODE((root / 'node0/edge.json').stat().st_mode) == 0o600
    args = node.etcd_args()
    assert '--tls-min-version=TLS1.3' in args and '--client-cert-auth' in args and '--peer-client-cert-auth' in args
    standalone = site.Node(root / 'node0')
    standalone.group = False
    with pytest.raises(SystemExit, match='runs once'):
        standalone.bootstrap()
    with pytest.raises(SystemExit, match='only in a group'):
        standalone.command('etcd')


def test_group_bootstrap_creates_the_authority_and_resumes(provider, monkeypatch):
    # W0 (2026-12-06): the first loopback T2 bootstrap refused cluster_uninitialized (the authority's
    # control record was never created) and could not be rerun past its one-shot etcd and rqlite writes.
    root = group(provider, nodes=1, addresses=('127.0.0.1',))
    node = site.Node(root / 'node0')
    boot = root / 'node0/secrets/bootstrap'
    calls = []
    monkeypatch.setattr(node, '_etcd_rbac', lambda *_: calls.append('etcd-rbac'))
    monkeypatch.setattr(node, '_cohort', lambda *_: calls.append('cohort'))
    monkeypatch.setattr(node, '_authority', lambda *_: calls.append('authority'))
    fail_once = {'resource-policy'}

    def run(argv, **_):
        step = argv[argv.index('--home') + 2]
        if step in fail_once:   # no elected leader yet
            fail_once.discard(step)
            return type('Failed', (), {'returncode': 1, 'stderr': b'{"error": "authority_unavailable"}'})()
        calls.append(step)
        return type('Done', (), {'returncode': 0, 'stderr': b''})()
    monkeypatch.setattr(site.subprocess, 'run', run)
    with pytest.raises(SystemExit, match='authority_unavailable'):
        node.bootstrap()
    assert calls == ['etcd-rbac', 'cohort', 'authority', 'bootstrap-local'] and boot.is_dir()
    calls.clear()
    node.bootstrap()
    assert calls == ['resource-policy', 'resource-policy'] and not boot.exists()
