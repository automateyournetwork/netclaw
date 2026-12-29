"""Spec 291: the optional ziti transport. Local only: no controller, no openziti package needed.

The stub SDK here connects synchronously and reports whatever caller name it is given. The real SDK behaviour is
covered by labs/openziti/test_ziti_live.py, which skips unless NETCLAW_ZITI_LAB=1.
"""
import asyncio
import copy
import socket

import pytest

from bgp.federation import exporter_tls as tls
from bgp.federation import ziti_transport
from bgp.federation.endpoint_registry import Registry, export_bundle, import_bundle, route, transport_kind, validate
from test_endpoint_registry_168 import registry_data
from test_exporter_tls_168 import material


@pytest.fixture
def ziti_data(registry_data):
    """A schema-2 ziti registry: no routing or bind address, the service name is in address_ref."""
    value = copy.deepcopy(registry_data)
    value['schemaVersion'] = 2
    for entry, service in zip(value['entries'], ('myrisk-in2n', 'myrisk-en2n')):
        for key in ('reservation_id', 'routing_host', 'routing_port', 'bind_host', 'bind_port'):
            entry.pop(key, None)
        entry.update(transport='ziti', address_ref=service)
    return value


def test_ziti_registry_roundtrip_and_bundle(tmp_path, ziti_data):
    registry = Registry(tmp_path/'ziti.json', 'test-installation')
    registry.replace(ziti_data, expected_revision=0)
    assert registry.load() == ziti_data
    assert all(transport_kind(e) == 'ziti' for e in registry.load()['entries'])
    assert [s['routing_host'] for s in registry.status()['services']] == ['ziti://myrisk-in2n', 'ziti://myrisk-en2n']
    bundle = export_bundle(ziti_data['entries'][0])
    assert bundle['endpoint']['transport'] == 'ziti'
    assert bundle['endpoint']['address_ref'] == 'myrisk-in2n'
    assert not {'routing_host', 'routing_port', 'bind_host', 'bind_port'} & set(bundle['endpoint'])
    other = Registry(tmp_path/'member'/'registry.json', 'member-installation')
    import_bundle(other, bundle, expected_revision=0)
    assert other.entry('members')['transport'] == 'ziti'
    assert route(other.entry('members')) == ('ziti://myrisk-in2n', 0)


@pytest.mark.parametrize('key,value', [('routing_host', 'border.example.test'), ('routing_port', 7180),
                                       ('bind_host', '127.0.0.1'), ('bind_port', 7180)])
def test_ziti_entry_with_a_tcp_address_refused(ziti_data, key, value):
    ziti_data['entries'][0][key] = value
    with pytest.raises(ValueError):
        validate(ziti_data, 'test-installation')


def test_ziti_uniqueness_is_by_service_name(ziti_data):
    validate(ziti_data, 'test-installation')  # two entries without a TCP address are not duplicates
    ziti_data['entries'][1]['address_ref'] = ziti_data['entries'][0]['address_ref']
    with pytest.raises(ValueError, match='duplicate'):
        validate(ziti_data, 'test-installation')


def test_ziti_address_update_changes_the_service_only(tmp_path, ziti_data):
    registry = Registry(tmp_path/'ziti.json', 'test-installation')
    registry.replace(ziti_data, expected_revision=0)
    with pytest.raises(ValueError, match='no host or port'):
        registry.update_address('members', 'border.example.test', 7180, 'other-in2n', expected_revision=1)
    registry.update_address('members', None, None, 'other-in2n', expected_revision=1)
    assert registry.entry('members')['address_ref'] == 'other-in2n'


@pytest.mark.parametrize('endpoint,expected', [('ziti://myrisk-in2n', 'myrisk-in2n'), ('border:7180', None),
                                               (None, None)])
def test_service_name(endpoint, expected):
    assert ziti_transport.service_name(endpoint) == expected


@pytest.mark.parametrize('endpoint', ['ziti://', 'ziti://bad name', 'ziti://svc:7180', 'ziti://a/b'])
def test_service_name_refuses_bad_names(endpoint):
    with pytest.raises(ValueError):
        ziti_transport.service_name(endpoint)


@pytest.mark.parametrize('field,value', [('transport', 'openziti'), ('transport', 'Ziti'),
                                         ('address_ref', ''), ('address_ref', 'bad service name')])
def test_ziti_ambiguous_entry_refused(ziti_data, field, value):
    ziti_data['entries'][0][field] = value
    with pytest.raises(ValueError):
        validate(ziti_data, 'test-installation')


@pytest.mark.parametrize('value', ['', 'relative/identity.json', '/nonexistent/identity.json'])
def test_identity_must_be_an_absolute_existing_file(monkeypatch, value):
    monkeypatch.setenv('N2N_ZITI_IDENTITY', value)
    with pytest.raises(ziti_transport.ZitiUnavailable, match='N2N_ZITI_IDENTITY'):
        ziti_transport.identity_path()


@pytest.mark.parametrize('mode', [0o640, 0o604])
def test_identity_readable_by_others_is_refused(monkeypatch, tmp_path, mode):
    identity = tmp_path / 'id.json'; identity.write_text('{}'); identity.chmod(mode)
    monkeypatch.setenv('N2N_ZITI_IDENTITY', str(identity))
    with pytest.raises(ziti_transport.ZitiUnavailable, match='chmod 600'):
        ziti_transport.identity_path()
    identity.chmod(0o600)
    assert ziti_transport.identity_path() == str(identity)


def test_module_import_does_not_need_openziti():
    # Installs that never use transport ziti must not need the optional package.
    import importlib.util
    source = importlib.util.find_spec('bgp.federation.ziti_transport').loader.get_source('bgp.federation.ziti_transport')
    top = [l for l in source.splitlines() if l.startswith(('import ', 'from '))]
    assert not any('openziti' in l for l in top)


