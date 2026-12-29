"""Real HTTPS exchanges on disposable loopback NetBox, ServiceNow and RESTCONF fixtures."""
import asyncio
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import ssl
import threading
import time
from urllib.parse import urlsplit, parse_qs
import uuid

import pytest

from labs.ha.etcd_lab import certificate, private
from bgp.federation import named_change_adapter as adapter, named_change, resource_catalog
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_resource_catalog_206 import inventory
from test_named_reviews_206 import flush, decide
from test_ha_group_identity_202 import OWNER, ENGINEER
from attestors_209 import second_manager

CI = 'a' * 32
CR = 'b' * 32
REF = {'mode':'production','number':'CHG1234','change_type':'normal','ci_ids':[CI]}
DEVICE, IFACE = 'warehouse/device-1', 'GigabitEthernet0/1'
LEAF_PATH = '/restconf/data/ietf-interfaces:interfaces/interface=GigabitEthernet0%2F1/description'


@contextmanager
def fixture_device(directory):
    ca_key, ca = certificate(directory, 'change-root')
    certificate(directory, 'change-loopback', issuer_key=ca_key, issuer=ca, names=['127.0.0.1'])
    state = {'value':'original', 'tag':'"v1"', 'mode':'ok', 'puts':[], 'events':[], 'cr_state':'-1',
             'incidents':[], 'ci':CI, 'device_token':uuid.uuid4().hex, 'itsm_token':uuid.uuid4().hex,
             'get_count':0, 'ca_file':directory/'change-root.crt'}
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, media='application/json', data=None, headers=None):
            self.send_response(status)
            self.send_header('Content-Type', media)
            for name, value in (headers or {}).items():
                self.send_header(name, value)
            self.end_headers()
            if data is not None:
                self.wfile.write(json.dumps(data).encode())

        def authenticated(self, token):
            if self.headers.get('Authorization') == 'Bearer ' + token:
                return True
            self.respond(401)
            return False

        def do_GET(self):
            uri = urlsplit(self.path)
            if uri.path.startswith('/api/now/table/'):
                if not self.authenticated(state['itsm_token']):
                    return
                table = uri.path.split('/')[-1]
                query = parse_qs(uri.query)
                assert query['sysparm_display_value'] == ['false']
                assert query['sysparm_exclude_reference_link'] == ['true']
                state['events'].append(table)
                if table == 'change_request':
                    assert query['sysparm_query'] == ['number=CHG1234']
                    rows = [{'sys_id':CR, 'number':REF['number'], 'type':'normal', 'approval':'approved',
                             'state':state['cr_state'], 'start_date':'2020-01-01 00:00:00',
                             'end_date':'2090-01-01 00:00:00', 'cmdb_ci':state['ci']}]
                elif table == 'task_ci':
                    assert query['sysparm_query'] == ['task=' + CR]
                    rows = [{'task':CR, 'ci_item':state['ci']}]
                elif table == 'incident':
                    assert query['sysparm_query'] == ['active=true^priorityIN1,2^cmdb_ci=' + CI]
                    rows = state['incidents']
                else:
                    return self.respond(404)
                return self.respond(200, data={'result':rows}, headers={'X-Total-Count':str(len(rows))})
            if uri.path != LEAF_PATH:
                return self.respond(404)
            if not self.authenticated(state['device_token']):
                return
            state['get_count'] += 1
            self.respond(200, adapter.MEDIA, {adapter.LEAF:state['value']}, {'ETag':state['tag']})

        def do_PUT(self):
            if self.path != LEAF_PATH or not self.authenticated(state['device_token']):
                return
            assert self.headers['Content-Type'] == adapter.MEDIA
            body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            assert set(body) == {adapter.LEAF}
            tag = self.headers['If-Match']
            assert tag and '*' not in tag
            state['puts'].append((tag,body[adapter.LEAF]))
            if tag != state['tag']:
                return self.respond(412)
            state['value'] = body[adapter.LEAF]
            state['tag'] = '"' + uuid.uuid4().hex + '"'
            if state['mode'] == 'lost':
                self.connection.shutdown(socket.SHUT_RDWR)
                return
            if state['mode'] == 'mismatch':
                state['value'] = 'unexpected'
            self.respond(204)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(directory/'change-loopback.crt', directory/'change-loopback.key')
    server.socket = context.wrap_socket(server.socket, server_side=True)
    thread = threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        yield 'https://127.0.0.1:'+str(server.server_port), state
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def install_endpoints(directory, origin, ca_file, device_token, itsm_token, inventory_origin, member):
    private(directory/'device-token', device_token.encode())
    private(directory/'itsm-token', itsm_token.encode())
    ep = {'origin':origin, 'ca_file':str(ca_file), 'token_file':str(directory/'device-token')}
    private(directory/'named-restconf.json',{'devices':{DEVICE:{'endpoint':ep, 'member':member, 'ci_id':CI,
            'inventory_instance':'warehouse','inventory_origin':inventory_origin, 'device':1,'interfaces':[IFACE]}}})
    private(directory/'named-servicenow.json',dict(ep, token_file=str(directory/'itsm-token')))


