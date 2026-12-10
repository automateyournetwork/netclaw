"""Spec 209 T037 / FR-018: Splunk HEC and OTLP/HTTP forwarders against fake HTTPS servers,
multi-sink cursors feeding the prune floor, and the `audit_export_stalled` alarm."""
import datetime
import ipaddress
import json
import ssl
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from bgp.federation import audit_forwarders as af
from bgp.federation import identity_retention as ir
from bgp.federation import local_audit_delivery as lad
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import write_private
from test_identity_retention_209 import DAY, NOW2, events, idb, seqs, watermark  # noqa: F401 - fixture

TOKEN = 'fixture-hec-token-209'
HEADER = 'fixture-otlp-api-key-209'


def tls_material(directory):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost'),
                                                        x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
            .sign(key, hashes.SHA256()))
    directory.mkdir(mode=0o700, exist_ok=True)
    cert_path, key_path = directory / 'server.pem', directory / 'server.key'
    write_private(cert_path, cert.public_bytes(serialization.Encoding.PEM))
    write_private(key_path, key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                              serialization.NoEncryption()))
    return cert_path, key_path


class Fake:
    """A fake HTTPS collector. `mode` selects the behaviour of the next requests."""

    def __init__(self, cert_path, key_path):
        self.requests, self.mode, self.acked = [], 'ok', set()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                fake.requests.append((self.path, dict(self.headers), body))
                status, reply = fake.reply(self.path, body)
                data = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert_path, key_path)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.endpoint = f'https://127.0.0.1:{self.server.server_address[1]}'

    def reply(self, path, body):
        if self.mode == 'down':
            return 503, {'text': 'unavailable'}
        if path == '/services/collector/event':
            if self.mode == 'ack':
                return 200, {'text': 'Success', 'code': 0, 'ackId': 7}
            return 200, {'text': 'Success', 'code': 0}
        if path == '/services/collector/ack':
            return 200, {'acks': {str(a): self.mode == 'ack' for a in body['acks']}}
        if path.endswith('/v1/logs'):
            if self.mode == 'partial':
                return 200, {'partialSuccess': {'rejectedLogRecords': '1', 'errorMessage': 'rejected'}}
            return 200, {}
        return 404, {}

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def collector(tmp_path):
    cert, key = tls_material(tmp_path / 'tls')
    fake = Fake(cert, key)
    yield fake, cert
    fake.close()


def secret_file(tmp_path, name, value):
    path = tmp_path / 'secrets'
    path.mkdir(mode=0o700, exist_ok=True)
    write_private(path / name, (value + '\n').encode())
    return str(path / name)


def hec_sink(tmp_path, fake, ca, installation):
    return {'schemaVersion': 1, 'kind': 'splunk-hec', 'installation_id': installation, 'endpoint': fake.endpoint,
            'token_file': secret_file(tmp_path, 'hec-token', TOKEN), 'channel': str(uuid.uuid4()), 'ca_file': str(ca)}


def otlp_sink(tmp_path, fake, ca, installation):
    return {'schemaVersion': 1, 'kind': 'otlp-http', 'installation_id': installation, 'endpoint': fake.endpoint + '/otel',
            'ca_file': str(ca), 'header_name': 'X-Api-Key', 'header_file': secret_file(tmp_path, 'otlp-key', HEADER)}


def event(installation, seq=1):
    return {'event_id': f'{installation}.{seq}', 'installation_id': installation, 'seq': seq, 'at_ms': NOW2,
            'event': 'login', 'actor': 'subject', 'target': '', 'detail': ''}


def test_hec_posts_with_token_channel_and_waits_for_indexer_ack(tmp_path, collector):
    fake, ca = collector
    installation = str(uuid.uuid4())
    sink = hec_sink(tmp_path, fake, ca, installation)
    assert af.send(sink, event(installation)) is True
    path, headers, body = fake.requests[-1]
    assert path == '/services/collector/event'
    assert headers['Authorization'] == 'Splunk ' + TOKEN and headers['X-Splunk-Request-Channel'] == sink['channel']
    assert body['sourcetype'] == af.SOURCETYPE and body['event']['event_id'] == f'{installation}.1'
    assert body['time'] == NOW2 / 1000
    fake.mode = 'ack'
    assert af.send(sink, event(installation, 2)) is True
    assert [r[0] for r in fake.requests[-2:]] == ['/services/collector/event', '/services/collector/ack']
    fake.mode = 'ack-pending'

    def unacked(path, body):
        if path == '/services/collector/event':
            return 200, {'code': 0, 'ackId': 9}
        return 200, {'acks': {'9': False}}
    fake.reply = unacked
    with pytest.raises(ProtectedError, match='notification_unconfirmed'):
        af.send(sink, event(installation, 3))