async def _pair_over_given_sockets(material, server_hostname='border.example.test'):
    """start_server/open_connection with sock=, as the ziti path calls them; TLS checks unchanged."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0)); listener.listen(4); listener.setblocking(False)
    port = listener.getsockname()[1]
    accepted = asyncio.Queue()
    server = await tls.start_server(lambda r, w: accepted.put_nowait((r, w)), None, None,
                                    cert_file=material['cert'], key_file=material['key'], sock=listener)
    dial = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    dial.connect(('127.0.0.1', port)); dial.setblocking(False)
    return server, accepted, dial


@pytest.mark.asyncio
async def test_given_sockets_keep_exporter_tls(material):
    server, accepted, dial = await _pair_over_given_sockets(material)
    try:
        cr, cw = await tls.open_connection(None, None, ca_file=material['ca'],
                                           server_hostname='border.example.test', sock=dial)
        sr, sw = await asyncio.wait_for(accepted.get(), 3)
        assert cw.get_extra_info('tls_version') == 'TLSv1.3'
        assert cw.get_extra_info('tls_exporter') == sw.get_extra_info('tls_exporter')
        cw.write(b'ping'); await cw.drain()
        assert await asyncio.wait_for(sr.readexactly(4), 3) == b'ping'
        cw.close(); sw.close()
    finally:
        server.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('failure', ['tls_name', 'ca'])
async def test_given_sockets_still_refuse_wrong_identity(material, failure):
    server, accepted, dial = await _pair_over_given_sockets(material)
    kw = {'ca_file': material['ca'], 'server_hostname': 'border.example.test'}
    kw.update({'tls_name': {'server_hostname': 'other.example.test'}, 'ca': {'ca_file': material['other']}}[failure])
    try:
        with pytest.raises(Exception):
            await asyncio.wait_for(tls.open_connection(None, None, sock=dial, **kw), 5)
        assert accepted.empty()
    finally:
        server.close()


# --- service and daemon wiring, with the ziti SDK replaced by plain loopback sockets -------------------------

class FakeZiti:
    """Stands in for ziti_transport's SDK calls. A service name maps to a loopback address; records dials/binds."""

    def __init__(self):
        self.dials, self.binds, self.routes, self.sockets = [], [], {}, []

    async def connect_socket(self, service, timeout=30.0):
        self.dials.append(service)
        if service not in self.routes:
            raise ziti_transport.ZitiUnavailable('no Dial access to ' + service)
        sock = socket.create_connection(self.routes[service])
        sock.setblocking(False)
        self.sockets.append(sock)
        return sock

    async def bind_socket(self, service, backlog=16):
        self.binds.append(service)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(('127.0.0.1', 0)); sock.listen(backlog); sock.setblocking(False)
        self.routes[service] = sock.getsockname()
        return sock

    def as_ziti(self, entry):
        """A direct_tcp dial entry turned into a ziti entry whose service reaches the same loopback address."""
        entry = dict(entry)
        service = 'svc-%d' % len(self.routes)
        self.routes[service] = (entry.pop('routing_host'), entry.pop('routing_port'))
        entry.update(transport='ziti', address_ref=service)
        return entry


@pytest.fixture
def fake_ziti(monkeypatch):
    fake = FakeZiti()
    monkeypatch.setattr(ziti_transport, 'connect_socket', fake.connect_socket)
    monkeypatch.setattr(ziti_transport, 'bind_socket', fake.bind_socket)
    return fake


# test_ngrok_transport_168 holds the spec 168 TLS and consent cases for every registry transport, not only ngrok.
# These rerun them with the member or peer dialing a fake OpenZiti service.
@pytest.mark.asyncio
@pytest.mark.parametrize('failure', [None, 'tls_name', 'ca', 'border_identity'])
async def test_strict_in2n_dial_over_ziti(tmp_path, material, monkeypatch, fake_ziti, failure):
    from functools import partial
    import test_ngrok_transport_168 as security
    monkeypatch.setattr(security, 'pair', partial(security.pair, direct=True, ziti=fake_ziti.as_ziti))
    if failure:
        await security.test_strict_identity_refusals(tmp_path, material, failure)
    else:
        await security.test_strict_enrollment_reconnect_behind_loopback_forwarding(tmp_path, material)
    # A wrong Border identity is refused before any dial.
    assert bool(fake_ziti.dials) == (failure != 'border_identity'), 'member must dial the OpenZiti service by name'


@pytest.mark.asyncio
async def test_strict_dial_closes_the_ziti_socket_when_tls_cannot_start(tmp_path, material, fake_ziti):
    """A bad ca_file fails before exporter_tls owns the socket: the dial must close it, not leak it."""
    import test_ngrok_transport_168 as security
    async with security.pair(tmp_path, material, direct=True, ziti=fake_ziti.as_ziti) as (border, member, entry):
        with pytest.raises(Exception):
            await security.dial(member, dict(entry, ca_file=str(tmp_path / 'missing-ca.pem')),
                                border.risk.issue_token()['token'])
    assert fake_ziti.sockets and all(sock.fileno() == -1 for sock in fake_ziti.sockets)


@pytest.mark.asyncio
@pytest.mark.parametrize('failure', [None, 'pin', 'name', 'consent'])
async def test_en2n_dial_over_ziti(tmp_path, monkeypatch, fake_ziti, failure):
    from functools import partial
    import test_ngrok_transport_168 as security
    monkeypatch.setattr(security, 'external_pair', partial(security.external_pair, direct=True, ziti=fake_ziti.as_ziti))
    if failure:
        await security.test_external_strict_trust_refusal(tmp_path, failure)
    else:
        await security.test_public_ncfed_tls_pinned_identity_and_consent(tmp_path)
    assert fake_ziti.dials, 'peer must dial the OpenZiti service by name'


def _risk(role='border'):
    from types import SimpleNamespace
    return SimpleNamespace(get_risk=lambda: {'role': role, 'risk_name': 'myrisk'}, stack_enabled=lambda s: True)


def _daemon(monkeypatch, name):
    import test_ngrok_transport_168 as security
    daemon = security.load_entrypoint(name, 'mcp-servers/protocol-mcp/bgp-daemon-v2.py')
    monkeypatch.setattr(daemon, '_sync_risk_from_env', lambda fed: None)
    async def no_poller(fed): return None
    monkeypatch.setattr(daemon, '_in2n_posture_poller', no_poller)  # a forever task, not under test
    return daemon


async def _close(fed):
    for name in ('_in2n_server', '_public_ncfed_server'):
        server = getattr(fed, name, None)
        if server:
            server.close()
            await asyncio.wait_for(server.wait_closed(), 3)


