"""Identity audit forwarders: mTLS JSON, Splunk HEC and OTLP/HTTP (spec 209 T036, FR-018).

The notification sink file (``identity-notifications.json`` standalone,
``group-identity-notifications.json`` in HA) holds either one sink (the R16 format)
or ``{"schemaVersion": 1, "sinks": [...]}`` with up to ``MAX_SINKS`` sinks. Each sink
has ``kind``: ``mtls-json`` (default), ``splunk-hec`` or ``otlp-http``.

Each sink keeps its own cursor, keyed by its endpoint. The audit sweep never prunes an
identity event past the lowest cursor, so a sink that is down holds local audit until
it recovers, and ``audit_export_stalled`` is raised (see ``stalled``).

Secrets never sit in the sink file: the HEC token and any OTLP header value are read
from private files named by absolute path.
"""
from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from .protected_contract import ProtectedError, require

KINDS = ('mtls-json', 'splunk-hec', 'otlp-http')
MAX_SINKS = 4
STALL_MS = 3_600_000            # a sink whose oldest unsent event is older than this is stalled
EXPORT_STALL_MS = 86_400_000    # a sealed GAIT segment unexported for this long is stalled
TIMEOUT_S = 5
HEC_ACK_POLLS = 5
SOURCE = 'netclaw'
SOURCETYPE = 'netclaw:identity-audit'


def sinks(raw, *, audience_fields=('installation_id',)):
    """The sink list from a decoded sink file. `audience_fields` are copied from a multi-sink
    file's envelope into each sink (HA: cluster_id and generation)."""
    require(isinstance(raw, dict), 'invalid_notification_sink')
    if 'sinks' not in raw:
        return [raw]
    _fields(raw, ' '.join(('schemaVersion', 'sinks', *audience_fields)))
    require(raw['schemaVersion'] == 1 and isinstance(raw['sinks'], list) and 1 <= len(raw['sinks']) <= MAX_SINKS,
            'invalid_notification_sink')
    out = []
    for sink in raw['sinks']:
        require(isinstance(sink, dict) and not set(sink) & {'schemaVersion', *audience_fields}, 'invalid_notification_sink')
        out.append({'schemaVersion': 1, **{k: raw[k] for k in audience_fields}, **sink})
    endpoints = [sink.get('endpoint') for sink in out]
    require(len(set(endpoints)) == len(endpoints), 'invalid_notification_sink')
    return out


def _fields(config, required, optional=''):
    keys = set(config) if isinstance(config, dict) else None
    require(keys is not None and set(required.split()) <= keys <= set(required.split()) | set(optional.split()),
            'invalid_notification_sink')


def kind(config):
    value = config.get('kind', 'mtls-json')
    require(value in KINDS, 'invalid_notification_sink')
    return value


def _url(endpoint):
    url = urlsplit(endpoint) if isinstance(endpoint, str) else None
    require(url is not None and url.scheme == 'https' and url.hostname and not url.username and not url.password
            and not url.fragment and not url.query, 'invalid_notification_sink')
    return url


def _secret(path, limit=4096):
    from .protected_owner import private_file
    require(isinstance(path, str) and Path(path).is_absolute(), 'invalid_notification_sink')
    value = private_file(path, limit).decode('utf-8').strip()
    require(value and '\n' not in value and '\r' not in value, 'invalid_notification_sink')
    return value


def _context(config):
    import ssl
    from .protected_owner import private_file
    for field in ('ca_file', 'certificate_file', 'key_file'):
        if field in config:
            require(isinstance(config[field], str) and Path(config[field]).is_absolute(), 'invalid_notification_sink')
            private_file(config[field], 128 * 1024)
    require(('certificate_file' in config) == ('key_file' in config), 'invalid_notification_sink')
    context = ssl.create_default_context(cafile=config.get('ca_file'))
    if 'certificate_file' in config:
        context.load_cert_chain(config['certificate_file'], config['key_file'])
    return context


def _post(config, path, body, headers):
    import http.client
    url = _url(config['endpoint'])
    connection = http.client.HTTPSConnection(url.hostname, url.port or 443, context=_context(config), timeout=TIMEOUT_S)
    try:
        base = url.path.rstrip('/')
        connection.request('POST', base + path, body=body, headers={'Content-Type': 'application/json', **headers})
        response = connection.getresponse()
        return response.status, response.read(65537)
    finally:
        connection.close()


def _decode(data):
    require(len(data) <= 65536, 'notification_unconfirmed', 503)
    try:
        return json.loads(data or b'{}')
    except ValueError:
        raise ProtectedError('notification_unconfirmed', 503) from None