def border_servicenow_only(border_dir, member_dir):
    """Spec 209 FR-023: the member keeps the ServiceNow token; the Border keeps only the origin."""
    member_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path in border_dir.glob('*.json'):
        private(member_dir/path.name, path.read_bytes())
    cfg = json.loads((border_dir/'named-servicenow.json').read_text())
    private(member_dir/'itsm-token', (border_dir/'itsm-token').read_bytes())
    (border_dir/'itsm-token').unlink()
    (member_dir/'named-servicenow.json').unlink()
    private(member_dir/'named-servicenow.json', dict(cfg, token_file=str(member_dir/'itsm-token')))
    (border_dir/'named-servicenow.json').unlink()
    private(border_dir/'named-servicenow.json', {'origin': cfg['origin']})
    return member_dir


@pytest.fixture
def devices(tmp_path):
    owner = OwnerAuthority(tmp_path/'border', str(uuid.uuid4()))
    directory = owner.directory
    directory.mkdir(mode=0o700,exist_ok=True)
    with inventory(directory) as (netbox, rows), fixture_device(directory) as (origin, state):
        install_endpoints(directory,origin,state['ca_file'],state['device_token'],state['itsm_token'],netbox,'risk')
        def template(after):
            captured = adapter.capture_description(directory,'risk',DEVICE,IFACE,after)
            return {**captured,'member':'risk','tool':adapter.TOOL,'command_template':adapter.TEMPLATE,
                    'inventory_instance':'warehouse','inventory_origin':netbox,'devices':[1],
                    'change_ref':REF,'expires_ms':int(time.time()*1000)+300000}
        yield owner, state, rows, template


def test_real_read_approval_conditional_put_verify_and_independent_reversal(devices,tmp_path):
    owner, state, _, template = devices
    local, directory = owner.local, owner.directory
    local.bootstrap('root','Manager',OWNER)
    admin = local.authenticate('root',OWNER)['cookie']
    local.resource_policy(admin,{'action':'seed','revision':0})
    rules, cookies = [], {}
    for name, role, actions in [('engineer','Engineer',['prepare','execute']),('reviewer','Approver',['approve']),
                                 ('auditor','Auditor',['audit'])]:
        account = local.administer(admin,'add',name=name,display=name,password=ENGINEER)
        cookies[name] = local.authenticate(name,ENGINEER)['cookie']
        rules.append({'subject':{'account':account['subject']},'role':role,'actions':actions,'effect':'allow',
                      'from_ms':0,'until_ms':2**53-1,'scope':{'device':[DEVICE],'other':'*'}})
    local.resource_policy(admin,{'action':'replace','revision':1,'bindings':rules})
    second = second_manager(local, admin, OWNER)   # FR-031: a different manager vouches for the approver
    for name in ('engineer','reviewer'):
        local.attest_person(second if name == 'reviewer' else admin,name,str(uuid.uuid4()))
    for idx, after in enumerate(('qualified change','original')):
        candidate = template(after)
        local.publish_catalog(admin,'interface-change',candidate,idx)
        nonce = 'nonce-'+str(idx)
        engine = cookies['engineer']
        plan = local.catalog_plan(engine,'interface-change',nonce)
        row = local.named_prepare(engine,plan,catalog_ref={'plan_id':'interface-change','client_nonce':nonce})
        rid = plan['operation_id']
        change = adapter.MemberChange(directory,plan,candidate['parameters_sha256'])
        read = lambda ref: adapter.read_current_cr(directory,ref)
        observe = lambda _: change.observe()
        claim = lambda: named_change.claim_change(local,rid,row['digest'],'risk',read_change=read,observe_artifacts=observe)
        with pytest.raises(ProtectedError):
            claim()
        assert len(state['puts']) == idx
        opened = local.named_review(cookies['reviewer'],{'action':'review','review_id':rid})
        assert json.dumps(after) in opened['summary'] and json.dumps(candidate['description_change']['before']) in opened['summary']
        with pytest.raises(ProtectedError):
            local.named_review(engine,{'action':'review','review_id':rid})
        decide(local,cookies['reviewer'],opened)
        flush(local,admin,tmp_path)
        claim()
        flush(local,admin,tmp_path)
        async def mark(proof):
            assert proof == observe(plan)
            named_change.mark_change_send(local,rid,row['digest'],'risk','e'*64,read_change=read,observe_artifacts=observe)
        result = asyncio.run(change.execute(mark))
        assert result['outcome'] == 'verified_success' and state['value'] == after
        local.named_effect_state(rid,row['digest'],'risk',result['outcome'],result['evidence_sha256'])
        assert len(state['puts']) == idx+1
        with pytest.raises(ProtectedError):
            claim()
    events = local.named_review(cookies['auditor'], {'action':'audit','from_ms':owner.now()-60000,
                                                      'to_ms':owner.now()+1,'limit':32})['events']
    assert sum(e['event']=='verified_success' for e in events)==2
    assert 'qualified change' not in json.dumps(events)
    assert state['puts'][0] == ('"v1"','qualified change') and state['puts'][1][0] != '"v1"'
    assert {'change_request','task_ci','incident'} == set(state['events'])