@pytest.mark.asyncio
async def test_registry_daemon_binds_ziti_services_and_opens_no_tcp_port(tmp_path, material, monkeypatch, fake_ziti,
                                                                         ziti_data):
    from types import SimpleNamespace
    from bgp.federation import endpoint_registry
    daemon = _daemon(monkeypatch, 'ziti_daemon291')
    for entry in ziti_data['entries']:
        entry.update(cert_file=material['cert'], key_file=material['key'])
    registry = Registry(tmp_path/'registry.json', 'test-installation')
    registry.replace(ziti_data, expected_revision=0)
    monkeypatch.setattr(endpoint_registry, 'configured', lambda **kw: registry)
    fed = SimpleNamespace(risk=_risk(), registered_credential=lambda entry: None)
    try:
        await daemon._start_in2n(fed)
        assert fake_ziti.binds == ['myrisk-in2n', 'myrisk-en2n']
        assert fed._in2n_server.is_serving() and fed._public_ncfed_server.is_serving()
        assert set(fed._registered_listeners) == {'members', 'external'}
        # Each server listens only on the socket OpenZiti handed it.
        for server, service in ((fed._in2n_server, 'myrisk-in2n'), (fed._public_ncfed_server, 'myrisk-en2n')):
            assert [s.getsockname() for s in server.sockets] == [fake_ziti.routes[service]]
    finally:
        await _close(fed)


def _classic_tls(tmp_path):
    import ssl
    from bgp.federation import certs
    ca, key = certs.create_risk_ca('ziti-classic')
    crt, pkey = certs.issue_cert(ca, key, 'border.example.test', san='border.example.test')
    for name, value in [('ca.pem', ca), ('cert.pem', crt), ('key.pem', pkey)]:
        path = tmp_path/name; path.write_text(value); path.chmod(0o600)
    return ssl.create_default_context(cafile=str(tmp_path/'ca.pem'))


@pytest.mark.asyncio
async def test_classic_daemon_binds_ziti_service_with_tls(tmp_path, monkeypatch, fake_ziti):
    from types import SimpleNamespace
    from bgp.federation import endpoint_registry
    daemon = _daemon(monkeypatch, 'ziti_daemon291_classic')
    _classic_tls(tmp_path)
    monkeypatch.setattr(endpoint_registry, 'configured', lambda **kw: None)
    monkeypatch.delenv('N2N_IN2N_PORT', raising=False)
    monkeypatch.setenv('N2N_IN2N_ZITI_SERVICE', 'myrisk-in2n')
    for key in ('N2N_IN2N_TLS_CERT', 'N2N_IN2N_TLS_KEY'):
        monkeypatch.delenv(key, raising=False)
    fed = SimpleNamespace(risk=_risk())
    with pytest.raises(ValueError, match='certificate and key'):  # an OpenZiti service is never loopback
        await daemon._start_in2n(fed)
    monkeypatch.setenv('N2N_IN2N_TLS_CERT', str(tmp_path/'cert.pem'))
    monkeypatch.setenv('N2N_IN2N_TLS_KEY', str(tmp_path/'key.pem'))
    monkeypatch.setenv('N2N_IN2N_PORT', '11790')
    with pytest.raises(ValueError, match='not both'):
        await daemon._start_in2n(fed)
    monkeypatch.delenv('N2N_IN2N_PORT')
    try:
        await daemon._start_in2n(fed)
        assert fake_ziti.binds[-1] == 'myrisk-in2n' and fed._in2n_server.is_serving()
        assert [s.getsockname() for s in fed._in2n_server.sockets] == [fake_ziti.routes['myrisk-in2n']]
    finally:
        await _close(fed)


def test_classic_member_dial_options_need_the_tls_name(monkeypatch):
    from types import SimpleNamespace
    from bgp.federation import endpoint_registry, internal_security
    monkeypatch.setattr(endpoint_registry, 'configured', lambda **kw: None)
    monkeypatch.delenv('N2N_IN2N_TLS_NAME', raising=False)
    with pytest.raises(ValueError, match='N2N_IN2N_TLS_NAME'):
        internal_security.dial_options(SimpleNamespace(), 'ziti://myrisk-in2n', 0)
    monkeypatch.setenv('N2N_IN2N_TLS_NAME', 'border.example.test')
    host, port, options = internal_security.dial_options(SimpleNamespace(), 'ziti://myrisk-in2n', 0)
    assert (host, port, options['server_hostname']) == ('ziti://myrisk-in2n', 0, 'border.example.test')
    assert options['ssl_context'] is not None


@pytest.mark.asyncio
async def test_classic_member_enrolls_over_ziti(tmp_path, monkeypatch, fake_ziti):
    """Scenario 1: the classic Border binds a service with TLS; the member dials ziti://<service> by name."""
    import ssl
    from test_internal_transport import _service
    client = _classic_tls(tmp_path)
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server_ctx.load_cert_chain(tmp_path/'cert.pem', tmp_path/'key.pem')
    border = _service(tmp_path/'border', 65001, '4.4.4.4', 'Border')
    member = _service(tmp_path/'member', 65001, '4.4.4.4', 'Member')
    border.risk.set_role('border', risk_name='myrisk', enabled_stacks='in2n')
    member.risk.set_role('member', risk_name='myrisk', self_member_id='myrisk/member1')
    server = await ziti_transport.start_server(lambda r, w: border.accept_internal(r, w), 'myrisk-in2n', ssl=server_ctx)
    try:
        token = border.risk.issue_token()['token']
        with pytest.raises(ValueError, match='N2N_IN2N_TLS_NAME'):
            await member.dial_border('ziti://myrisk-in2n', 0, enrollment_token=token, ssl_context=client)
        with pytest.raises(ssl.SSLCertVerificationError):  # NetClaw's TLS name check still bites
            await member.dial_border('ziti://myrisk-in2n', 0, enrollment_token=token, ssl_context=client,
                                     server_hostname='other.example.test')
        result = await member.dial_border('ziti://myrisk-in2n', 0, enrollment_token=token, ssl_context=client,
                                          server_hostname='border.example.test')
        assert result['pinned'] and member.border_channel.trusted
        assert fake_ziti.dials == ['myrisk-in2n', 'myrisk-in2n']
        with pytest.raises(ziti_transport.ZitiUnavailable):  # no Dial access to the service
            await member.dial_border('ziti://other-in2n', 0, ssl_context=client, server_hostname='border.example.test')
    finally:
        if member.border_channel:
            await member.border_channel.close()
        for channel in list(border.member_channels.values()):
            await channel.close()
        server.close()
        border.manager.close(); member.manager.close()


@pytest.mark.asyncio
async def test_md5_key_on_a_ziti_dial_is_refused():
    from bgp.transport_security import TransportConfigError, open_connection
    with pytest.raises(TransportConfigError, match='OpenZiti'):
        await open_connection('ziti://border-a-mesh', 0, md5_key=b'secret')


