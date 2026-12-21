"""Real HTTPS on loopback with synthetic change records. Never reaches a customer platform."""
from dataclasses import replace
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
import ssl
import threading
from types import SimpleNamespace

import pytest

from baseline_test_tls import loopback_certificate
from baselines.gateway import Gateway
from baselines.schema import Error, encode, fingerprint
from baselines.workflow import Admission
from service_samples import NOW, FACTS, SERVICE, EDGE, data, version
from test_workflow import proposal


@pytest.fixture
def remote(tmp_path):
    def write(path,blob):
        path.write_bytes(blob)
        path.chmod(0o600)
    loopback_certificate(tmp_path,write)
    cert=(tmp_path/'cert.pem').read_text()
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tmp_path/'cert.pem',tmp_path/'key.pem')
    fixture=SimpleNamespace(calls=[],reservations=[],tokens=[],times=[NOW],status='submitted',fault=None,
                            path=tmp_path/'receipts.db',cert=cert,allow=True,
                            rights={'discover','service_request','change_request','execute','verify'})

    class Adapter(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_POST(self):
            if self.headers.get('Authorization')!='Bearer fixture-only' or self.headers.get('Content-Type')!='application/json':
                self.send_error(403)
                return
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            fixture.calls.append((self.path,body))
            if fixture.fault=='lost':
                self.close_connection=True
                return
            if fixture.fault=='redirect':
                self.send_response(302)
                self.send_header('Location','/unbound')
                self.end_headers()
                return
            route=self.path.split('/')[-1]
            if route=='discover':
                result=dict(id='vpn',version='3',schema=dict(type='object',additionalProperties=False,
                            required=['customer','peer'],properties={'customer':{'type':'string'},
                                                                    'peer':{'type':'string'}}))
            else:
                result=dict(id='job-7',state=fixture.status)
            response=encode(dict(request='foreign' if fixture.fault=='swap' else fingerprint(body),result=result))
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    with ThreadingHTTPServer(('127.0.0.1',0),Adapter) as server:
        server.socket=ctx.wrap_socket(server.socket,server_side=True)
        worker=threading.Thread(target=lambda:server.serve_forever(poll_interval=0.02),daemon=True)
        worker.start()
        fixture.config=dict(host='127.0.0.1',port=server.server_port,tenant='blue',resource='edge',
                            provider='operations',id='vpn',version='3',timeout_ms=2000,
                            certificate_sha256=sha256(ssl.PEM_cert_to_DER_cert(cert)).hexdigest())
        try:
            yield fixture
        finally:
            server.shutdown()
            worker.join(timeout=5)


def connect(remote,db,mode='execute',**changes):
    config=dict(remote.config,action=mode,**changes)
    def authorize(actor,action,tenant,resource,binding,pin):
        return (actor=='user' and action in remote.rights and tenant=='blue' and resource=='edge'
                and pin==fingerprint(config) and (action=='discover' or binding==remote.grant.binding))
    def credential(pin,permission):
        remote.tokens.append(permission)
        if remote.fault=='revoked':
            remote.rights.clear()
        return 'fixture-only'
    def reserve(pin,purpose):
        remote.reservations.append(purpose)
        return remote.allow
    return Gateway(config,db,'user',authorize=authorize,credential=credential,ca_pem=remote.cert,
                   reserve=reserve,clock=lambda:remote.times[0],admission=lambda:remote.grant,
                   regenerate=lambda:remote.task)


def prepared(remote,db,mode='execute'):
    client=connect(remote,db,mode)
    schema=client.discover()
    assert schema['peer']=={'type':'text','required':True}
    remote.binding=dict(provider='operations',action=mode,id='vpn',version='3',schema=schema,
                        map={'customer':'customer','peer':'peer'})
    remote.task=p=proposal(remote.binding)
    remote.grant=Admission('approval-7','user','independent',p['digest'],'blue','edge',mode,
                           p['workflow']['binding'],'CHG00123',NOW-1,NOW+90000,gateway=client.pin)
    return client


@pytest.mark.parametrize('mode',['service_request','change_request','execute'])
def test_discovered_definition_distinct_submission_permissions_and_durable_status(remote,mode):
    db=sqlite3.connect(remote.path)
    client=prepared(remote,db,mode)
    remote.rights.remove(mode)
    with pytest.raises(Error):
        client.dispatch()
    remote.rights.add(mode)
    assert len(remote.calls)==1
    issued=client.dispatch()
    assert issued['external_id']=='job-7' and not issued['verified'] and issued['state']=='submitted'
    path,body=remote.calls[1]
    assert path=='/v1/baseline-workflows/'+mode and body['action']==mode
    assert body['tenant']=='blue' and body['resource']=='edge' and body['version']=='3'
    assert body['operation']=='approval-7' and body['inputs']=={'customer':'ACME','peer':'198.51.100.2'}
    assert 'fixture-only' not in json.dumps(issued)
    db.close()
    db=sqlite3.connect(remote.path)
    client=connect(remote,db,mode)
    with pytest.raises(Error):
        client.dispatch()
    for i,state in enumerate(['running','succeeded']):
        remote.status=state
        remote.times[0]+=1
        receipt=client.refresh('approval-7')
        assert receipt['state']==state and not receipt['verified']
        assert remote.calls[-1][1]['external_id']=='job-7'
    assert len(remote.calls)==len(remote.reservations)==len(remote.tokens)==4
    assert client.refresh('approval-7')==receipt and len(remote.calls)==4
    if mode=='execute':
        remote.times[0]+=2
        def readback(tenant,resource,binding,job,operation):
            assert binding==remote.grant.binding
            return dict(target=EDGE,versions=[version(dict(SERVICE,workflow=remote.binding))],
                        evidence=[data(facts={**FACTS,**remote.task['proposed']},observed_ms=NOW+3)],
                        operational=dict(state='verified',tenant=tenant,resource=resource,external_id=job,
                                         operation=operation,observed_ms=NOW+3,source='probe',id='test'))
        assert client.verify('approval-7',remote.task,readback)['verified']
    db.close()


@pytest.mark.parametrize('fault',['lost','swap','redirect','revoked'])
def test_ambiguous_response_remains_spent_across_restart(remote,fault):
    db=sqlite3.connect(remote.path)
    client=prepared(remote,db)
    remote.fault=fault
    if fault=='revoked':
        with pytest.raises(Error):
            client.dispatch()
        remote.rights={'execute','verify'}
        assert len(remote.calls)==1
    else:
        assert client.dispatch()['state']=='unknown'
        assert len(remote.calls)==2
    db.close()
    remote.fault=None
    db=sqlite3.connect(remote.path)
    later=connect(remote,db)
    assert later.status('approval-7')['state']=='unknown'
    count=len(remote.calls)
    with pytest.raises(Error):
        later.dispatch()
    with pytest.raises(Error):
        later.refresh('approval-7')
    assert len(remote.calls)==count
    db.close()


def test_denied_budget_wrong_tls_enrollment_and_binding_never_send(remote):
    db=sqlite3.connect(remote.path)
    for edit in (dict(host='http://127.0.0.1/'),dict(host='foo:443'),dict(timeout_ms=0),
                 dict(certificate_sha256='0'*64),dict(host='localhost'),dict(extra='user')):
        with pytest.raises(Error):
            connect(remote,db,**edit).discover()
    assert not remote.tokens and not remote.calls
    remote.allow=False
    with pytest.raises(Error):
        connect(remote,db).discover()
    assert not remote.calls
    remote.allow=True
    client=prepared(remote,db)
    for grant in (replace(remote.grant,approver='user'),replace(remote.grant,gateway='1'*64),
                  replace(remote.grant,action='change_request'),replace(remote.grant,resource='wrong')):
        original=remote.grant
        remote.grant=grant
        with pytest.raises(Error):
            client.dispatch()
        remote.grant=original
    assert len(remote.calls)==1
    db.close()
