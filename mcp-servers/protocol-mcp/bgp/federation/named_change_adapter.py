"""One conditional RESTCONF edit, with installation-owned endpoints and machine identities."""
import asyncio
from datetime import datetime, timezone
import hashlib
import http.client
import json
from pathlib import Path
import re
import ssl
import time
from urllib.parse import quote, urlencode

from . import protected_contract as c
from . import resource_catalog
from .protected_owner import private_file

TOOL = 'restconf-interface-description'
TEMPLATE = 'set-interface-description'
MEDIA = 'application/yang-data+json'
LEAF = 'ietf-interfaces:description'
SYS_ID = re.compile(r'[0-9a-f]{32}')
NETWORK_ERRORS = (OSError, http.client.HTTPException, ValueError, TypeError, KeyError)


def _strong(etag):
    c.require(isinstance(etag, str) and re.fullmatch(r'"[A-Za-z0-9._:~-]{1,96}"', etag),
              'strong_device_etag_required', 409)
    return etag


def _target(device, interface):
    c.require(isinstance(device, str) and
              re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}/device-[1-9][0-9]{0,15}', device),
              'invalid_description_device')
    c.require(isinstance(interface, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,79}', interface),
              'invalid_interface')


def _description(value):
    c.require(isinstance(value, str) and len(value) <= 128 and all(32 <= ord(ch) <= 126 for ch in value),
              'invalid_interface_description')


def validate_intent(intent):
    c.exact(intent, 'device interface before after etag')
    _target(intent['device'], intent['interface'])
    _description(intent['before'])
    _description(intent['after'])
    c.require(intent['after'] != intent['before'], 'description_unchanged')
    _strong(intent['etag'])
    return dict(intent)


def intent_sha256(intent):
    return c.sha256(['netclaw.restconf.description.v1', validate_intent(intent)])


def review_summary(intent):
    validate_intent(intent)
    return ('Set interface ' + json.dumps(intent['interface']) + ' description from ' +
            json.dumps(intent['before']) + ' to ' + json.dumps(intent['after']) + '.')


class _Endpoint:
    def __init__(self, config):
        c.exact(config, 'origin ca_file token_file')
        self.origin = resource_catalog._origin(config['origin'])
        ca, token = Path(config['ca_file']), Path(config['token_file'])
        c.require(all(path.is_absolute() and path == path.resolve() for path in (ca, token)),
                  'unsafe_change_credentials', 503)
        ca_bytes = private_file(ca, 65536)
        self.trust = hashlib.sha256(ca_bytes).hexdigest()
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        self.context.load_verify_locations(cadata=ca_bytes.decode('ascii'))
        self.context.minimum_version = ssl.TLSVersion.TLSv1_2
        key = private_file(token, 4096).decode('ascii').strip()
        c.require(key and all(33 <= ord(ch) <= 126 for ch in key), 'change_credential_unavailable', 503)
        self.authorization = 'Bearer ' + key

    def connection(self):
        return http.client.HTTPSConnection(self.origin.hostname, self.origin.port or 443,
                                           timeout=3, context=self.context)

    def get(self, path, media, limit):
        conn = self.connection()
        try:
            conn.request('GET', path, headers={'Authorization': self.authorization, 'Accept': media,
                                                'Cache-Control': 'no-cache, no-store'})
            res = conn.getresponse()
            c.require(res.status == 200 and res.headers.get_content_type() == media, 'change_read_unavailable', 503)
            return c.decode(res.read(limit + 1), limit), res.headers
        finally:
            conn.close()


def _table(endpoint, name, query, fields, max_rows):
    params = urlencode({'sysparm_query':query, 'sysparm_fields':fields, 'sysparm_limit': max_rows + 1,
                        'sysparm_display_value':'false', 'sysparm_exclude_reference_link':'true'})
    data, headers = endpoint.get('/api/now/table/' + name + '?' + params, 'application/json', 32768)
    rows = data.get('result')
    c.require(isinstance(rows, list) and len(rows) <= max_rows and
              headers.get('X-Total-Count') == str(len(rows)) and 'rel="next"' not in headers.get('Link',''),
              'change_table_incomplete', 403)
    return rows


def _sysid(value):
    c.require(isinstance(value, str) and SYS_ID.fullmatch(value), 'invalid_change_ci', 403)
    return value