@pytest.mark.asyncio
async def test_tunnel_dials_a_ziti_mesh_endpoint(monkeypatch):
    from bgp import transport_security
    from bgp.tunnel import TunnelManager
    dialed = []
    async def refuse(host, port, **kwargs):
        dialed.append((host, port)); raise ConnectionRefusedError
    monkeypatch.setattr(transport_security, 'open_connection', refuse)
    manager = TunnelManager(65001, None)
    assert not await manager.initiate_tunnel(65007, 'ziti://border-a-mesh', retries=1, retry_delay=0)
    assert dialed == [('ziti://border-a-mesh', 0)]


# --- the SDK wrapper itself, against a stub openziti module (no controller) ----------------------------------

class StubZitiSDK:
    """Imitates the openziti calls ziti_transport makes: load, ZitiContext.connect/bind, zitisock.ZitiSocket."""

    def __init__(self, target, mode='ok'):
        import types
        self.target, self.mode = target, mode
        self.loads, self.load_threads, self.connects, self.bind_threads, self.sockets = [], [], [], [], []
        self.module = types.ModuleType('openziti')
        self.module.zitisock = types.ModuleType('openziti.zitisock')
        self.module.zitisock.ZitiSocket = socket.socket
        self.module.load, self.module.strerror = self.load, lambda err: 'stub error %d' % err

    def load(self, path, timeout_ms):
        import threading
        self.loads.append(path); self.load_threads.append(threading.current_thread())
        if self.mode == 'load-fails':
            return None, -17
        stub = self

        class Context:
            def connect(self, service, timeout=None):
                stub.connects.append(service)
                if stub.mode == 'sdk-error':
                    raise Exception(-24, 'no service ' + service)
                if stub.mode == 'os-error':
                    raise OSError(-18, 'Unknown error -18')
                if stub.mode == 'slow':
                    import time
                    time.sleep(0.3)
                sock = socket.create_connection(stub.target, timeout=timeout)
                stub.sockets.append(sock)
                return sock

            def bind(self, service, sock=None):
                stub.bind_threads.append(threading.current_thread())
                if stub.mode == 'bind-fails':
                    raise Exception(-24, 'service not found')
                if stub.mode == 'os-error':  # what the real SDK raises for no Bind policy
                    raise OSError(-18, 'Unknown error -18')
                sock.bind(('127.0.0.1', 0))
                return sock
        return Context(), 0


@pytest.fixture
def stub_sdk(monkeypatch, tmp_path):
    import sys
    identity = tmp_path / 'id.json'; identity.write_text('{}'); identity.chmod(0o600)
    monkeypatch.setenv('N2N_ZITI_IDENTITY', str(identity))
    monkeypatch.setattr(ziti_transport, '_context', None)
    monkeypatch.setattr(ziti_transport, 'SERVICE_WAIT', 0.2)
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(('127.0.0.1', 0)); listener.listen(4)
    closed = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    closed.bind(('127.0.0.1', 0)); closed_port = closed.getsockname()[1]; closed.close()

    def make(mode='ok', refused=False):
        stub = StubZitiSDK(('127.0.0.1', closed_port) if refused else listener.getsockname(), mode)
        monkeypatch.setitem(sys.modules, 'openziti', stub.module)
        monkeypatch.setitem(sys.modules, 'openziti.zitisock', stub.module.zitisock)
        return stub
    yield make
    listener.close()


@pytest.mark.asyncio
async def test_sdk_connect_dials_by_service_name_and_loads_once_off_the_loop(stub_sdk):
    import threading
    stub = stub_sdk()
    for _ in range(2):
        sock = await ziti_transport.connect_socket('myrisk-in2n')
        assert sock.getpeername() and not sock.getblocking()
        sock.close()
    assert stub.connects == ['myrisk-in2n', 'myrisk-in2n']
    assert len(stub.loads) == 1, 'one identity per process'
    assert stub.load_threads[0] is not threading.main_thread()


@pytest.mark.asyncio
async def test_sdk_connect_refused_raises(stub_sdk):
    stub_sdk(refused=True)
    with pytest.raises(OSError) as raised:
        await ziti_transport.connect_socket('myrisk-in2n')
    assert not isinstance(raised.value, BlockingIOError)


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['sdk-error', 'load-fails'])
async def test_sdk_errors_are_connection_errors_not_trust_refusals(stub_sdk, mode):
    stub = stub_sdk(mode)
    with pytest.raises(ziti_transport.ZitiUnavailable) as raised:
        await ziti_transport.connect_socket('myrisk-in2n')
    assert isinstance(raised.value, ConnectionError) and not isinstance(raised.value, ValueError)
    if mode == 'sdk-error':
        assert len(stub.connects) > 1, 'a fresh identity may not list its services yet: retry until SERVICE_WAIT'


@pytest.mark.asyncio
async def test_sdk_errors_after_the_identity_is_fresh_are_not_retried(stub_sdk, monkeypatch):
    stub = stub_sdk()
    (await ziti_transport.connect_socket('myrisk-in2n')).close()
    stub.mode = 'sdk-error'
    monkeypatch.setattr(ziti_transport, '_loaded_at', ziti_transport._loaded_at - ziti_transport.SERVICE_WAIT)
    with pytest.raises(ziti_transport.ZitiUnavailable):
        await ziti_transport.connect_socket('myrisk-in2n')
    assert len(stub.connects) == 2, 'no Dial policy or no such service is permanent once the identity is loaded'


@pytest.mark.asyncio
async def test_a_dial_the_caller_gives_up_on_closes_its_socket(stub_sdk):
    """A thread cannot be cancelled: the socket it returns after a timeout or cancellation is closed, not leaked."""
    stub = stub_sdk('slow')
    with pytest.raises(asyncio.TimeoutError):
        await asyncio.wait_for(ziti_transport.connect_socket('myrisk-in2n'), 0.05)
    for _ in range(100):
        if stub.sockets and stub.sockets[0].fileno() == -1:
            break
        await asyncio.sleep(0.02)
    assert stub.sockets and stub.sockets[0].fileno() == -1


@pytest.mark.asyncio
async def test_missing_package_or_identity_is_unavailable(monkeypatch, stub_sdk):
    import sys
    stub_sdk()
    monkeypatch.setenv('N2N_ZITI_IDENTITY', '')
    with pytest.raises(ziti_transport.ZitiUnavailable, match='N2N_ZITI_IDENTITY'):
        await ziti_transport.connect_socket('myrisk-in2n')
    monkeypatch.setitem(sys.modules, 'openziti', None)  # import fails
    with pytest.raises(ziti_transport.ZitiUnavailable, match='requirements-ziti.txt'):
        await ziti_transport.connect_socket('myrisk-in2n')


