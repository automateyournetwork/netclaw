import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
from baselines import providers
from baselines.assessment import assess
from baselines.evidence import _route_facts
from baselines.policy import revision
from baselines.schema import Error
from reachability import evidence_contract as common
from reachability import evidence_broker as shared
from reachability import evidence_runtime as runtime
from samples import EDGE, BASE, NOW, observation


FIXTURE=Path(__file__).parent/'fixtures/field_service.py'
CONTRACT=providers.Contract(common)


def profile(now=NOW):
    return dict(schema=1,id='team',subject='alice',tenant='blue',vrf='BLUE',
                entry='edge',expires_ms=now+60000,mode='adaptive',archive=[],
                limits=dict(devices=2,commands=3,tools=4,tokens=12000,seconds=25,age_ms=30000),
                resources={'edge':dict(platform='iosxe',context='router')},
                operations=['assess','prepare','discover'],bindings=[])


def bind(doc,cap='configuration',keys=('ssh.version',),**kw):
    b=dict(resource='edge',capability='baseline.'+cap,integration='trusted',tool='read_fields',
           commands=1,tools=1,adapter='fact',fields=list(keys))
    b.update(kw)
    doc['bindings'].append(b)
    return b


def answer(doc,b,params,*,when=NOW,op='assess',**kw):
    q=CONTRACT.demand(doc,b,op,b['fields'])
    row=dict(query=q,integration=b['integration'],tool=b['tool'],capture='obs1',observed_ms=when,
             quality='complete',classification='configuration',fact={'values':params,'absent':[]})
    return dict(row,**kw)


def broker(doc,invoke=None,authorize=None,clock=None,**opts):
    return shared.Broker(doc,doc['subject'],contract=CONTRACT,authorize=authorize or (lambda *_:True),
                         clock=clock or (lambda:NOW),invoke=invoke,**opts)


def collect(client,*,target=EDGE,rows=(),op='assess',keys=None):
    return providers.collect(client,[target],list(rows),op,keys,30000)


def client_registration(script=FIXTURE,env=()):
    return dict(transport='stdio',python=sys.executable,script=str(script.absolute()),
                sha256=hashlib.sha256(script.read_bytes()).hexdigest(),environment=list(env))


def write(path,data):
    path.write_text(json.dumps(data))
    path.chmod(0o600)
    return path


def connected(tmp_path,doc,clients):
    folder=tmp_path.resolve()
    folder.chmod(0o700)
    write(folder/'team.clients.json',dict(schema=1,tenant='blue',vrf='BLUE',subject='alice',clients=clients))
    return runtime.standalone(write(folder/'team.json',doc),'alice',contract=CONTRACT)