def _date(value):
    return int(datetime.strptime(value, '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc).timestamp()) * 1000


def read_current_cr(state_dir, ref):
    """Read the current Implement record, exact affected CI set, window and active P1/P2 incidents."""
    try:
        c.exact(ref, 'mode number change_type ci_ids')
        c.require(ref['mode'] == 'production' and re.fullmatch(r'CHG[0-9]{1,18}', ref['number']) and
                  isinstance(ref['ci_ids'], list) and len(ref['ci_ids']) == 1, 'production_change_required', 403)
        ci = _sysid(ref['ci_ids'][0])
        ep = _Endpoint(c.decode(private_file(Path(state_dir)/'named-servicenow.json', 8192)))
        rows = _table(ep, 'change_request', 'number=' + ref['number'],
                      'sys_id,number,type,approval,state,start_date,end_date,cmdb_ci', 1)
        c.require(len(rows) == 1 and rows[0]['number'] == ref['number'], 'change_not_found', 403)
        row = rows[0]
        rid = _sysid(row['sys_id'])
        affected = _table(ep, 'task_ci', 'task=' + rid, 'task,ci_item', 16)
        c.require(all(r['task'] == rid for r in affected), 'unexpected_change_record', 403)
        cis = {_sysid(r['ci_item']) for r in affected}
        if row['cmdb_ci']:
            cis.add(_sysid(row['cmdb_ci']))
        c.require(cis == {ci}, 'change_ci_mismatch', 403)
        incidents = _table(ep, 'incident', 'active=true^priorityIN1,2^cmdb_ci=' + ci, 'sys_id', 0)
        c.require(not incidents, 'change_incident_conflict', 403)
        return {'mode':'production', 'number':row['number'], 'change_type':row['type'], 'ci_ids':[ci],
                'approval':row['approval'], 'state':row['state'], 'from_ms':_date(row['start_date']),
                'until_ms':_date(row['end_date'])}
    except c.ProtectedError:
        raise
    except NETWORK_ERRORS:
        raise c.ProtectedError('change_read_unavailable', 503) from None


def _device(state, member, intent):
    installed = c.decode(private_file(state/'named-restconf.json', 65536))
    c.exact(installed, 'devices')
    c.require(isinstance(installed['devices'], dict) and len(installed['devices']) <= 128,
              'invalid_device_registry', 503)
    cfg = installed['devices'].get(intent['device'])
    c.require(cfg, 'unregistered_change_device', 403)
    c.exact(cfg, 'endpoint member ci_id inventory_instance inventory_origin device interfaces')
    c.require(cfg['member'] == member and isinstance(cfg['interfaces'], list) and len(cfg['interfaces']) <= 128
              and intent['interface'] in cfg['interfaces'] and type(cfg['device']) is int and
              intent['device'] == cfg['inventory_instance'] + '/device-' + str(cfg['device']),
              'unregistered_change_target', 403)
    _sysid(cfg['ci_id'])
    return cfg, _Endpoint(cfg['endpoint'])


def _path(intent):
    return '/restconf/data/ietf-interfaces:interfaces/interface=' + quote(intent['interface'], safe='') + '/description'


def _read_leaf(endpoint, intent):
    leaf, headers = endpoint.get(_path(intent), MEDIA, 2048)
    c.exact(leaf, LEAF)
    c.require(isinstance(leaf[LEAF], str), 'invalid_description_observation', 409)
    return leaf[LEAF], _strong(headers.get('ETag'))


def _artifacts(cfg, endpoint, intent, observed, etag):
    c.require((observed, etag) == (intent['before'], intent['etag']), 'description_baseline_changed', 409)
    binding = [intent['device'], cfg['ci_id'], cfg['member'], cfg['inventory_origin'], cfg['endpoint']['origin'],
               endpoint.trust, intent['interface']]
    return {'baseline_sha256':c.sha256(['netclaw.restconf.baseline.v1',binding,observed,etag]),
            'rollback_sha256':c.sha256(['netclaw.restconf.rollback.v1',binding,intent['after'],observed,etag])}


def _baseline(cfg, endpoint, intent):
    return _artifacts(cfg, endpoint, intent, *_read_leaf(endpoint, intent))


def capture_description(state_dir, member, device, interface, after):
    """Read the actual old value and strong ETag for private catalog publication."""
    _target(device, interface)
    _description(after)
    proposed = {'device':device,'interface':interface,'after':after}
    try:
        cfg, endpoint = _device(Path(state_dir), member, proposed)
        before, etag = _read_leaf(endpoint, proposed)
        actual = validate_intent(dict(proposed,before=before,etag=etag))
        return {'description_change':actual, 'parameters_sha256':intent_sha256(actual),
                **_artifacts(cfg, endpoint, actual, before, etag)}
    except c.ProtectedError:
        raise
    except NETWORK_ERRORS:
        raise c.ProtectedError('change_read_unavailable', 503) from None


def capture_artifacts(state_dir, member, intent):
    """Trusted preparation before publishing a template. Only GET is used."""
    validate_intent(intent)
    try:
        cfg, endpoint = _device(Path(state_dir), member, intent)
        return _baseline(cfg, endpoint, intent)
    except c.ProtectedError:
        raise
    except NETWORK_ERRORS:
        raise c.ProtectedError('change_read_unavailable', 503) from None


class MemberChange:
    def __init__(self, state_dir, frozen_plan, intent_sha256):
        from .named_reviews import frozen
        self.state = Path(state_dir)
        self.plan = frozen(frozen_plan)
        c.require(self.plan['tool'] == TOOL and self.plan['command_template'] == TEMPLATE,
                  'unavailable_change_adapter', 403)
        self.intent = self.plan['description_change']
        c.require(c.sha256(['netclaw.restconf.description.v1', self.intent]) == intent_sha256,
                  'change_intent_mismatch', 403)
        self.used = False

    def _installed(self):
        cfg, endpoint = _device(self.state, self.plan['member'], self.intent)
        c.require(self.plan['change_ref']['ci_ids'] == [cfg['ci_id']], 'change_ci_mismatch', 403)
        return cfg, endpoint

    def _current_resources(self):
        try:
            cfg, _ = self._installed()
            lookup = {'inventory_origin':cfg['inventory_origin'], 'inventory_instance':cfg['inventory_instance'],
                      'devices':[cfg['device']], 'member':cfg['member'], 'tool':TOOL, 'description_change':self.intent}
            resources, revision = resource_catalog.resolve_devices(self.state, lookup)
            c.require(resources == self.plan['resources'] and revision == self.plan['inventory_revision'],
                      'change_inventory_moved', 403)
            return resources
        except c.ProtectedError:
            raise
        except NETWORK_ERRORS:
            raise c.ProtectedError('change_inventory_unavailable', 503) from None

    @property
    def resources(self):
        return self._current_resources()

    def observe(self):
        cfg, endpoint = self._installed()
        return _baseline(cfg, endpoint, self.intent)

    def _ready(self):
        self._current_resources()
        cfg, endpoint = self._installed()
        ref = self.plan['change_ref']
        cr = read_current_cr(self.state, ref)
        now = int(time.time()*1000)
        deadline = min(cr['until_ms'], self.plan['expires_ms'])
        c.require(cr['approval'] == 'approved' and cr['state'] in ('implement','-1')
                  and cr['change_type'] == ref['change_type'] and cr['from_ms'] <= now < deadline,
                  'named_change_unapproved', 403)
        evidence = _baseline(cfg, endpoint, self.intent)
        c.require(all(self.plan[k] == evidence[k] for k in evidence), 'named_change_artifact_changed', 403)
        conn = endpoint.connection()
        try:
            conn.connect()
        except BaseException:
            conn.close()
            raise
        # Never reconnect implicitly after admitting this socket.
        conn.auto_open = False
        return endpoint, conn, evidence, deadline

    async def execute(self, before_send):
        c.require(not self.used, 'change_adapter_spent', 409)
        self.used = True
        path, body = _path(self.intent), c.encode({LEAF:self.intent['after']})
        try:
            ep, conn, evidence, deadline = await asyncio.to_thread(self._ready)
        except c.ProtectedError:
            raise
        except NETWORK_ERRORS:
            raise c.ProtectedError('change_read_unavailable', 503) from None
        def receipt(outcome, detail):
            return {'outcome':outcome, 'evidence_sha256':c.sha256(['netclaw.restconf.result.v1',
                    self.plan['operation_id'],self.plan['parameters_sha256'],evidence,outcome,detail])}
        try:
            headers = {'Content-Type':MEDIA, 'Accept':MEDIA, 'If-Match':self.intent['etag'],
                       'Authorization':ep.authorization}
            await before_send(evidence)
            c.require(int(time.time()*1000) < deadline, 'named_change_expired', 403)
            try:
                conn.request('PUT', path, body=body, headers=headers)
                response = await asyncio.to_thread(conn.getresponse)
                if response.status == 412:
                    return receipt('verified_failure', 'etag_precondition_failed')
                if response.status != 204:
                    return receipt('unknown', 'unexpected_put_status')
                value, tag = await asyncio.to_thread(_read_leaf, ep, self.intent)
                if value != self.intent['after'] or tag == self.intent['etag']:
                    return receipt('unknown', 'readback_unconfirmed')
                return receipt('verified_success', c.sha256([value,tag]))
            except NETWORK_ERRORS:
                # A lost PUT response, verification error or ambiguous readback
                # retains the original. Recovery may query status; no retry/undo.
                return receipt('unknown', 'unconfirmed_handoff')
        finally:
            conn.close()
