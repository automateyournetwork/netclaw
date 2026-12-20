"""Direct collector trust and scope. All endpoints are fakes or local TLS servers."""
import datetime
import http.server
import ipaddress
import json
import os
from pathlib import Path
import ssl
import sys
import threading
from types import SimpleNamespace
import urllib.error

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'mcp-servers/reachability-mcp'))
import analyze
import server
import source_profiles as profiles
from reachability import collect, f5, ise, netscaler
from reachability.model import Budget

FLOW = dict(source='192.0.2.1', destination='198.51.100.20', protocol='tcp', port=443)


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    for k in list(os.environ):
        if k.startswith('REACHABILITY_') or k.lower().endswith('_proxy'):
            monkeypatch.delenv(k)
    monkeypatch.setenv('NO_PROXY', '127.0.0.1,localhost')


def private(path, data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return str(path)


def entry(tmp_path, name, kind='netscaler', host=None):
    return {'kind': kind, 'name': name, 'host': host or name + '.example.test',
            'credential_file': private(tmp_path / (name + '.cred'), dict(username='login-' + name, password='pw-' + name))}


def config(tmp_path, entries, tenant='blue'):
    return private(tmp_path / 'profiles.json', {'schema_version': 1, 'tenant': tenant, 'sources': entries})


def options(**kwargs):
    values = dict(insecure=False, tenant=None, cache=None, testbed=None, bigip=None, lab_allow_unknown_ssh=False)
    return SimpleNamespace(**dict(values, **kwargs))


def test_appliance_accounts_are_distinct_and_process_state_never_changes(tmp_path, monkeypatch):
    path = config(tmp_path, [entry(tmp_path, 'north'), entry(tmp_path, 'south')])
    monkeypatch.setenv('REACHABILITY_SOURCE_PROFILES', path)
    monkeypatch.setenv('NS_USER', 'unrelated')
    monkeypatch.setenv('NS_PASS', 'untouched')
    # A stale legacy credential without an endpoint is never used for a profile.
    monkeypatch.setenv('REACHABILITY_NS_USER', 'unused')
    monkeypatch.setenv('REACHABILITY_NS_PASSWORD', 'unused')
    opened = []
    monkeypatch.setattr(collect, 'nitro_getter', lambda h, u, p, **kw: opened.append((h, u, p, kw)) or (lambda _: {}))
    monkeypatch.setattr(collect, 'collect_netscaler', lambda n, get, **kw: {'tenant': kw['tenant'], 'rest': {}})
    args = options(source_profiles=path, cache=str(tmp_path / 'cache'))
    raw = {}
    args.rest_sources = profiles.bind(args, raw)
    assert args.tenant == raw['tenant'] == 'blue'
    assert all('pw-' not in repr(v) and 'login-' not in repr(v) for v in args.rest_sources)
    snap = analyze.live_snapshot(args, Budget())
    assert list(snap['netscaler']) == ['north', 'south']
    assert opened == [(k + '.example.test', 'login-' + k, 'pw-' + k, {'verify': True, 'ca_bundle': None})
                      for k in ('north', 'south')]
    assert 'pw-' not in json.dumps(snap)
    report = server.analyze_flow(**FLOW)
    assert report['outcome'] == 'result'
    assert os.environ['NS_USER'] == 'unrelated' and os.environ['NS_PASS'] == 'untouched'
    assert 'pw-' not in json.dumps(report) and path not in json.dumps(server.sources())


def test_legacy_credentials_are_not_exported(monkeypatch):
    monkeypatch.setenv('REACHABILITY_NETSCALER', 'front=front.example.test')
    monkeypatch.setenv('REACHABILITY_NS_USER', 'local-reader')
    monkeypatch.setenv('REACHABILITY_NS_PASSWORD', 'local-value')
    monkeypatch.setenv('NS_USER', 'other-reader')
    monkeypatch.setenv('NS_PASS', 'other-value')
    def fake(host, username, password, **options):
        assert (username, password) == ('local-reader', 'local-value')
        assert os.environ['NS_USER'] == 'other-reader'
        return lambda _: {}
    monkeypatch.setattr(collect, 'nitro_getter', fake)
    monkeypatch.setattr(collect, 'collect_netscaler', lambda *a, **kw: {'rest': {}})
    assert server.analyze_flow(**FLOW)['outcome'] == 'result'
    assert os.environ['NS_PASS'] == 'other-value'
    monkeypatch.setenv('REACHABILITY_NETSCALER', 'first,second')
    assert server.analyze_flow(**FLOW)['reason'] == 'multiple_hosts_require_source_profiles'


@pytest.mark.parametrize('change', ['tenant', 'reference', 'insecure', 'ssh', 'mixed', 'perms', 'link', 'bad_ca',
                                    'another_field', 'missing', 'scheme', 'inline', 'duplicate', 'address', 'duplicate_key'])
def test_profile_failure_precedes_transport_and_does_not_disclose_values(tmp_path, monkeypatch, change):
    source = entry(tmp_path, 'private-alias')
    second = entry(tmp_path, 'other')
    args = {}
    credentials = Path(source['credential_file'])
    if change == 'tenant':
        args['tenant'] = 'red'
    elif change == 'reference':
        args['reference'] = dict(FLOW, tenant='red')
    elif change == 'insecure':
        monkeypatch.setenv('REACHABILITY_INSECURE', '1')
    elif change == 'ssh':
        monkeypatch.setenv('REACHABILITY_LAB_ALLOW_UNKNOWN_SSH', '1')
    elif change == 'mixed':
        monkeypatch.setenv('REACHABILITY_TESTBED', 'would-open')
        monkeypatch.setenv('REACHABILITY_BIGIP', 'unrelated')
        monkeypatch.setenv('REACHABILITY_F5_USER', 'unused')
        monkeypatch.setenv('REACHABILITY_F5_PASSWORD', 'unused')
    elif change == 'perms':
        credentials.chmod(0o644)
    elif change == 'link':
        link = tmp_path / 'reference'
        link.symlink_to(credentials)
        source['credential_file'] = str(link)
    elif change == 'bad_ca':
        source['ca_bundle'] = 'missing'
    elif change == 'another_field':
        source['allow_invalid'] = True
    elif change == 'missing':
        del second['credential_file']
    elif change == 'scheme':
        source['host'] = 'https://private-alias'
    elif change == 'inline':
        source['password'] = 'inline'
    elif change == 'duplicate':
        second['name'] = source['name']
    elif change == 'address':
        source['host'] = 'private-alias@other.example.test'
    elif change == 'duplicate_key':
        credentials.write_text('{"username":"u","password":"a","password":"b"}')
    path = config(tmp_path, [source, second])
    monkeypatch.setenv('REACHABILITY_SOURCE_PROFILES', path)
    monkeypatch.setattr(collect, 'nitro_getter', lambda *a, **kw: pytest.fail('transport called'))
    report = server.analyze_flow(**FLOW, **args)
    assert report['outcome'] == 'collection_refused'
    assert not any(value in json.dumps(report) for value in ('private-alias', 'pw-', str(tmp_path), 'other.example.test'))


def test_source_changes_partition_cache_and_inventories_cannot_redirect_logins(tmp_path):
    device = entry(tmp_path, 'front', 'bigip')
    path = config(tmp_path, [device])
    args = options(source_profiles=path)
    args.rest_sources = profiles.bind(args, {})
    source = args.rest_sources[0]
    assert profiles.targeted_bigip(args, 'front', {'host': device['host'], 'tenant': 'blue'}) is source
    for e in ({'host': 'outside'}, {'host': device['host'], 'port': 123}, {'host': device['host'], 'tenant': 'red'}):
        with pytest.raises(profiles.SourceRefused):
            profiles.targeted_bigip(args, 'front', e)
    key = source.cache(tmp_path)
    other = profiles.read_profiles(config(tmp_path, [device], tenant='green'))[0]
    assert key != other.cache(tmp_path)
    assert key != profiles.read_profiles(config(tmp_path, [dict(device, host='other.example.test')]))[0].cache(tmp_path)
    assert 'front' not in key.name and 'login-' not in key.name


def test_ssh_identity_and_port_are_operator_owned(monkeypatch, tmp_path):
    dev = {'credentials': {'default': {'username': 'reader', 'password': 'local'}},
           'connections': {'cli': {'protocol': 'ssh', 'ip': '192.0.2.9', 'port': 2022}}, 'os': 'iosxe'}
    with pytest.raises(profiles.SourceRefused, match='ssh_known_hosts_required'):
        analyze._ssh_binding(options(), dev)
    pin = tmp_path / 'hosts'
    pin.touch()
    monkeypatch.setenv('REACHABILITY_KNOWN_HOSTS', str(pin))
    for e in ({'host': '192.0.2.99'}, {'port': 22}):
        with pytest.raises(profiles.SourceRefused, match='inventory_source_mismatch'):
            analyze._ssh_binding(options(), dev, e)
    with pytest.raises(profiles.SourceRefused, match='conflicting_ssh_policy'):
        analyze._ssh_binding(options(lab_allow_unknown_ssh=True), dev)
    factory, _ = analyze._ssh_binding(options(), dev, {'host': '192.0.2.9', 'port': 2022})
    assert factory.keywords['known_hosts'] == str(pin) and not factory.keywords['lab_allow_unknown']


@pytest.mark.parametrize('collector', [collect.collect_fmc, collect.collect_aci])
def test_fresh_cache_avoids_controller_login_and_expiry_obeys_budget(tmp_path, collector):
    def login():
        pytest.fail('network login not permitted')
    collect._cache_write(tmp_path, 'edge', {'tenant': 'blue', 'collected_ms': 2000})
    budget = Budget(max_commands=0)
    assert collector('edge', login, tenant='blue', cache=tmp_path, now_ms=2001, budget=budget)['reused']
    for tenant, now in (('red', 2001), ('blue', 1000), ('blue', 3000000)):
        with pytest.raises(collect.BudgetExhausted):
            collector('edge', login, tenant=tenant, cache=tmp_path, now_ms=now, budget=budget)
    with pytest.raises(collect.BudgetExhausted, match='device_query_budget'):
        collector('edge', login, tenant='other', budget=Budget(max_device_queries=0))


def test_cache_aliases_and_links_cannot_overwrite_other_files(tmp_path):
    outside = tmp_path / 'other'
    private(outside, {'collected_ms': 1000})
    cache = tmp_path / 'cache'
    cache.mkdir()
    (cache / 'controller.json').symlink_to(outside)
    (cache / 'controller.tmp').symlink_to(outside)
    assert collect._cache_read(cache, 'controller', 100, 1010) is None
    collect._cache_write(cache, 'controller', {'collected_ms': 1234})
    assert json.loads(outside.read_text()) == {'collected_ms': 1000}
    with pytest.raises(collect.CollectionRefused):
        collect._cache_write(cache, '../other', {})


def test_snapshot_wins_over_all_live_sources(tmp_path, monkeypatch):
    path = ROOT / 'tests/reachability/fixtures/workshop_snapshot.json'
    monkeypatch.setenv('REACHABILITY_SNAPSHOT', str(path))
    monkeypatch.setenv('REACHABILITY_INVENTORY', str(tmp_path / 'absent'))
    monkeypatch.setenv('REACHABILITY_SOURCE_PROFILES', str(tmp_path / 'private'))
    monkeypatch.setattr(analyze, 'live_snapshot', lambda *a: pytest.fail('unexpected live source'))
    assert server.analyze_flow(**FLOW)['outcome'] == 'result'


def test_legacy_lab_tls_exception_is_labeled_and_does_not_disable_ssh(monkeypatch):
    monkeypatch.setenv('REACHABILITY_INSECURE', '1')
    monkeypatch.setenv('REACHABILITY_BIGIP', 'one=one.test')
    monkeypatch.setenv('REACHABILITY_F5_USER', 'test-login')
    monkeypatch.setenv('REACHABILITY_F5_PASSWORD', 'test-value')
    monkeypatch.setattr(collect, 'rest_getter', lambda *a, **k: lambda _: {})
    monkeypatch.setattr(collect, 'collect_bigip', lambda *a, **kw: {'rest': {}})
    assert server.analyze_flow(**FLOW)['lab_exceptions'] == ['lab_insecure_tls']
    with pytest.raises(collect.CollectionRefused, match='ssh_known_hosts_required'):
        collect.ssh_runner('192.0.2.2', 'reader', 'example')


def certificate(folder, ip):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    folder.mkdir()
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'test')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=1))
            .not_valid_after(now + datetime.timedelta(hours=1))
            .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(ip))]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    public, secret = folder / 'trust.crt', folder / 'test.key'
    public.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    secret.touch(mode=0o600)
    secret.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    return public, secret


