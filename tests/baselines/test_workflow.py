"""Controlled handoffs. There is no real automation credential or connection."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import sys

import pytest
import yaml

from baselines.assessment import assess
from baselines.service import prepare
from baselines.schema import Error, fingerprint
from baselines.workflow import (Admission, Handoff, check_binding, discover_schema, map_inputs,
                                normalize_schema, postcheck)
from service_samples import ANSWERS, EDGE, FACTS, NOW, QUESTION, SERVICE, data, version

ROOT=Path(__file__).resolve().parents[2]
BINDING={'provider':'ansible','id':'vpn-service','version':'1.2','action':'execute',
         'schema':{'customer':{'type':'label','required':True},
                   'vpn.peer':{'type':'ipv4','required':True},
                   'vpn.subnets':{'type':'prefixes','required':True},
                   'vpn.remote_asn':{'type':'asn'}, 'vpn.vrf':{'type':'label','required':True},
                   'tunnel':{'type':'text','required':True}},
         'map':{'customer':'customer','vpn.peer':'peer','vpn.subnets':'networks','vpn.remote_asn':'asn',
                'vpn.vrf':'vrf','tunnel':'vpn.description'}}


def proposal(binding=BINDING, **kw):
    svc=dict(SERVICE,workflow=binding)
    return prepare([version(svc)],[EDGE],[data()],NOW,QUESTION,dict(ANSWERS,**kw))


def test_manual_nested_schema_and_conditional_fields():
    p=proposal()
    assert p['validated'] and not p['authorized']
    task=p['workflow']
    assert task['binding']==fingerprint(BINDING)
    assert task['inputs']=={'customer':'ACME','vpn':{'peer':ANSWERS['peer'],'subnets':ANSWERS['networks'],
                           'vrf':'BLUE'},'tunnel':'ACME-VPN-YOW-PRI'}
    assert proposal(routing='bgp',asn=64512)['workflow']['inputs']['vpn']['remote_asn']==64512
    bad=dict(BINDING,schema=dict(BINDING['schema'],**{'vpn.remote_asn':{'type':'asn','required':True}}))
    assert not proposal(bad)['validated']
    with pytest.raises(Error):
        proposal(dict(BINDING,map={'customer':'something_unknown'}))


def test_existing_itential_netbox_service_receives_actual_declared_inputs(monkeypatch,capsys):
    src=ROOT/'itential/gateway-services'
    raw=yaml.safe_load((src/'services.yaml').read_text())['decorators'][0]
    assert raw['name']=='netclaw-netbox-query'
    seen=[]
    def fetch(provider, name, ver):
        seen.append((provider,name,ver))
        return {'id':name,'version':ver,'schema':raw['schema']}
    schema=discover_schema('itential',raw['name'],'1.0',lambda *a:True,fetch)
    assert seen==[('itential',raw['name'],'1.0')]
    binding={'provider':'itential','id':raw['name'],'version':'1.0','action':'verify',
             'schema':schema,'map':{'object':{'fixed':'devices'},'site':'site','name':'resource','limit':{'fixed':'1'}}}
    values=proposal(binding)['workflow']['inputs']
    assert values=={'object':'devices','site':'YOW','name':'edge','limit':'1'}
    mod=importlib.util.spec_from_file_location('gateway_query',src/'netbox-query/main.py')
    app=importlib.util.module_from_spec(mod)
    mod.loader.exec_module(app)
    monkeypatch.setenv('NETBOX_URL','https://example.invalid')
    monkeypatch.setenv('NETBOX_TOKEN','offline')
    def get(base,token,path,params):
        assert path=='dcim/devices' and params=={'site':'YOW','name':'edge','limit':1}
        return {'count':1,'results':[{'name':'edge','site':{'name':'YOW'}}]}
    monkeypatch.setattr(app,'get',get)
    monkeypatch.setattr(sys,'argv',['main.py']+sum((['--'+k,v] for k,v in values.items()),[]))
    app.main()
    result=json.loads(capsys.readouterr().out)
    assert result['success'] and result['count']==len(result['results'])==1
    assert result['results'][0]['site']=='YOW' and result['results'][0]['name']=='edge'


def test_discovery_requires_current_grant_and_exact_schema():
    with pytest.raises(Error,match='denied'):
        discover_schema('jenkins','vpn','1',lambda *_:False,lambda *_:pytest.fail())
    with pytest.raises(Error):
        discover_schema('jenkins','vpn','1',lambda *_:True,lambda *_:{'id':'other','version':'1','schema':{}})
    for raw in [{'type':'object','properties':{'x':{'type':'string','pattern':'bad'}}},
                {'type':'array'},{'type':'object','properties':{},'additionalProperties':True}]:
        with pytest.raises(Error):
            normalize_schema(raw)
    for binding in (dict(BINDING,id='https://unsafe'),dict(BINDING,action='shell'),
                    dict(BINDING,schema={'__proto__.x':{'type':'text'}})):
        with pytest.raises(Error):
            check_binding(binding,{'customer'})


def gate(db, *, current=None, send=None, allowed=True, reviewer='second', deadline=NOW+1000, preset=None):
    p=preset or proposal()
    def authorize(who,action,tenant,target,workflow):
        return allowed and (who,action,tenant,target,workflow)==('requester',p['workflow']['action'],'blue','edge',p['workflow']['binding'])
    def admission():
        return Admission('approval-1','requester',reviewer,p['digest'],'blue','edge',p['workflow']['action'],
                         p['workflow']['binding'],'CHG00123',NOW-10,deadline)
    return Handoff(db,'requester',authorize,admission,current or (lambda:p),
                   send or (lambda binding,inputs,operation:{'id':'job-1','state':'submitted'}),lambda:NOW)


@pytest.mark.parametrize('mode', ['service_request','change_request','execute'])
def test_execution_and_submissions_are_separate_authorities(mode):
    p=proposal(dict(BINDING,provider='servicenow' if mode!='execute' else 'jenkins',action=mode))
    db=sqlite3.connect(':memory:')
    runner=gate(db,preset=p)
    with pytest.raises(Error,match='denied'):
        gate(db,preset=p,allowed=False).dispatch(mode)
    with pytest.raises(Error):
        runner.dispatch('execute' if mode!='execute' else 'service_request')
    result=runner.dispatch(mode)
    assert result['state']=='submitted' and result['external_id']=='job-1' and result['verified'] is False
    assert runner.status('approval-1')['state']=='submitted'
    with pytest.raises(Error):
        gate(db,preset=p,allowed=False).status('approval-1')


def test_reauthorize_fresh_binding_and_changes_immediately_before_send():
    current = proposal()
    changes = [proposal(peer='198.51.100.22'), proposal(dict(BINDING,version='2.0')),
               dict(current,resource='other'),dict(current,version='0'*64),dict(current,tenant='red'),
               dict(current,validated=False),dict(current,diff=[])]
    for edited in changes:
        rows=iter([current,edited])
        runner=gate(sqlite3.connect(':memory:'),current=lambda:next(rows),send=lambda *_:pytest.fail())
        with pytest.raises(Error):
            runner.dispatch('execute')
    for changes in (dict(reviewer='requester'),dict(deadline=NOW)):
        with pytest.raises(Error):
            gate(sqlite3.connect(':memory:'),**changes).dispatch('execute')


def test_uncertain_result_is_spent_across_restart_and_ambiguous_reply(tmp_path):
    for i in (0,1):
        calls=[]
        def send(*args):
            calls.append(args)
            if i: return {'id':'unknown','state':'unsupported'}
            raise TimeoutError('private')
        path=tmp_path/f'receipts-{i}.db'
        db=sqlite3.connect(path)
        receipt=gate(db,send=send).dispatch('execute')
        assert receipt['state']=='unknown' and not receipt['verified'] and 'private' not in str(receipt)
        db.close()
        with sqlite3.connect(path) as reopened:
            runner=gate(reopened,send=send)
            with pytest.raises(Error,match='spent'):
                runner.dispatch('execute')
            assert runner.status('approval-1')['state']=='unknown'
        assert len(calls)==1


def test_completed_job_requires_independent_intent_and_verification():
    p=proposal()
    db=sqlite3.connect(':memory:')
    runner=gate(db,send=lambda *_:{'id':'job-1','state':'succeeded'})
    receipt=runner.dispatch('execute')
    assert receipt['state']=='succeeded' and not receipt['verified']
    versions=[version(dict(SERVICE,workflow=BINDING))]
    def readback(facts,when=NOW+1,operational=True,approved=versions):
        return postcheck(p,receipt,approved,EDGE,[data(facts=facts, observed_ms=when)],NOW+2,operational=operational)
    after={**FACTS,**p['proposed']}
    assert readback(after)['verified']
    assert not readback(FACTS)['verified']
    assert not readback(after,when=NOW-10)['verified']
    assert not readback(after,operational=False)['verified']
    assert not readback(dict(after,extra='unexpected'))['verified']
    assert not readback(after,approved=[version()])['verified']
    assert not readback(dict(after,**{'ssh.version':1}))['verified']


def controlled_job(db, *, rights=None, clock=None, send=None, operation='approval-1'):
    p=proposal()
    runner=gate(db,preset=p,send=send)
    clock = clock if clock is not None else [NOW]
    rights = rights if rights is not None else {'execute','verify'}
    runner.authorize=lambda who,action,tenant,resource,binding: (
        action in rights and who=='requester' and (tenant,resource,binding)==('blue','edge',p['workflow']['binding']))
    runner.clock=lambda:clock[0]
    if operation!='approval-1':
        from dataclasses import replace
        grant=runner.admission()
        runner.admission=lambda:replace(grant,operation=operation)
    return runner,p


def readback_for(p, *, observed=NOW+3, **changes):
    return {'versions':[version(dict(SERVICE,workflow=BINDING))],'target':EDGE,
            'evidence':[data(facts={**FACTS,**p['proposed']},observed_ms=observed)],
            'operational':dict({'state':'verified','tenant':'blue','resource':'edge','operation':'approval-1',
                                'external_id':'job-1','observed_ms':observed,'source':'service-probe','id':'proof'},**changes)}


def test_job_progress_and_verification_survive_restart_without_second_send(tmp_path):
    path=tmp_path/'job.db'
    clock=[NOW]
    calls=[]
    def send(binding,inputs,op):
        calls.append(op)
        return {'state':'submitted','id':'job-1'}
    db=sqlite3.connect(path)
    runner,p=controlled_job(db,clock=clock,send=send)
    receipt=runner.dispatch('execute')
    assert not receipt['verified']
    op=receipt['operation']
    db.close()
    with sqlite3.connect(path) as db:
        runner,p=controlled_job(db,clock=clock,send=send)
        for state in ('running','succeeded'):
            clock[0]+=1
            def read(binding,job):
                assert binding==p['workflow']['binding'] and job=='job-1'
                return {'state':state,'id':job}
            assert runner.refresh(op,read)['state']==state
        assert not runner.refresh(op,lambda *_:pytest.fail())['verified']
        clock[0]+=2
        finished=runner.verify(op,p,lambda *_:readback_for(p))
        assert finished['verified'] and finished['state']=='succeeded'
        assert finished['verified_ms']==NOW+4 and len(finished['verification_digest'])==64
        assert '198.51' not in str(finished) and 'service-probe' not in str(finished)
        assert [x['state'] for x in finished['transitions']]==['submitted','running','succeeded','verified']
        assert runner.verify(op,p,lambda *_:pytest.fail())==finished
        with pytest.raises(Error,match='spent'):
            runner.dispatch('execute')
    with sqlite3.connect(path) as db:
        assert controlled_job(db,clock=clock)[0].status(op)==finished
    assert calls==[op]


def test_job_read_is_exact_authorized_and_monotone():
    db=sqlite3.connect(':memory:')
    rights={'execute'}
    runner,p=controlled_job(db,rights=rights)
    op=runner.dispatch('execute')['operation']
    with pytest.raises(Error,match='denied'):
        runner.refresh(op,lambda *_:pytest.fail())
    rights.add('verify')
    def revoke(*args):
        rights.remove('verify')
        return {'id':'job-1','state':'succeeded'}
    with pytest.raises(Error,match='denied'):
        runner.refresh(op,revoke)
    assert runner.status(op)['state']=='submitted'
    rights.add('verify')
    runner.refresh(op,lambda *_:{'id':'job-1','state':'running'})
    for reply in ({'state':'submitted','id':'job-1'},{'state':'succeeded','id':'job-2'},
                  {'state':'succeeded','id':'job-1','private':'x'},{'status':'cancelled'}):
        with pytest.raises(Error):
            runner.refresh(op,lambda *_:reply)
        assert runner.status(op)['state']=='running'
    assert runner.refresh(op,lambda *_:{'state':'failed','id':'job-1'})['state']=='failed'
    with pytest.raises(Error):
        runner.verify(op,p,lambda *_:pytest.fail())


@pytest.mark.parametrize('change',[{'observed':NOW},{'observed':NOW+10},{'tenant':'red'},{'operation':'other'},
                                   {'resource':'other'},{'external_id':'other'},{'state':'unreachable'}])
def test_job_verification_requires_exact_fresh_independent_readback(change):
    clock=[NOW]
    runner,p=controlled_job(sqlite3.connect(':memory:'),clock=clock,
                         send=lambda *_:{'state':'succeeded','id':'job-1'})
    op=runner.dispatch('execute')['operation']
    clock[0]+=4
    with pytest.raises(Error):
        runner.verify(op,p,lambda *_:readback_for(p,**change))
    assert runner.status(op)['verified'] is False
    with pytest.raises(Error):
        runner.verify(op,dict(p,diff=[]),lambda *_:pytest.fail())


def test_job_refresh_cannot_overwrite_a_newer_result_or_leave_a_lost_send():
    db=sqlite3.connect(':memory:')
    runner,p=controlled_job(db)
    op=runner.dispatch('execute')['operation']
    def complete(*args):
        runner.refresh(op,lambda *_:{'id':'job-1','state':'succeeded'})
        return {'id':'job-1','state':'running'}
    with pytest.raises(Error):
        runner.refresh(op,complete)
    assert runner.status(op)['state']=='succeeded'
    def unknown(*args):
        raise TimeoutError()
    other,_=controlled_job(db,operation='other',send=unknown)
    unknown_op=other.dispatch('execute')['operation']
    with pytest.raises(Error):
        other.refresh(unknown_op,lambda *_:pytest.fail())
    with pytest.raises(Error,match='spent'):
        controlled_job(db,operation='third',send=lambda *_:pytest.fail())[0].dispatch('execute')


def test_prechange_facts_cannot_satisfy_mandatory_postcheck():
    p=proposal()
    runner,_=controlled_job(sqlite3.connect(':memory:'),send=lambda *_:{'state':'succeeded','id':'job-1'})
    receipt=runner.dispatch('execute')
    versions=[version(dict(SERVICE,workflow=BINDING))]
    mixed=[data(),data(facts=p['proposed'],id='changed-only',observed_ms=NOW+2)]
    outcome=postcheck(p,receipt,versions,EDGE,mixed,NOW+3,operational=True)
    assert outcome['intended_present'] and not outcome['fresh'] and not outcome['verified']
    with pytest.raises(Error):
        postcheck(p,dict(receipt,binding='1'*64),versions,EDGE,mixed,NOW+3,operational=True)


def test_packaged_gateway_query_over_verified_loopback_https(tmp_path):
    """Run the unmodified read-only gateway CLI with mapped arguments and a temporary NetBox peer."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import os
    import secrets
    import ssl
    import subprocess
    import threading
    from urllib.parse import urlsplit, parse_qs
    from baseline_test_tls import loopback_certificate

    src=ROOT/'itential/gateway-services'
    decorator=yaml.safe_load((src/'services.yaml').read_text())['decorators'][0]
    binding={'provider':'itential','id':decorator['name'],'version':'1.0','action':'verify',
             'schema':normalize_schema(decorator['schema']),
             'map':{'object':{'fixed':'devices'},'site':'site','name':'resource','limit':{'fixed':'1'}}}
    p=proposal(binding)
    assert p['validated'] and not p['authorized'] and p['workflow']['id']=='netclaw-netbox-query'

    requests=[]
    token=secrets.token_hex(16)
    class FakeNetBox(BaseHTTPRequestHandler):
        def do_GET(self):
            parts=urlsplit(self.path)
            if self.headers.get('Authorization') != 'Bearer '+token:
                self.send_error(403)
                return
            requests.append((parts.path,parse_qs(parts.query)))
            body=json.dumps({'count':1,'results':[{'id':42,'name':'edge','site':{'name':'YOW'}}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self,*args):
            pass

    def private(path,data):
        with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as stream:
            stream.write(data)
    loopback_certificate(tmp_path,private)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(tmp_path/'cert.pem',tmp_path/'key.pem')
    with ThreadingHTTPServer(('127.0.0.1',0),FakeNetBox) as server:
        server.socket=ctx.wrap_socket(server.socket,server_side=True)
        worker=threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        try:
            outputs=[]
            def invoke(bound,values,op):
                assert bound==fingerprint(binding)
                argv=[sys.executable,'-I','-B',str(src/'netbox-query/main.py')]
                for key in ('object','site','name','limit'):
                    argv.extend(['--'+key,values[key]])
                result=subprocess.run(argv,env={'NETBOX_URL':f'https://127.0.0.1:{server.server_port}',
                    'NETBOX_TOKEN':token,'SSL_CERT_FILE':str(tmp_path/'cert.pem'),'NO_PROXY':'*'},
                    check=True,timeout=10,cwd=tmp_path,stdin=subprocess.DEVNULL,capture_output=True)
                outputs.append(json.loads(result.stdout))
                return {'state':'succeeded' if outputs[-1].get('success') else 'failed','id':op}
            with sqlite3.connect(':memory:') as db:
                runner=gate(db,preset=p,send=invoke)
                with pytest.raises(Error):
                    runner.dispatch('execute')
                assert not requests
                receipt=runner.dispatch('verify')
                assert receipt['state']=='succeeded' and not receipt['verified']
                assert token not in str(receipt)
            assert requests==[('/api/dcim/devices/',{'name':['edge'],'site':['YOW'],'limit':['1']})]
            assert len(outputs)==1 and outputs[0]['results']==[{'id':42,'name':'edge','status':None,'site':'YOW'}]
        finally:
            server.shutdown()
            worker.join(timeout=3)