def test_otlp_posts_log_records_and_rejects_partial_success(tmp_path, collector):
    fake, ca = collector
    installation = str(uuid.uuid4())
    sink = otlp_sink(tmp_path, fake, ca, installation)
    assert af.send(sink, event(installation)) is True
    path, headers, body = fake.requests[-1]
    assert path == '/otel/v1/logs' and headers['X-Api-Key'] == HEADER
    record = body['resourceLogs'][0]['scopeLogs'][0]['logRecords'][0]
    assert record['timeUnixNano'] == str(NOW2 * 1_000_000)
    assert json.loads(record['body']['stringValue'])['event_id'] == f'{installation}.1'
    fake.mode = 'partial'
    with pytest.raises(ProtectedError, match='notification_unconfirmed'):
        af.send(sink, event(installation))
    fake.mode = 'down'
    with pytest.raises(ProtectedError, match='notification_unconfirmed'):
        af.send(sink, event(installation))


def test_sink_configs_are_strict(tmp_path, collector):
    fake, ca = collector
    installation = str(uuid.uuid4())
    sink = hec_sink(tmp_path, fake, ca, installation)
    for bad in (dict(sink, endpoint=fake.endpoint.replace('https', 'http')), dict(sink, endpoint=fake.endpoint + '?q=1'),
                dict(sink, token=TOKEN), dict(sink, kind='syslog'), dict(sink, token_file='relative/token'),
                dict(sink, installation_id=str(uuid.uuid4()))):
        with pytest.raises(ProtectedError, match='invalid_notification_sink'):
            af.send(bad, event(installation))
    loose = tmp_path / 'loose-token'
    loose.write_text(TOKEN)
    loose.chmod(0o644)
    with pytest.raises(ProtectedError, match='unsafe_private_file'):
        af.send(dict(sink, token_file=str(loose)), event(installation))
    otlp = otlp_sink(tmp_path, fake, ca, installation)
    with pytest.raises(ProtectedError, match='invalid_notification_sink'):
        af.send(dict(otlp, header_name='Content-Type'), event(installation))
    with pytest.raises(ProtectedError, match='invalid_notification_sink'):
        af.sinks({'schemaVersion': 1, 'installation_id': installation, 'sinks': [sink, sink]})
    with pytest.raises(ProtectedError, match='invalid_notification_sink'):
        af.sinks({'schemaVersion': 1, 'installation_id': installation, 'sinks': [sink] * 5})
    assert TOKEN not in json.dumps(fake.requests)   # nothing was sent for a refused config


def configure(idb, tmp_path, fake, ca):  # noqa: F811
    hec = hec_sink(tmp_path, fake, ca, idb.installation_id)
    otlp = otlp_sink(tmp_path, fake, ca, idb.installation_id)
    strip = lambda s: {k: v for k, v in s.items() if k not in ('schemaVersion', 'installation_id')}
    write_private(idb.directory / 'identity-notifications.json', json.dumps(
        {'schemaVersion': 1, 'installation_id': idb.installation_id, 'sinks': [strip(hec), strip(otlp)]}).encode())
    return hec, otlp