@pytest.mark.asyncio
async def test_sdk_bind_runs_off_the_loop_and_listens(monkeypatch, stub_sdk):
    import threading
    stub = stub_sdk()
    sock = await ziti_transport.bind_socket('myrisk-in2n')
    try:
        assert not sock.getblocking()
        assert stub.bind_threads[0] is not threading.main_thread()
        probe = socket.create_connection(sock.getsockname(), timeout=2); probe.close()  # it is listening
    finally:
        sock.close()
    monkeypatch.setattr(ziti_transport, '_context', None)
    stub_sdk('bind-fails')
    with pytest.raises(ziti_transport.ZitiUnavailable, match='myrisk-in2n'):
        await ziti_transport.bind_socket('myrisk-in2n')


@pytest.mark.asyncio
async def test_sdk_negative_errno_is_named_unavailable(stub_sdk):
    """The real SDK raises OSError(-18) for no Bind or Dial policy; the operator sees the SDK's text, not Errno -18."""
    stub_sdk('os-error')
    with pytest.raises(ziti_transport.ZitiUnavailable,
                       match=r'bind of myrisk-in2n failed: stub error -18 \(-18\).*Bind policy'):
        await ziti_transport.bind_socket('myrisk-in2n')
    with pytest.raises(ziti_transport.ZitiUnavailable, match=r'dial of myrisk-in2n failed: stub error -18'):
        await ziti_transport.connect_socket('myrisk-in2n')


@pytest.mark.asyncio
async def test_a_caller_name_outside_the_rule_is_closed_and_the_server_keeps_accepting(stub_sdk, monkeypatch):
    """The dialer chooses its caller name: a newline in it would forge a daemon log line."""
    stub_sdk()
    names = iter(['x\n2026-12-22 INFO forged log line', '', 'border-b'])
    monkeypatch.setattr(socket.socket, 'accept',
                        lambda self, _real=socket.socket.accept: (_real(self)[0], (next(names), 0)))
    peers = asyncio.Queue()
    server = await ziti_transport.start_server(lambda r, w: peers.put_nowait(w.get_extra_info('peername')),
                                               'border-a-mesh')
    try:
        probes = []
        for _ in range(3):
            probes.append(socket.create_connection(server.sockets[0].getsockname(), timeout=2))
            await asyncio.sleep(0.05)
        assert await asyncio.wait_for(peers.get(), 3) == ('ziti-identity:border-b', 0)
        assert peers.empty()
        probes[0].settimeout(2)
        assert probes[0].recv(1) == b'', 'the refused caller is closed'
        for probe in probes:
            probe.close()
    finally:
        server.close()


@pytest.mark.asyncio
async def test_accepted_connection_is_named_by_the_caller_identity(stub_sdk, monkeypatch):
    """zitilib.accept returns (fd, (caller identity name, 0)); the server's peername carries that name."""
    stub_sdk()
    monkeypatch.setattr(socket.socket, 'accept',
                        lambda self, _real=socket.socket.accept: (_real(self)[0], ('border-b', 0)))
    peers = asyncio.Queue()
    server = await ziti_transport.start_server(lambda r, w: peers.put_nowait(w.get_extra_info('peername')),
                                               'border-a-mesh')
    try:
        probe = socket.create_connection(server.sockets[0].getsockname(), timeout=2)
        assert await asyncio.wait_for(peers.get(), 3) == ('ziti-identity:border-b', 0)
        probe.close()
    finally:
        server.close()


# --- scenario 2 lifecycle, scenario 4 mesh, and the operator scripts ----------------------------------------

@pytest.mark.parametrize('action', ['start', 'stop', 'status', 'run'])
def test_ziti_registry_lifecycle_runs_the_owned_daemon(tmp_path, ziti_data, monkeypatch, action):
    """`netclaw peering transport start` with two ziti listeners starts the federation daemon, not ngrok."""
    from test_direct_transport_168 import test_direct_cli_dispatches_owned_daemon_without_token as dispatch
    dispatch(tmp_path, ziti_data, monkeypatch, action)


def test_ziti_registry_lifecycle_refuses_a_mix(tmp_path, ziti_data, monkeypatch):
    import test_direct_transport_168 as direct
    ziti_data['entries'][1].update(transport='direct_tcp', routing_host='border.example.test', routing_port=11791,
                                   bind_host='127.0.0.1', bind_port=11791)
    with pytest.raises(ValueError, match='mixed transports'):
        direct.test_direct_cli_dispatches_owned_daemon_without_token(tmp_path, ziti_data, monkeypatch, 'start')


def _bgp_open(asn, router_id):
    import struct
    body = struct.pack('!BHH4sB', 4, asn, 90, socket.inet_aton(router_id), 0)
    return b'\xff' * 16 + struct.pack('!HB', 19 + len(body), 1) + body


@pytest.mark.asyncio
@pytest.mark.parametrize('caller,matched', [('border-b', True), ('border-c', False)])
async def test_mesh_listener_on_ziti_matches_bgp_peer_by_identity_name(stub_sdk, monkeypatch, caller, matched):
    """Scenario 4: the mesh listener binds the service; a BGP peer is the caller's OpenZiti identity name."""
    from bgp.agent import BGPAgent
    from bgp.session import BGPSessionConfig
    stub_sdk()
    monkeypatch.setattr(socket.socket, 'accept', lambda self, _real=socket.socket.accept: (_real(self)[0], (caller, 0)))
    agent = BGPAgent(65007, '7.7.7.7', listen_ip=None, listen_port=0)
    agent.ziti_service = 'border-a-mesh'
    agent.add_peer(BGPSessionConfig(local_as=65007, local_router_id='7.7.7.7', local_ip='7.7.7.7', peer_as=65001,
                                    peer_ip='ziti-identity:border-b', passive=True, hold_time=90))
    accepted = []
    session = agent.sessions['ziti-identity:border-b']
    async def accept_connection(reader, writer, *args, **kwargs):
        accepted.append(writer.get_extra_info('peername')); writer.close()
    monkeypatch.setattr(session, 'accept_connection', accept_connection)
    await agent._start_listener()
    try:
        assert agent.server is None, 'no TCP listener without BGP_LISTEN_HOST'
        reader, writer = await asyncio.open_connection(*agent.ziti_server.sockets[0].getsockname())
        writer.write(_bgp_open(65001, '1.1.1.1')); await writer.drain()
        await asyncio.wait_for(reader.read(), 3)
        writer.close()
        assert accepted == ([('ziti-identity:border-b', 0)] if matched else [])
    finally:
        await agent.stop()
        assert not agent.ziti_server.is_serving()


