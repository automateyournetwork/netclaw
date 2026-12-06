"""Exercise authoritative HTTPS resolution and local/quorum catalog revision checks."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import ssl
import threading
import uuid

import pytest
from labs.ha.etcd_lab import certificate, private
from bgp.federation import resource_catalog
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_ha_group_identity_202 import cluster, OWNER, ENGINEER


@contextmanager
def inventory(directory):
    ca_key, ca = certificate(directory, 'root')
    certificate(directory, 'loopback', issuer_key=ca_key, issuer=ca, names=['127.0.0.1'])
    token = uuid.uuid4().hex
    private(directory / 'netbox-token', token.encode())
    rows = {
        i: {'id': i, 'site': {'id': 2}, 'role': {'id': 3}, 'tags': [], 'last_updated': '2026-12-03T12:00:00Z'}
        for i in (1, 2)
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            assert self.headers['Authorization'] == 'Token ' + token
            device = int(self.path.split('/')[4])
            assert self.path == f'/api/dcim/devices/{device}/?fields=id,site,role,tags,last_updated'
            response = rows.get(device)
            self.send_response(200 if response else 503)
            self.end_headers()
            self.wfile.write(json.dumps(response).encode())

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory / 'loopback.crt', directory / 'loopback.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f'https://127.0.0.1:{server.server_port}'
    private(
        directory / 'resource-netbox.json',
        {
            'origin': origin,
            'instance': 'warehouse',
            'ca_file': str(directory / 'root.crt'),
            'token_file': str(directory / 'netbox-token'),
            'groups': {'rack-9': [1]},
        },
    )
    try:
        yield origin, rows
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('ha', [False, True])
def test_catalog_movement_freshness_and_scoped_publication(tmp_path, ha):
    tmp_path.chmod(0o700)
    if ha:
        a = cluster()[2][0]
        a.state_dir = tmp_path
        now = a.now()
    else:
        owner = OwnerAuthority(tmp_path / 'border', str(uuid.uuid4()))
        a = owner.local
        now = owner.now()
    a.bootstrap('admin', 'Admin', OWNER)
    directory = tmp_path if ha else owner.directory
    root = a.authenticate('admin', OWNER)['cookie']
    user = a.administer(root, 'add', name='engineer', display='Engineer', password=ENGINEER)
    cookie = a.authenticate('engineer', ENGINEER)['cookie']
    a.resource_policy(root, {'action': 'seed', 'revision': 0})
    rule = {
        'subject': {'account': user['subject']},
        'role': 'Engineer',
        'actions': ['prepare'],
        'scope': {'site': ['warehouse/site-2'], 'other': '*'},
        'effect': 'allow',
        'from_ms': 0,
        'until_ms': now + 300000,
    }
    a.resource_policy(root, {'action': 'replace', 'revision': 1, 'bindings': [rule]})
    with inventory(directory) as (origin, rows):
        template = {
            'member': 'risk-1',
            'tool': 'fixture-tool',
            'command_template': 'change-1',
            'parameters_sha256': '1' * 64,
            'baseline_sha256': '2' * 64,
            'rollback_sha256': '3' * 64,
            'inventory_instance': 'warehouse',
            'devices': [1, 2],
            'inventory_origin': origin,
            'expires_ms': now + 300000,
            'change_ref': {
                'mode': 'production',
                'number': 'CHG100',
                'change_type': 'normal',
                'ci_ids': ['ci-1', 'ci-2'],
            },
        }
        assert a.publish_catalog(root, 'plan-a', template, 0) == {'revision': 1}
        with pytest.raises(ProtectedError, match='catalog_revision_changed'):
            a.publish_catalog(root, 'plan-a', template, 0)
        with pytest.raises(ProtectedError, match='policy_manager_required'):
            a.publish_catalog(cookie, 'plan-a', None, 1)
        plan = a.catalog_plan(cookie, 'plan-a', 'nonce-a')
        assert plan['operation_id'] == resource_catalog.operation_id(user['subject'], 'plan-a', 'nonce-a')
        assert plan['resources'][0]['device_group'] == ['warehouse/group-rack-9']
        assert plan['resources'][1]['device_group'] == []
        assert resource_catalog.matches_current({'plans': {'plan-a': template}, 'revision': 1}, 'plan-a', plan)
        rows[1]['tags'] = [{'id': 4}]
        changed = a.catalog_plan(cookie, 'plan-a', 'nonce-a')
        assert (
            changed['inventory_revision'] != plan['inventory_revision']
            and changed['operation_id'] == plan['operation_id']
        )
        rows[2]['site']['id'] = 9
        with pytest.raises(ProtectedError, match='unknown_plan'):
            a.catalog_plan(cookie, 'plan-a', 'nonce-a')
        del rows[2]
        with pytest.raises(ProtectedError, match='inventory_unavailable'):
            a.catalog_plan(cookie, 'plan-a', 'nonce-a')
        a.publish_catalog(root, 'plan-a', dict(template, inventory_origin=origin + '0'), 1)
        with pytest.raises(ProtectedError):
            a.catalog_plan(cookie, 'plan-a', 'nonce-a')
        a.publish_catalog(root, 'plan-a', None, 2)
        with pytest.raises(ProtectedError, match='unknown_plan'):
            a.catalog_plan(cookie, 'plan-a', 'nonce-a')