def test_registered_stdio_collects_only_required_fields_and_measures_actual_cost(tmp_path):
    doc=profile(time.time_ns()//1000000)
    bind(doc,keys=['ssh.version','unrelated'])
    engine=connected(tmp_path,doc,{'trusted':client_registration()})
    scoped={'edge':{'configuration':{'ssh.version'}}}
    targets,rows,stats=collect(engine,keys=scoped)
    assert rows[0]['facts']=={'ssh.version':2} and rows[0]['source']=='trusted'
    report=assess([revision(BASE,'blue')],targets[0],rows,engine.clock())
    assert report['state']=='compliant' and report['findings'][0]['evidence'][0]['id']==rows[0]['id']
    assert stats['accounting']['confirmed_commands']==stats['budget']['tool_calls']==1
    assert stats['budget']['device_queries']==1 and stats['budget']['model_calls']==0
    assert collect(engine,keys=scoped)[2]['accounting']['cache_hits']==1


def test_approved_archive_and_local_export_precede_adapter_no_second_read():
    doc=profile()
    b=bind(doc,'backup',commands=0,adapter='archive')
    bind(doc)
    doc['archive']=[answer(doc,b,{'ssh.version':2})]
    engine=broker(doc,lambda *_:pytest.fail('live read'))
    assert collect(engine)[2]['accounting']['archive_hits']==1
    assert collect(engine,rows=[observation()])[2]['budget']['tool_calls']==0
    assert not collect(engine,rows=[observation()])[2]['gaps']
    assert collect(engine,rows=[observation(observed_ms=NOW-40000)])[1][-1]['facts']=={'ssh.version':2}


def test_discovery_inventory_inputs_fill_missing_values_without_replacing_known_inventory():
    doc=profile()
    b=bind(doc,'discovery',keys=['site','vrf'])
    doc['archive']=[answer(doc,b,{'site':'YOW','vrf':'BLUE'},op='prepare')]
    targets,rows,stats=collect(broker(doc),target=dict(EDGE,attributes={}),op='prepare')
    assert targets[0]['attributes']=={'site':'YOW','vrf':'BLUE'}
    assert stats['citations'][0]['integration']=='trusted'
    assert rows[0]['kind']=='inventory'
    with pytest.raises(Error):
        collect(broker(doc),target=dict(EDGE,attributes={'vrf':'OTHER'}),op='prepare')


def test_memory_uses_existing_private_store_only_as_a_hint(tmp_path,monkeypatch):
    now=time.time_ns()//1000000
    doc=profile(now)
    b=bind(doc,'memory',integration='memory',tool='memory_get_facts',commands=0,adapter='memory')
    parent=FIXTURE.parents[3]/'mcp-servers/memory-mcp'
    spec=importlib.util.spec_from_file_location('test_store',parent/'storage/sqlite_store.py')
    store=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(store)
    home=tmp_path.resolve()/'data'
    home.mkdir(mode=0o700)
    monkeypatch.setenv('MEMORY_DATA_DIR',str(home))
    q=CONTRACT.demand(doc,b,'assess',b['fields'])
    args=runtime.memory_arguments('alice',q)
    assert args['entity'].startswith('baseline:')
    db=store.SQLiteStore(str(home/'memory.db'))
    assert db.insert_fact(**args,value=json.dumps(dict(observed_ms=now,
               fact=dict(values={'ssh.version':2},absent=[]))))['success']
    engine=connected(tmp_path,doc,{'memory':client_registration(parent/'memory_mcp_server.py',['MEMORY_DATA_DIR'])})
    targets,rows,stats=collect(engine)
    assert not rows and stats['hints'][0]['fields']==['ssh.version']
    assert stats['budget']['commands']==0 and stats['accounting']['confirmed_tools']==1


@pytest.mark.parametrize('failure',['foreign','expired','wrong_context','extra','secret','absent','binding','altered_op'])
def test_untrusted_response_never_becomes_configuration(failure):
    doc=profile()
    b=bind(doc)
    row=answer(doc,b,{'ssh.version':2})
    if failure=='foreign': row['query']['tenant']='other'
    elif failure=='expired': row['observed_ms']-=60000
    elif failure=='wrong_context': row['query']['context']='other'
    elif failure=='extra': row['fact']['values']['unknown']=2
    elif failure=='secret': row['fact']['values']['ssh.version']='password example'
    elif failure=='absent': row['fact']['absent']=['ssh.version']
    elif failure=='binding': row['integration']='unknown'
    elif failure=='altered_op': row['query']['selectors']['operation']='discover'
    engine=broker(doc,lambda *_:shared.Receipt(row,1,1))
    targets,rows,stats=collect(engine)
    assert not rows and stats['gaps'] and 'password' not in str(stats)
    assert stats['accounting']['unknown']==1


def test_cross_domain_and_wrong_grant_and_no_overrun():
    doc=profile()
    b=bind(doc)
    q=CONTRACT.demand(doc,b,'assess',b['fields'])
    with pytest.raises(ValueError):
        common.profile(doc)
    with pytest.raises(ValueError):
        CONTRACT.check_demand(doc,dict(q,direction='forward'))
    with pytest.raises(ValueError):
        CONTRACT.demand(doc,b,'execute',b['fields'])
    denied=broker(doc,invoke=lambda *_:pytest.fail(),authorize=lambda *_:False)
    assert collect(denied)[2]['gaps'] and not denied.budget.commands
    doc['limits']['commands']=0
    assert collect(broker(doc,invoke=lambda *_:pytest.fail()))[2]['gaps'][0]['reason']=='command_budget'
    with pytest.raises(Error):
        collect(broker(doc),target=dict(EDGE,tenant='other'))


def test_knowledge_of_a_vti_does_not_assert_a_next_hop_address():
    assert _route_facts({'paths':[{'next_hop':None,'outgoing_interface':'Tunnel100'}]})=={
        'interfaces':['Tunnel100']}


def test_service_resolves_technical_inputs_from_scoped_mcp(tmp_path):
    from baselines.service import prepare, requirements
    from service_samples import ANSWERS, QUESTION, version
    doc=profile(time.time_ns()//1000000)
    bind(doc,'inventory',['customer','site','vrf','unrelated'])
    bind(doc,keys=['ssh.version','allocated.peers','management.reachable','vpn.vrf','vpn.description',
                   'vpn.routing','vpn.asn','vpn.remote','vpn.peer','unrelated'])
    client=connected(tmp_path,doc,{'trusted':client_registration()})
    resource=dict(EDGE,attributes={})
    needed=requirements([version()],[resource],QUESTION,ANSWERS)
    targets,rows,stats=collect(client,target=resource,op='prepare',keys=needed)
    result=prepare([version()],targets,rows,client.clock(),QUESTION,ANSWERS)
    assert result['validated'] and not result['authorized']
    assert result['parameters']['vrf']=='BLUE' and result['sources']['customer']=='inventory'
    assert result['proposed']['vpn.description']=='ACME-VPN-YOW-PRI'
    assert len(stats['citations'])==2 and stats['budget']['commands']==2
    assert all('unrelated' not in row['fields'] for row in stats['citations'])
    assert 'vpn.asn' not in needed['edge']['configuration']
    assert not resource['attributes']
    assert requirements([version()],[resource],'Create a printer',{})=={'edge':{}}


def test_archive_precedes_memory_and_device_even_when_a_remote_binding_comes_first():
    doc=profile()
    bind(doc,'memory',integration='memory',tool='memory_get_facts',commands=0,adapter='memory')
    bind(doc)
    saved=bind(doc,'backup',commands=0,adapter='archive')
    doc['archive']=[answer(doc,saved,{'ssh.version':2},op='discover')]
    engine=broker(doc,lambda *_:pytest.fail('unnecessary call'))
    _,rows,stats=collect(engine,op='discover')
    assert stats['accounting']['archive_hits']==1 and not stats['hints'] and not stats['gaps']
    assert rows[0]['facts']=={'ssh.version':2}