@pytest.mark.parametrize('fault,outcome',[('edge','verified_failure'),('lost','unknown'),('mismatch','unknown'),
                                            ('withdraw','refused'),('incident','refused'),('move','refused')])
def test_faults_preserve_original_and_never_retry(devices,fault,outcome):
    owner,state,rows,template = devices
    candidate = template('safe change')
    doc = {'plans':{'p':candidate},'revision':1}
    plan = resource_catalog.resolve(doc,'p','n',str(uuid.uuid4()),owner.directory,owner.now())
    change = adapter.MemberChange(owner.directory,plan,candidate['parameters_sha256'])
    if fault in ('lost','mismatch'):
        state['mode'] = fault
    elif fault == 'withdraw':
        state['cr_state']='scheduled'
    elif fault == 'incident':
        state['incidents']=[{'sys_id':CR}]
    elif fault == 'move':
        rows[1]['site']={'id':92}
    async def mark(proof):
        assert proof == {k:candidate[k] for k in ('baseline_sha256','rollback_sha256')}
        if fault == 'edge':
            # Simulate another writer between the final verified read and PUT.
            state.update(tag='"foreign"',value='other admin')
    if outcome == 'refused':
        with pytest.raises(ProtectedError):
            asyncio.run(change.execute(mark))
        assert state['puts']==[]
    else:
        result = asyncio.run(change.execute(mark))
        assert result['outcome']==outcome and len(result['evidence_sha256'])==64 and len(state['puts'])==1
        with pytest.raises(ProtectedError,match='change_adapter_spent'):
            asyncio.run(change.execute(mark))
        assert state['value']=={'edge':'other admin','lost':'safe change','mismatch':'unexpected'}[fault]


def test_preparation_requires_strong_device_etag_and_registered_interface(devices):
    owner,state,_,template = devices
    state['tag']='W/"weak"'
    with pytest.raises(ProtectedError,match='strong_device_etag_required'):
        template('desired')
    with pytest.raises(ProtectedError,match='unregistered_change_target'):
        adapter.capture_description(owner.directory,'risk',DEVICE,'other0','desired')
    assert state['puts']==[]


def test_private_member_capture_cli(tmp_path):
    import subprocess
    import sys
    from pathlib import Path
    directory = tmp_path/'netclaw-federation'
    directory.mkdir(mode=0o700)
    member = 'risk'
    profile = {'schemaVersion':1,'role':'member','identity':{'installation_id':str(uuid.uuid4()),'member_id':member,
               'enrollment_generation':str(uuid.uuid4()),'key_id':'a'*64},'catalog':{},'runtime':{},'border':{}}
    private(directory/'protected-profile.json',profile)
    with inventory(directory) as (netbox,_), fixture_device(directory) as (origin,state):
        install_endpoints(directory,origin,state['ca_file'],state['device_token'],state['itsm_token'],netbox,member)
        private(directory/'request',{'device':DEVICE,'interface':IFACE,'after':'private target value'})
        dest = directory/'capture'
        command = [sys.executable,str(Path(__file__).resolve().parents[2]/'scripts/enterprise/capture-named-description.py'),
                   '--home',str(tmp_path),'--request-file',str(directory/'request'),'--output',str(dest)]
        run = subprocess.run(command,capture_output=True,text=True)
        assert run.returncode==0, run.stderr
        data = json.loads(dest.read_text())
        assert data['description_change']['before']=='original' and data['description_change']['etag']=='"v1"'
        assert data['parameters_sha256']==adapter.intent_sha256(data['description_change'])
        assert 'private target value' not in run.stdout and dest.stat().st_mode & 0o077==0 and state['puts']==[]
        assert subprocess.run(command,capture_output=True).returncode != 0
