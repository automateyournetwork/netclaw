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


def fake_bins(tmp_path, monkeypatch):
    fake = tmp_path / 'bin'
    fake.mkdir()
    for name in ('etcd', 'rqlited'):
        (fake / name).write_text('')
    monkeypatch.setenv('NETCLAW_R20A_BIN', str(fake))


def test_nat_nodes_listen_privately_and_advertise_publicly(provider, tmp_path, monkeypatch):
    """Spec 210 T044: `--listen` binds the private address; peers, manifest and certificates keep `--address`."""
    from bgp.federation.ha.config import validate_listen
    fake_bins(tmp_path, monkeypatch)
    public, bind = ('203.0.113.10', '203.0.113.11', '203.0.113.12'), ('10.0.0.4', '10.0.1.4', '0.0.0.0')
    root = group(provider, *[x for a in bind for x in ('--listen', a)], addresses=public)
    for i in range(3):
        node = site.Node(root / f'node{i}')
        peer = node.site['peers'][i]
        assert peer['address'] == public[i] and peer['listen'] == bind[i]
        args = node.etcd_args()
        value = lambda flag: args[args.index(flag) + 1]
        assert value('--listen-peer-urls') == f'https://{bind[i]}:12380'
        assert f'https://{bind[i]}:12379' in value('--listen-client-urls')
        assert value('--initial-advertise-peer-urls') == f'https://{public[i]}:12380'
        assert f'https://{public[i]}:12379' in value('--advertise-client-urls')
        store = node.store_args()
        sv = lambda flag: store[store.index(flag) + 1]
        assert sv('-http-addr') == f'{bind[i]}:4001' and sv('-http-adv-addr') == f'{public[i]}:4001'
        assert sv('-raft-addr') == f'{bind[i]}:4002' and sv('-raft-adv-addr') == f'{public[i]}:4002'
        if i:
            assert sv('-join') == f'{public[0]}:4002'
        ha = json.loads((root / f'node{i}/home/netclaw-federation/ha-config.json').read_text())
        assert ha['listen'] == {'cluster': {'host': bind[i], 'port': 7443}, 'in2n': {'host': bind[i], 'port': 7444}}
        validate_listen(ha['listen'])
        assert ha['etcd']['endpoints'][i] == 'https://127.0.0.1:12379'
        assert [e for j, e in enumerate(ha['etcd']['endpoints']) if j != i] == \
            [f'https://{public[j]}:12379' for j in range(3) if j != i]
    assert site.Node(root / 'node2').local_address() == '127.0.0.1'
    assert site.Node(root / 'node0').local_address() == '10.0.0.4'
    # A private bind address is a SAN of the node's server certificates, so local clients verify.
    import ipaddress
    from cryptography import x509
    for name in ('store-api', 'etcd-server'):
        cert = x509.load_pem_x509_certificate((root / f'node0/secrets/{name}.crt').read_bytes())
        sans = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        ips = {str(a) for a in sans.get_values_for_type(x509.IPAddress)}
        assert {'203.0.113.10', '10.0.0.4', '127.0.0.1'} <= ips
        assert ipaddress.ip_address('0.0.0.0') not in sans.get_values_for_type(x509.IPAddress)
    envelope = json.loads((root / 'coordinator/manifest.json').read_text())
    assert '10.0.' not in json.dumps(envelope['manifest']['nodes'])


def test_without_listen_nothing_changes(provider, tmp_path, monkeypatch):
    fake_bins(tmp_path, monkeypatch)
    root = group(provider, nodes=1, addresses=('10.0.0.4',))
    node = site.Node(root / 'node0')
    assert 'listen' not in node.site['peers'][0] and node.local_address() == '10.0.0.4'
    assert '-http-adv-addr' not in node.store_args()
    assert 'listen' not in json.loads((root / 'node0/home/netclaw-federation/ha-config.json').read_text())


def test_listen_once_per_node(provider):
    with pytest.raises(SystemExit, match='once per node'):
        group(provider, '--listen', '10.0.0.5', '--listen', '10.0.0.6', nodes=1, addresses=('10.0.0.9',))
    with pytest.raises(ValueError):
        group(provider, '--listen', 'not-an-ip', nodes=1, addresses=('10.0.0.8',))