@pytest.mark.asyncio
async def test_mesh_listener_on_ziti_keeps_an_explicit_tcp_listener(stub_sdk):
    """FR-018: an explicit BGP_LISTEN_HOST still opens TCP beside N2N_MESH_ZITI_SERVICE, for ngrok or TCP peers."""
    from bgp.agent import BGPAgent
    stub_sdk()
    agent = BGPAgent(65007, '7.7.7.7', listen_ip='127.0.0.1', listen_port=0)
    agent.ziti_service = 'border-a-mesh'
    await agent._start_listener()
    try:
        assert agent.ziti_server is not None and agent.server is not None
        assert agent.server.sockets[0].getsockname()[0] == '127.0.0.1'
        reader, writer = await asyncio.open_connection(*agent.server.sockets[0].getsockname())
        writer.close()
    finally:
        await agent.stop()
    assert not agent.server.is_serving() and not agent.ziti_server.is_serving()


@pytest.mark.asyncio
async def test_mesh_listener_on_ziti_refuses_to_start_without_access(stub_sdk):
    """No silent active-only fallback: a Border that asked for OpenZiti and cannot bind does not start."""
    from bgp.agent import BGPAgent
    stub_sdk('bind-fails')
    agent = BGPAgent(65007, '7.7.7.7', listen_ip='127.0.0.1', listen_port=0)
    agent.ziti_service = 'border-a-mesh'
    with pytest.raises(ziti_transport.ZitiUnavailable):
        await agent._start_listener()
    assert agent.server is None, 'no TCP listener opens when the OpenZiti bind fails'


@pytest.fixture(scope='module')
def daemon_module():
    import test_ngrok_transport_168 as security
    return security.load_entrypoint('ziti_daemon291_mesh', 'mcp-servers/protocol-mcp/bgp-daemon-v2.py')


@pytest.mark.parametrize(('environ', 'host'), [
    ({}, '0.0.0.0'),
    ({'BGP_LISTEN_HOST': '127.0.0.1'}, '127.0.0.1'),
    ({'N2N_IN2N_ZITI_SERVICE': 'myrisk-in2n'}, None),
    ({'N2N_ZITI_IDENTITY': '/secure/border-b.json'}, None),
    ({'N2N_MESH_ZITI_SERVICE': 'border-a-mesh'}, None),
    ({'N2N_IN2N_ZITI_SERVICE': 'myrisk-in2n', 'BGP_LISTEN_HOST': '0.0.0.0'}, '0.0.0.0'),
    ({'N2N_ZITI_IDENTITY': '/secure/border-b.json', 'BGP_LISTEN_HOST': '127.0.0.1'}, '127.0.0.1'),
])
def test_an_openziti_claw_opens_no_tcp_mesh_listener(daemon_module, environ, host):
    assert daemon_module.bgp_listen_host(environ) == host


def test_the_no_listener_default_is_logged(daemon_module, caplog):
    import logging
    with caplog.at_level(logging.WARNING):
        daemon_module.bgp_listen_host({'N2N_ZITI_IDENTITY': '/secure/border-b.json'})
    assert 'BGP_LISTEN_HOST' in caplog.text and 'N2N_MESH_ZITI_SERVICE' in caplog.text
    for environ in ({'N2N_ZITI_IDENTITY': '/secure/border-b.json', 'BGP_LISTEN_HOST': '127.0.0.1'},
                    {'N2N_MESH_ZITI_SERVICE': 'border-a-mesh'}):
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            daemon_module.bgp_listen_host(environ)
        assert caplog.text == ''


def test_an_agent_without_a_listen_address_opens_no_port():
    from bgp.agent import BGPAgent
    agent = BGPAgent(65001, '1.1.1.1', None, 0)
    asyncio.run(agent._start_listener())
    assert agent.server is None


@pytest.mark.parametrize(('environ', 'registry', 'error'), [
    ({}, False, None),
    ({'N2N_IN2N_ZITI_SERVICE': 'myrisk-in2n'}, False, None),
    ({'N2N_IN2N_ZITI_SERVICE': 'myrisk-in2n', 'N2N_IN2N_PORT': '11790'}, False, 'not both'),
    ({'N2N_IN2N_ZITI_SERVICE': 'myrisk-in2n'}, True, 'N2N_ENDPOINT_REGISTRY'),
    ({'N2N_IN2N_ZITI_SERVICE': 'bad name'}, False, 'service name'),
])
def test_classic_in2n_ziti_settings_are_checked_before_start(daemon_module, environ, registry, error):
    """main() calls this before it starts anything and exits 2 on ValueError, so a bad setting stops the daemon."""
    if error:
        with pytest.raises(ValueError, match=error):
            daemon_module.classic_in2n_ziti_service(environ, registry=registry)
    else:
        expected = 'myrisk-in2n' if environ else None
        assert daemon_module.classic_in2n_ziti_service(environ, registry=registry) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize('registry_exists', [False, True])
async def test_main_refuses_the_classic_service_with_a_registry_before_reading_it(daemon_module, monkeypatch, caplog,
                                                                                tmp_path, registry_exists):
    import logging
    registry = tmp_path / 'registry.json'
    if registry_exists:
        registry.write_text('{}')
    monkeypatch.setenv('N2N_IN2N_ZITI_SERVICE', 'myrisk-in2n')
    monkeypatch.setenv('N2N_ENDPOINT_REGISTRY', str(registry))
    with caplog.at_level(logging.CRITICAL), pytest.raises(SystemExit) as stopped:
        await daemon_module.main()
    assert stopped.value.code == 2
    assert 'Refusing to start: iN2N on OpenZiti' in caplog.text and 'N2N_ENDPOINT_REGISTRY' in caplog.text


def test_an_unsupported_bgp_listen_host_is_still_refused(daemon_module):
    with pytest.raises(ValueError, match='BGP_LISTEN_HOST'):
        daemon_module.bgp_listen_host({'N2N_IN2N_ZITI_SERVICE': 'myrisk-in2n', 'BGP_LISTEN_HOST': '10.0.0.1'})


@pytest.mark.parametrize('peer', [{'as': 65001, 'ziti_identity': 'border-b', 'md5_password': 'secret-key'},
                                  {'as': 65007, 'ip': 'ziti://border-a-mesh', 'md5_password': 'secret-key'}])