@pytest.fixture
def local_https(tmp_path):
    public, secret = certificate(tmp_path / 'server', '127.0.0.1')
    unrelated, _ = certificate(tmp_path / 'unrelated', '127.0.0.1')
    calls = []
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self):
            # Drain the APIC login POST before closing. An unread TLS request can reset the socket on Linux.
            length = int(self.headers.get('Content-Length', 0))
            assert 0 <= length <= 4096
            assert len(self.rfile.read(length)) == length
            if self.path == '/api/aaaLogin.json':
                assert self.command == 'POST' and length > 0
            calls.append((self.command, self.path))
            payload = b'{"imdata":[{"aaaLogin":{"attributes":{"token":"test-token"}}}]}'
            self.send_response(302 if self.server.redirect else 200)
            if self.server.redirect:
                self.send_header('Location', '/must-never-receive-credentials')
            self.send_header('X-auth-access-token', 'test-token')
            self.send_header('DOMAIN_UUID', 'test-domain')
            self.send_header('Content-Length', str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        do_GET = do_POST = reply
    server_ = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server_.redirect = False
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(public, secret)
    server_.socket = ctx.wrap_socket(server_.socket, server_side=True)
    worker = threading.Thread(target=server_.serve_forever, kwargs={'poll_interval': .01})
    worker.start()
    try:
        yield server_, public, unrelated, calls
    finally:
        server_.shutdown()
        server_.server_close()
        worker.join()


@pytest.mark.parametrize('kind', ['apic', 'fmc', 'ise', 'netscaler', 'bigip'])
def test_independent_ca_hostname_checks_and_redirect_refusal_for_each_client(local_https, kind, tmp_path):
    httpd, public, unrelated, calls = local_https
    def connect(ca, host='127.0.0.1'):
        row = entry(tmp_path, 'controller', kind, f'{host}:{httpd.server_port}')
        row['ca_bundle'] = str(ca)
        src = profiles.read_profiles(config(tmp_path, [row]))[0]
        if kind == 'apic':
            return src.client(collect.ApicApi)
        if kind == 'fmc':
            return src.client(collect.FmcApi)
        if kind == 'ise':
            return src.client(collect.ise_getter)(ise.MNT_VERSION)[0]
        if kind == 'bigip':
            return src.client(collect.rest_getter)(next(iter(f5.PATHS)))
        return src.client(collect.nitro_getter)(next(iter(netscaler.RESOURCES)))
    connect(public)
    assert len(calls) == 1
    with pytest.raises(urllib.error.URLError):
        connect(unrelated)
    with pytest.raises(urllib.error.URLError):
        connect(public, 'localhost')
    assert len(calls) == 1
    httpd.redirect = True
    if kind == 'ise':
        assert connect(public) == 302
    else:
        with pytest.raises(urllib.error.HTTPError) as caught:
            connect(public)
        assert caught.value.code == 302
    assert len(calls) == 2 and all(path != '/must-never-receive-credentials' for _, path in calls)