# ---- Splunk HEC -------------------------------------------------------------------------------

def validate_hec(config):
    _fields(config, 'schemaVersion kind installation_id endpoint token_file channel', 'ca_file index')
    require(config['schemaVersion'] == 1 and isinstance(config['channel'], str) and len(config['channel']) == 36,
            'invalid_notification_sink')
    if 'index' in config:
        require(isinstance(config['index'], str) and 0 < len(config['index']) <= 80, 'invalid_notification_sink')
    _url(config['endpoint'])


def send_hec(config, event):
    """POST one event to ``/services/collector/event``. When indexer acknowledgement is
    enabled (the response carries ``ackId``), the event counts only once acknowledged."""
    validate_hec(config)
    require(config['installation_id'] == event['installation_id'], 'invalid_notification_sink')
    token = _secret(config['token_file'])
    headers = {'Authorization': 'Splunk ' + token, 'X-Splunk-Request-Channel': config['channel']}
    body = {'time': event['at_ms'] / 1000, 'source': SOURCE, 'sourcetype': SOURCETYPE, 'event': event}
    if 'index' in config:
        body['index'] = config['index']
    status, data = _post(config, '/services/collector/event', json.dumps(body, sort_keys=True).encode(), headers)
    reply = _decode(data)
    require(status == 200 and reply.get('code') == 0, 'notification_unconfirmed', 503)
    ack = reply.get('ackId')
    if ack is None:
        return True
    for _ in range(HEC_ACK_POLLS):
        status, data = _post(config, '/services/collector/ack', json.dumps({'acks': [ack]}).encode(), headers)
        acks = _decode(data).get('acks', {}) if status == 200 else {}
        if acks.get(str(ack)) is True:
            return True
    raise ProtectedError('notification_unconfirmed', 503)


# ---- OTLP/HTTP --------------------------------------------------------------------------------

def validate_otlp(config):
    _fields(config, 'schemaVersion kind installation_id endpoint',
            'ca_file certificate_file key_file header_name header_file')
    require(config['schemaVersion'] == 1, 'invalid_notification_sink')
    require(('header_name' in config) == ('header_file' in config), 'invalid_notification_sink')
    if 'header_name' in config:
        name = config['header_name']
        require(isinstance(name, str) and name.replace('-', '').isalnum() and len(name) <= 64
                and name.lower() not in ('content-type', 'host', 'content-length'), 'invalid_notification_sink')
    _url(config['endpoint'])


def _attribute(key, value):
    return {'key': key, 'value': {'stringValue': str(value)}}


def otlp_body(event):
    record = {'timeUnixNano': str(int(event['at_ms']) * 1_000_000), 'severityText': 'INFO', 'severityNumber': 9,
              'body': {'stringValue': json.dumps(event, sort_keys=True, separators=(',', ':'))},
              'attributes': [_attribute('netclaw.event_id', event['event_id']),
                             _attribute('netclaw.event', event['event'])]}
    return {'resourceLogs': [{'resource': {'attributes': [_attribute('service.name', SOURCE),
                                                          _attribute('netclaw.installation_id', event['installation_id'])]},
                              'scopeLogs': [{'scope': {'name': 'netclaw.identity-audit'}, 'logRecords': [record]}]}]}


def send_otlp(config, event):
    """POST one log record to ``/v1/logs`` (OTLP/HTTP JSON). A partial-success rejection fails."""
    validate_otlp(config)
    require(config['installation_id'] == event['installation_id'], 'invalid_notification_sink')
    headers = {}
    if 'header_name' in config:
        headers[config['header_name']] = _secret(config['header_file'])
    status, data = _post(config, '/v1/logs', json.dumps(otlp_body(event), sort_keys=True).encode(), headers)
    require(status == 200, 'notification_unconfirmed', 503)
    rejected = (_decode(data).get('partialSuccess') or {}).get('rejectedLogRecords', 0)
    require(str(rejected) in ('0', ''), 'notification_unconfirmed', 503)
    return True


# ---- dispatch ---------------------------------------------------------------------------------

def send(config, event):
    """Deliver one event to one sink of any kind. True only when the sink confirmed it."""
    selected = kind(config)
    if selected == 'splunk-hec':
        return send_hec(config, event)
    if selected == 'otlp-http':
        return send_otlp(config, event)
    from .local_audit_delivery import send_notification
    return send_notification({k: v for k, v in config.items() if k != 'kind'}, event)


def stalled(oldest_unsent_ms, now_ms):
    """True when a sink's oldest unsent event has waited longer than ``STALL_MS``."""
    return oldest_unsent_ms is not None and now_ms - oldest_unsent_ms > STALL_MS