def test_group_provisions_workspace_runtime_and_team_knowledge(provider, tmp_path):
    """Spec 210 T045: runtime.json bindings match the generated workers; team knowledge is wired end to end."""
    import hashlib
    import shutil
    import subprocess
    from cryptography import x509
    from cryptography.hazmat.primitives import serialization
    root = group(provider, '--remote-base', '/opt/netclaw-r20a', '--remote-repo', '/opt/netclaw',
                 '--workspace-subject', 'engineer-a', '--workspace-subject', 'engineer-b',
                 '--team-knowledge-python', '/opt/kvenv/bin/python', '--team-knowledge-model', '/opt/kmodel/onnx',
                 nodes=1, addresses=('10.0.0.4',))
    node = root / 'node0'
    runtime = json.loads((node / 'secrets/runtime.json').read_text())
    cohort = json.loads((node / 'secrets/cohort.json').read_text())
    assert runtime['authority'] == cohort['namespace'] and runtime['installationId'] == cohort['installationId']
    assert [b['subject'] for b in runtime['bindings']] == ['engineer-a', 'engineer-b']

    def fp(path):
        cert = x509.load_pem_x509_certificate(path.read_bytes())
        return hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest()
    for k, binding in enumerate(runtime['bindings']):
        local = node / f'workspace/w{k}'
        worker = json.loads((local / 'worker.json').read_text())
        assert set(binding) == {'subject', 'kind', 'location', 'url', 'caFile', 'certFile', 'keyFile', 'serverFingerprint'}
        assert binding['location'] in cohort['approvedLocations'] and binding['kind'] == worker['kind'] == 'openclaw'
        assert binding['url'] == f'https://127.0.0.1:{worker["port"]}' and worker['listen'] == '127.0.0.1'
        assert binding['serverFingerprint'] == fp(local / 'server.crt')
        assert worker['clientFingerprints'] == [fp(local / 'client.crt')]
        assert (worker['subject'], worker['authority'], worker['location']) == \
            (binding['subject'], runtime['authority'], binding['location'])
        assert worker['stateDir'] == f'/opt/netclaw-r20a/workspace/w{k}/state'
        assert binding['keyFile'] == f'/opt/netclaw-r20a/workspace/w{k}/client.key'
        assert worker['openclaw'] == '/opt/netclaw/labs/cloud/r20a/runtime/openclaw-unavailable.mjs'
        assert stat.S_IMODE((local / 'state').stat().st_mode) == 0o700
        assert stat.S_IMODE((local / 'client.key').stat().st_mode) == 0o600
    assert len({b['url'] for b in runtime['bindings']}) == 2
    doc = json.loads((node / 'site.json').read_text())
    assert doc['workspaces'] == 2
    assert doc['teamKnowledge'] == {'cohortFile': '/opt/netclaw-r20a/secrets/cohort.json',
                                    'embeddingPython': '/opt/kvenv/bin/python', 'modelDirectory': '/opt/kmodel/onnx'}
    team = json.loads((node / 'home/netclaw-federation/team-knowledge.json').read_text())
    assert set(team) == {'schema', 'collection', 'placement'} and team['collection'] == 'knowledge:team'
    assert team['placement'] == bundle.placement_digest(cohort['namespace'], cohort['cohortId'], cohort['nodes'])
    # The digest is exactly the HUD cohort's (workspace-cohort.js), when a Node is available to compare.
    node_bin = shutil.which('node')
    if node_bin:
        js = ("const [ns,id,locs,nodes]=JSON.parse(process.argv[1]);process.stdout.write(require('crypto')"
              ".createHash('sha256').update(JSON.stringify([ns,id,[...locs].sort(),nodes.map(n=>[n.id,n.location,"
              "n.spkiSha256]).sort((a,b)=>a[0].localeCompare(b[0],'en'))])).digest('hex'))")
        out = subprocess.run([node_bin, '-e', js, json.dumps([cohort['namespace'], cohort['cohortId'],
                                                              cohort['approvedLocations'], cohort['nodes']])],
                             capture_output=True, text=True, check=True)
        assert team['placement'] == out.stdout
    # site.py runs each worker and orders the HUD after them.
    s = site.Node(node)
    args, env = s.command('workspace1')
    assert args[-2:] == ['--config', str(node / 'workspace/w1/worker.json')] and args[-3].endswith('worker.py')
    assert set(env) <= {'PATH', 'LANG', 'TMPDIR'}
    s.units(tmp_path / 'units', 'netclaw')
    hud = (tmp_path / 'units/r20a-hud.service').read_text()
    assert 'r20a-workspace0.service' in hud and 'r20a-workspace1.service' in hud
    with pytest.raises(SystemExit, match='no such workspace'):
        s.command('workspace5')
    assert site.marker('workspace0') == site.WORKSPACE_MARKER and site.component('workspace3') == 'workspace3'


def test_workspace_runtime_is_off_by_default_and_team_options_go_together(provider):
    root = group(provider, nodes=1, addresses=('10.0.0.4',))
    assert json.loads((root / 'node0/secrets/runtime.json').read_text())['bindings'] == []
    assert not (root / 'node0/home/netclaw-federation/team-knowledge.json').exists()
    with pytest.raises(SystemExit, match='go together'):
        group(provider, '--team-knowledge-python', '/opt/kvenv/bin/python', nodes=1, addresses=('10.0.0.5',))