def test_each_sink_keeps_its_cursor_and_the_lowest_holds_the_prune(idb, tmp_path, collector):  # noqa: F811
    fake, ca = collector
    hec, otlp = configure(idb, tmp_path, fake, ca)
    events(idb, [(NOW2 - 100 * DAY, 1, NOW2 - 100 * DAY)] * 4)
    keys = lad.current_sink(idb)
    assert keys == (lad.sink_key(hec), lad.sink_key(otlp))

    def otlp_down(path, body):
        if path.endswith('/v1/logs'):
            return 503, {}
        return Fake.reply(fake, path, body)
    fake.reply = otlp_down
    assert lad.forward_batch(idb) > 0          # HEC advanced even though OTLP is down
    with idb.locked() as db:
        cursors = dict(db.execute('SELECT sink, seq FROM identity_forward_cursor'))
    assert cursors[keys[0]] == seqs(idb)[-1] and keys[1] not in cursors
    watermark(idb, NOW2)
    assert ir.sweep_audit(idb, NOW2 - 90 * DAY, 100, watermark_ms=NOW2, current_sink=keys, now_ms=NOW2) == 0
    # The stalled sink raises the alarm once its oldest unsent event is over an hour old.
    with pytest.raises(ProtectedError, match='audit_export_stalled'):
        ir.export_health(idb.directory, tmp_path / 'no-gait', lad.oldest_unsent(idb, keys), NOW2)
    del fake.reply
    assert lad.forward_batch(idb) > 0
    assert ir.export_health(idb.directory, tmp_path / 'no-gait', lad.oldest_unsent(idb, keys), NOW2) == 0
    assert ir.sweep_audit(idb, NOW2 - 90 * DAY, 100, watermark_ms=NOW2, current_sink=keys, now_ms=NOW2) > 0
    # Removing a sink drops its cursor.
    write_private(idb.directory / 'identity-notifications.json', json.dumps(hec).encode())
    lad.forward_batch(idb)
    with idb.locked() as db:
        assert [r[0] for r in db.execute('SELECT sink FROM identity_forward_cursor')] == [keys[0]]


def test_an_overdue_gait_export_raises_the_alarm(idb, tmp_path, monkeypatch):  # noqa: F811
    from bgp.federation import gait, gait_segments
    monkeypatch.setattr(gait_segments, 'ROTATE_EVENTS', 2)
    d = tmp_path / 'gait'
    for i in range(3):
        gait.emit('test_event', actor='tester', subject=f's{i}', gait_dir=d)
    sealed = gait_segments.checkpoints(d)[0]['sealed_at']
    assert ir.export_health(idb.directory, d, None, sealed + 60_000) == 0
    with pytest.raises(ProtectedError, match='audit_export_stalled'):
        ir.export_health(idb.directory, d, None, sealed + af.EXPORT_STALL_MS + 1)
    # With export turned off, an unexported segment is expected, not stalled.
    write_private(idb.directory / 'retention.json', json.dumps(
        {'schemaVersion': 1, 'days': {'conversations': 90, 'memory': 90, 'audit': 90, 'knowledge': 90},
         'audit': {'export': 'none'}}).encode())
    assert ir.export_health(idb.directory, d, None, sealed + af.EXPORT_STALL_MS + 1) == 0


def test_group_sink_file_lists_hec_and_otlp_with_separate_cursors(tmp_path, collector):
    from bgp.federation.ha.identity_delivery import configured_sinks, forward_batch, oldest_unsent
    from test_ha_group_identity_202 import configured
    fake, ca = collector
    _, _, group, _, _, _ = configured()
    audience = group[0].authority.manifest.audience
    hec = {k: v for k, v in hec_sink(tmp_path, fake, ca, 'x').items() if k not in ('schemaVersion', 'installation_id')}
    otlp = {k: v for k, v in otlp_sink(tmp_path, fake, ca, 'x').items() if k not in ('schemaVersion', 'installation_id')}
    state = tmp_path / 'ha-state'
    state.mkdir(mode=0o700)
    path = state / 'group-identity-notifications.json'
    write_private(path, json.dumps({'schemaVersion': 1, **audience, 'sinks': [hec, otlp]}).encode())
    pairs = configured_sinks(group[0], json.loads(path.read_text()))
    assert [sink['kind'] for _, sink in pairs] == ['splunk-hec', 'otlp-http']
    assert all(sink['installation_id'] == audience['cluster_id'] for _, sink in pairs)
    assert oldest_unsent(group[0], path) is not None
    assert forward_batch(group[0], path) > 0
    assert oldest_unsent(group[0], path) is None
    sent = [r for r in fake.requests if r[0] in ('/services/collector/event', '/otel/v1/logs')]
    assert {r[0] for r in sent} == {'/services/collector/event', '/otel/v1/logs'}
    wrong = dict(audience, generation=str(audience['generation']) + '-stale')
    write_private(path, json.dumps({'schemaVersion': 1, **wrong, 'sinks': [hec]}).encode())
    with pytest.raises(ProtectedError, match='notification_audience_mismatch'):
        forward_batch(group[0], path)