def test_md5_on_a_ziti_bgp_peer_is_refused_at_startup(daemon_module, peer):
    from bgp.transport_security import TransportConfigError
    with pytest.raises(TransportConfigError, match='OpenZiti'):
        daemon_module.peer_transport_options(peer, environ={})


def test_md5_on_a_ziti_agent_peer_is_refused():
    from bgp.agent import BGPAgent
    from bgp.session import BGPSessionConfig
    from bgp.transport_security import TransportConfigError
    agent = BGPAgent(65007, '7.7.7.7')
    for peer_ip in ('ziti-identity:border-b', 'ziti://border-a-mesh'):
        with pytest.raises(TransportConfigError, match='OpenZiti'):
            agent.add_peer(BGPSessionConfig(local_as=65007, local_router_id='7.7.7.7', local_ip='7.7.7.7',
                                            peer_as=65001, peer_ip=peer_ip, md5_password=b'secret-key'))


@pytest.mark.asyncio
@pytest.mark.parametrize('body,status,dialed', [
    ({'peer': 'as65007-7.7.7.7', 'host': 'ziti://border-a-mesh'}, 200, ('ziti://border-a-mesh', 0)),
    ({'peer': 'as65007-7.7.7.7', 'host': 'border-a.example.com'}, 400, None),
    ({'peer': 'as65007-7.7.7.7', 'host': 'ziti://bad name'}, 400, None)])
async def test_n2n_connect_takes_a_ziti_host_without_port(daemon_module, monkeypatch, body, status, dialed):
    from types import SimpleNamespace
    calls = []
    async def open_channel(peer_as, router_id, host, port, transport=None):
        calls.append((host, port))
    fed = SimpleNamespace(open_channel=open_channel,
                          manager=SimpleNamespace(local_consent=lambda *a: SimpleNamespace(value='pending')))
    monkeypatch.setattr(daemon_module, '_federation', fed)
    code, _ = await daemon_module.handle_n2n('POST', '/n2n/connect', body)
    await asyncio.sleep(0)
    assert code == status and calls == ([dialed] if dialed else [])


def _script(name):
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / 'scripts' / name
    spec = importlib.util.spec_from_file_location(Path(name).name.replace('-', '_').removesuffix('.py'), path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def test_enroll_names_the_identity_after_the_jwt_and_keeps_it_private(tmp_path, capsys):
    from types import SimpleNamespace
    peering = _script('ziti-peering.py')
    identity = '{"ztAPI": "https://ctrl.example.test:1280", "id": {"key": "pem:PRIVATE"}}'
    sdk = SimpleNamespace(enroll=lambda jwt: identity if jwt == 'eyJ.jwt' else None)
    jwt = tmp_path/'border-myrisk.jwt'; jwt.write_text('eyJ.jwt\n')
    home = tmp_path/'home'
    assert peering.enroll(jwt, home, sdk=sdk) == 0
    target = home/'n2n'/'ziti'/'border-myrisk.json'
    assert target.read_text() == identity
    assert target.stat().st_mode & 0o777 == 0o600 and target.parent.stat().st_mode & 0o777 == 0o700
    # A missing claw home or n2n directory is created private too: the registry refuses a readable n2n.
    assert all(path.stat().st_mode & 0o777 == 0o700 for path in (home, home/'n2n'))
    out = capsys.readouterr().out
    assert 'N2N_ZITI_IDENTITY=%s' % target in out and 'PRIVATE' not in out
    with pytest.raises(ValueError, match='already exists'):
        peering.enroll(jwt, home, sdk=sdk)
    assert target.read_text() == identity
    peering.status(home, sdk=sdk)
    out = capsys.readouterr().out
    assert 'border-myrisk' in out and 'mode 600' in out and 'ctrl.example.test' in out and 'PRIVATE' not in out


def test_enroll_does_not_spend_the_jwt_when_it_cannot_save_the_identity(tmp_path):
    from types import SimpleNamespace
    peering = _script('ziti-peering.py')
    spent = []
    sdk = SimpleNamespace(enroll=lambda jwt: spent.append(jwt) or '{}')
    jwt = tmp_path/'member1.jwt'; jwt.write_text('eyJ.jwt')
    home = tmp_path/'home'; (home/'n2n').mkdir(parents=True, mode=0o700)
    (home/'n2n'/'ziti').write_text('not a directory')
    with pytest.raises(OSError):
        peering.enroll(jwt, home, sdk=sdk)
    assert spent == []


@pytest.mark.parametrize('result', ['not json', Exception(-12, 'JWT not accepted by controller')])
def test_a_failed_enrollment_leaves_no_file(tmp_path, result):
    from types import SimpleNamespace
    peering = _script('ziti-peering.py')
    def enroll(jwt):
        if isinstance(result, Exception):
            raise result
        return result
    jwt = tmp_path/'member1.jwt'; jwt.write_text('eyJ.jwt')
    with pytest.raises(Exception):
        peering.enroll(jwt, tmp_path/'home', sdk=SimpleNamespace(enroll=enroll))
    assert not (tmp_path/'home'/'n2n'/'ziti'/'member1.json').exists()


def test_enroll_without_the_package_says_how_to_install(tmp_path, monkeypatch, capsys):
    peering = _script('ziti-peering.py')
    monkeypatch.setattr(peering, 'openziti', lambda: None)
    jwt = tmp_path/'member1.jwt'; jwt.write_text('eyJ.jwt')
    assert peering.enroll(jwt, tmp_path/'home') == 1
    assert 'requirements-ziti.txt' in capsys.readouterr().err
    assert not (tmp_path/'home'/'n2n'/'ziti'/'member1.json').exists()


def test_migrate_ziti_flags_write_the_service_and_identity_and_drop_the_port(tmp_path, material, capsys):
    migrate = _script('migrations/migrate-in2n-transport.py').migrate
    env = tmp_path/'.env'; env.write_text('N2N_IN2N_PORT=11790\nOTHER=kept\n'); env.chmod(0o600)
    identity = tmp_path/'border-myrisk.json'; identity.write_text('{}')
    kwargs = dict(cert=material['cert'], key=material['key'], ziti_service='myrisk-in2n', ziti_identity=str(identity))
    migrate(env, **kwargs)
    assert 'remove N2N_IN2N_PORT' in capsys.readouterr().out and 'N2N_IN2N_PORT=11790' in env.read_text()
    migrate(env, apply=True, **kwargs)
    text = env.read_text()
    assert 'N2N_IN2N_PORT' not in text and 'OTHER=kept' in text
    assert 'N2N_IN2N_ZITI_SERVICE=myrisk-in2n' in text and 'N2N_ZITI_IDENTITY=%s' % identity in text
    capsys.readouterr()
    migrate(env, apply=True, **kwargs)
    assert 'Already migrated' in capsys.readouterr().out


@pytest.mark.parametrize('change', [dict(cert=None, key=None), dict(ziti_service='bad name'),
                                    dict(ziti_identity='/nonexistent/identity.json')])
def test_migrate_ziti_flags_refuse_bad_input(tmp_path, material, change):
    migrate = _script('migrations/migrate-in2n-transport.py').migrate
    env = tmp_path/'.env'; env.write_text('N2N_IN2N_PORT=11790\n'); env.chmod(0o600)
    identity = tmp_path/'id.json'; identity.write_text('{}')
    kwargs = dict(cert=material['cert'], key=material['key'], ziti_service='myrisk-in2n', ziti_identity=str(identity))
    kwargs.update(change)
    with pytest.raises(ValueError):
        migrate(env, apply=True, **kwargs)
    assert env.read_text() == 'N2N_IN2N_PORT=11790\n'


def _claw(tmp_path, *args, env_lines=None, check=True):
    """Run a repository script as a claw whose home is tmp_path/home."""
    import os
    import subprocess
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    home = tmp_path/'home'; (home/'.openclaw').mkdir(parents=True, mode=0o700, exist_ok=True)
    home.chmod(0o700)
    if env_lines is not None:
        envf = home/'.openclaw'/'.env'; envf.write_text(''.join(line + '\n' for line in env_lines)); envf.chmod(0o600)
    env = {key: value for key, value in os.environ.items() if not key.startswith(('NETCLAW_', 'N2N_', 'BGP_', 'OPENCLAW_', 'HERMES_'))}
    env['HOME'] = str(home)
    command = [sys.executable, str(root/'scripts'/args[0]), *args[1:]] if args[0].endswith('.py') else [str(root/'scripts'/args[0]), *args[1:]]
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=120)
    if check:
        assert result.returncode == 0, result.stderr + result.stdout
    return result, home/'.openclaw'


