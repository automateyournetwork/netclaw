"""Authenticated wire-level NetBox and Cisco ISE schema fixtures with disposable TLS credentials."""
import base64
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import secrets
import ssl
import threading
import time
from types import SimpleNamespace
import uuid
from xml.etree import ElementTree as ET

import pytest

from bgp.federation import protected_contract as c, team_knowledge_facts as facts
from bgp.federation.protected_owner import write_private
from labs.ha.etcd_lab import certificate


@contextmanager
def ise_environment(directory, state_dir):
    directory.mkdir(exist_ok=True, mode=0o700)
    state_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    cak, ca = certificate(directory, 'facts-ca')
    certificate(directory, 'facts-https', issuer_key=cak, issuer=ca, names=['127.0.0.1'])
    password, nb = secrets.token_hex(24), secrets.token_hex(24)
    user = 'monitoring-reader'
    policy_id = str(uuid.uuid4())
    mac = '02:00:00:00:00:37'
    condition = {'conditionType': 'ConditionAttributes', 'isNegate': False, 'dictionaryName': 'Network Access',
                 'attributeName': 'EapAuthentication', 'operator': 'equals', 'attributeValue': 'EAP-TLS'}
    policy = {'id': policy_id, 'name': 'Campus EAP', 'state': 'enabled', 'condition': condition}
    state = {'site': 2, 'version': '3.3.0.430', 'policy': policy, 'reason': '12514 EAP-TLS failed SSL/TLS handshake',
             'age': 1, 'nas': 'campus-sw-1', 'status': 200, 'counts': Counter(), 'mac': mac}
    netbox_route = '/api/dcim/devices/1/?fields=id,site,role,tags,last_updated'
    policy_route = '/api/v1/policy/network-access/policy-set/' + policy_id
    auth_route = f'/admin/API/mnt/AuthStatus/MACAddress/{mac}/{facts.WINDOW}/1/All'

    class Source(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            headers = self.headers
            if self.path == netbox_route:
                tag, auth = 'inventory', 'Token ' + nb
                result = {'id': 1, 'site': {'id': state['site']}, 'role': {'id': 3}, 'tags': [],
                          'last_updated': '2026-12-04T18:00:00Z'}
            elif self.path == '/admin/API/mnt/Version':
                tag, auth = 'version', 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()
                result = ET.Element('product', name='Cisco Identity Services Engine')
                ET.SubElement(result, 'version').text = state['version']
                ET.SubElement(result, 'type_of_node').text = '1'
            elif self.path == policy_route:
                tag, auth = 'policy', 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()
                result = {'version': '1.0.0', 'response': state['policy']}
            elif self.path == auth_route:
                tag, auth = 'event', 'Basic ' + base64.b64encode(f'{user}:{password}'.encode()).decode()
                result = ET.Element('authStatusOutputList')
                item = ET.SubElement(ET.SubElement(result, 'authStatusList', macAddress=mac), 'authStatusElements')
                stamp = datetime.now(timezone.utc) - timedelta(seconds=state['age'])
                for key, value in {'acs_timestamp': stamp.isoformat(), 'calling_station_id': state['mac'],
                                   'network_device_name': state['nas'], 'failed': 'true', 'passed': 'false',
                                   'access_service': 'Campus EAP', 'failure_reason': state['reason']}.items():
                    ET.SubElement(item, key).text = value
            else:
                tag, auth, result = 'unexpected', '', {}
            state['counts'][tag] += 1
            if headers.get('Authorization') != auth or not auth:
                self.send_error(403)
                return
            if tag != 'inventory' and headers.get('Cache-Control') != 'no-cache, no-store':
                self.send_error(412)
                return
            data = json.dumps(result).encode() if isinstance(result, dict) else ET.tostring(result)
            self.send_response(state['status'])
            self.send_header('Content-Type', 'application/json' if isinstance(result, dict) else 'application/xml')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def mutation(self):
            state['counts']['mutation'] += 1
            self.send_error(405)

        do_POST = do_PUT = do_PATCH = do_DELETE = mutation

    server = ThreadingHTTPServer(('127.0.0.1', 0), Source)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / 'facts-https.crt', directory / 'facts-https.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        origin = f'https://127.0.0.1:{server.server_port}'
        ca_file = str(directory / 'facts-ca.crt')
        write_private(directory / 'ise-read.json', {'username': user, 'password': password})
        write_private(directory / 'netbox-read', nb.encode())
        write_private(state_dir / 'resource-netbox.json', {'origin': origin, 'instance': 'campus',
                      'ca_file': ca_file, 'token_file': str(directory / 'netbox-read'), 'groups': {}})
        profile = {'inventory_origin': origin, 'inventory_instance': 'campus', 'device': 1, 'member': 'ise-monitor',
                   'classification': {'site': ['campus/site-2'], 'device_role': ['campus/role-3'], 'tag': [],
                                      'device_group': []}, 'origin': origin, 'ca_file': ca_file,
                   'credential_file': str(directory / 'ise-read.json'), 'policy_id': policy_id,
                   'condition_sha256': c.sha256(condition), 'mac': mac, 'network_device': 'campus-sw-1',
                   'failure_code': '12514'}
        write_private(state_dir / facts.PROFILE_FILE, {'schema': 1, 'profiles': {'ise-auth-case': profile}})
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_exact_authorized_reads_and_changes(tmp_path):
    service = SimpleNamespace(named_state_dir=tmp_path / 'border', identity={'installation_id': str(uuid.uuid4())},
                              now=lambda: int(time.time() * 1000))
    with ise_environment(tmp_path / 'https', service.named_state_dir) as state:
        self_scope = lambda rows: rows[0]['device'] == ['campus/device-1'] and rows[0]['site'] == ['campus/site-2']
        run = lambda: facts.resolve(service, 'ise-auth-case', self_scope)
        assert facts.resolve(service, '', None) == ([], '', False)
        with pytest.raises(c.ProtectedError):
            facts.resolve(service, 'ise-auth-case', lambda rows: False)
        assert not state['counts']
        classified = facts.classify_version(service, 'ise-auth-case')[0]
        assert state['counts'] == {'inventory': 1}
        rows, fingerprint, matched = run()
        assert rows == classified and matched
        assert state['counts'] == {'inventory': 3, 'policy': 1, 'version': 1, 'event': 1}
        assert run() == (rows, fingerprint, True)
        # A second installation may mount the same credentials and trust anchors at different paths.
        registry_path = service.named_state_dir / facts.PROFILE_FILE
        registry = c.decode(registry_path.read_bytes())
        profile = registry['profiles']['ise-auth-case']
        original_ca = profile['ca_file']
        mirrored = tmp_path / 'standby-config'
        mirrored.mkdir(mode=0o700)
        for key in ('ca_file', 'credential_file'):
            destination = mirrored / key
            write_private(destination, Path(profile[key]).read_bytes())
            profile[key] = str(destination)
        write_private(registry_path, registry)
        assert run() == (rows, fingerprint, True)
        # Keeping the original endpoint reachable while expanding trust must invalidate its baseline.
        certificate(mirrored, 'additional-root')
        write_private(mirrored / 'ca_file', Path(original_ca).read_bytes() + (mirrored / 'additional-root.crt').read_bytes())
        assert run()[1] != fingerprint
        write_private(mirrored / 'ca_file', Path(original_ca).read_bytes())
        for key, alternative in (('reason', '11004 Other failure'), ('age', 3600), ('age', -30),
                                 ('nas', 'unrelated-device'), ('mac', '02:00:00:00:00:38')):
            previous, state[key] = state[key], alternative
            assert run() == (rows, fingerprint, False)
            state[key] = previous
        state['policy']['state'] = 'disabled'
        _, changed, matched = run()
        assert not matched and changed != fingerprint
        state['policy']['state'] = 'enabled'
        state['policy']['condition']['attributeValue'] = 'Other'
        assert run()[2] is False
        state['policy']['condition']['attributeValue'] = 'EAP-TLS'
        state['version'] = '3.4.0.111'
        assert run()[1] != fingerprint
        state['site'] = 8
        before = state['counts']['version']
        with pytest.raises(c.ProtectedError):
            run()
        assert state['counts']['version'] == before
        state['site'] = 2
        checks = []
        def withdraw(rows):
            checks.append(rows)
            return len(checks) < 3
        before = state['counts'].copy()
        with pytest.raises(c.ProtectedError):
            facts.resolve(service, 'ise-auth-case', withdraw)
        # Spec 209 FR-023: the three ISE reads are one member-side observation, so a withdrawal
        # is caught before and after it, never between its reads.
        assert state['counts'] - before == {'inventory': 1, 'version': 1, 'policy': 1, 'event': 1}
        state['status'] = 503
        with pytest.raises(c.ProtectedError):
            run()
        assert state['counts']['mutation'] == state['counts']['unexpected'] == 0


def test_multiple_inventory_targets_have_individual_diagnostic_grants(tmp_path):
    from test_resource_catalog_206 import inventory
    tmp_path.chmod(0o700)
    service = SimpleNamespace(named_state_dir=tmp_path, identity={'installation_id': str(uuid.uuid4())})
    with inventory(tmp_path) as (origin, devices):
        def target(i):
            return {'device': i, 'classification': {'site': ['warehouse/site-2'], 'device_role': ['warehouse/role-3'],
                    'tag': [], 'device_group': ['warehouse/group-rack-9'] if i == 1 else []}}
        profile = {'kind': 'netbox-inventory', 'inventory_origin': origin, 'inventory_instance': 'warehouse',
                   'member': 'inventory-reader', 'targets': [target(1), target(2)]}
        write_private(tmp_path / facts.PROFILE_FILE, {'schema': 1, 'profiles': {'rack-pair': profile}})
        checks = []
        def permit(rows):
            checks.append([r['device'][0] for r in rows])
            return all(row['integration'] == ['netbox'] and row['tool'] == ['netbox-device-summary'] for row in rows)
        def verify():
            return facts.resolve(service, 'rack-pair', permit, include_inventory=True)
        initial, baseline, matched, revision = verify()
        assert matched and checks == [['warehouse/device-1', 'warehouse/device-2']] * 6
        assert facts.classify_version(service, 'rack-pair') == (initial, revision)
        with pytest.raises(c.ProtectedError):
            facts.resolve(service, 'rack-pair', lambda rows: all(r['device'] == ['warehouse/device-1'] for r in rows))
        rounds = []
        def moving(rows):
            rounds.append(rows)
            if len(rounds) == 3:
                devices[1]['site'] = {'id': 19}
            return True
        with pytest.raises(c.ProtectedError):
            facts.resolve(service, 'rack-pair', moving)
        devices[1]['site'] = {'id': 2}
        devices[2]['last_updated'] = '2026-12-04T23:00:00Z'
        rows, revised, still_matches, changed = verify()
        assert rows == initial and still_matches and changed != revision and revised != baseline
        devices[1]['site'] = {'id': 19}
        assert verify()[2] is False
        assert facts.classify_version(service, '') == ([], '')