def test_transport_init_on_a_member_prints_only_the_installation_id(tmp_path):
    import json
    first, _ = _claw(tmp_path, 'ngrok-control.py', 'init', env_lines=['N2N_ROLE=member'])
    again, _ = _claw(tmp_path, 'ngrok-control.py', 'init')
    assert json.loads(first.stdout) == json.loads(again.stdout)
    assert list(json.loads(first.stdout)) == ['installationId']


def test_transport_init_on_a_border_prints_the_registry_values(tmp_path, material):
    import json
    from bgp.federation.certs import key_fingerprint
    lines = ['N2N_ROLE=border', 'N2N_RISK_NAME=myrisk', 'N2N_ENABLED_STACKS=both',
             'NETCLAW_LOCAL_AS=65001', 'NETCLAW_ROUTER_ID=10.0.0.1']
    result, _ = _claw(tmp_path, 'ngrok-control.py', 'init', '--file', material['cert'], env_lines=lines)
    out = json.loads(result.stdout)
    assert out['in2n']['application_identity'] == 'myrisk/border'
    assert out['in2n']['application_trust'].startswith('-----BEGIN CERTIFICATE-----')
    assert out['en2n'] == {'application_identity': 'as65001-10.0.0.1',
                           'application_trust': key_fingerprint(open(material['cert']).read())}
    again, _ = _claw(tmp_path, 'ngrok-control.py', 'init', '--file', material['cert'])
    assert json.loads(again.stdout) == out


@pytest.mark.parametrize('missing', ['N2N_RISK_NAME', 'NETCLAW_LOCAL_AS'])
def test_transport_init_on_a_border_names_a_missing_setting(tmp_path, missing):
    lines = [line for line in ('N2N_ROLE=border', 'N2N_RISK_NAME=myrisk', 'NETCLAW_LOCAL_AS=65001',
                               'NETCLAW_ROUTER_ID=10.0.0.1') if not line.startswith(missing)]
    result, _ = _claw(tmp_path, 'ngrok-control.py', 'init', env_lines=lines, check=False)
    assert result.returncode != 0 and missing in result.stderr


def test_netclaw_env_set_replaces_every_line_with_that_name(tmp_path):
    result, openclaw = _claw(tmp_path, 'netclaw', 'env', 'set', 'N2N_ROLE=border',
                             'NETCLAW_BGP_PEERS=[{"as": 65007, "ip": "ziti://border-a-mesh"}]',
                             env_lines=['N2N_ROLE=standalone', 'OTHER=kept', 'N2N_ROLE=member'])
    text = (openclaw/'.env').read_text()
    assert text.count('N2N_ROLE') == 1 and 'N2N_ROLE=border' in text and 'OTHER=kept' in text
    assert (openclaw/'.env').stat().st_mode & 0o777 == 0o600
    write_env = _script('write-env.py')
    assert write_env.values(text)['NETCLAW_BGP_PEERS'] == '[{"as": 65007, "ip": "ziti://border-a-mesh"}]'


@pytest.mark.parametrize('args', [[], ['N2N_ROLE'], ['N2N_ROLE=border', '=x']])
def test_netclaw_env_set_refuses_a_bad_pair_and_writes_nothing(tmp_path, args):
    result, openclaw = _claw(tmp_path, 'netclaw', 'env', 'set', *args, env_lines=['N2N_ROLE=standalone'], check=False)
    assert result.returncode != 0
    assert (openclaw/'.env').read_text() == 'N2N_ROLE=standalone\n'


def test_netclaw_transport_runs_under_the_recorded_n2n_python(tmp_path):
    fake = tmp_path/'n2n-python'
    fake.write_text('#!/bin/sh\necho "n2n-python $*"\n'); fake.chmod(0o755)
    _, openclaw = _claw(tmp_path, 'netclaw', 'env', 'set', 'N2N_ENABLED=true', env_lines=[])
    (openclaw/'python-runtimes'/'records').mkdir(parents=True)
    (openclaw/'python-runtimes'/'records'/'n2n').write_text(str(fake) + '\n')
    result, _ = _claw(tmp_path, 'netclaw', 'peering', 'transport', 'init')
    assert result.stdout.startswith('n2n-python ') and result.stdout.rstrip().endswith('ngrok-control.py init')
