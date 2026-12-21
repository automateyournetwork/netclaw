import hashlib
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

from reachability.evidence_broker import Denied
from reachability.evidence_contract import ObservationError, demand, digest
from reachability.evidence_runtime import (standalone, read_profile, parse, validate_client, _response,
    pyats_arguments, receipt, memory_arguments)
from test_broker_290 import settings,bind,entry,FLOW,REF,NOW

FIXTURE = Path(__file__).resolve().parent/'fixtures/evidence_service.py'


def save(path,value):
    path.write_text(json.dumps(value))
    path.chmod(0o600)
    return path


def configured(tmp_path,*,mode='adaptive'):
    folder=tmp_path.resolve()
    folder.chmod(0o700)
    doc=settings(expires_ms=time.time_ns()//1000000+60000, mode=mode)
    doc['limits']['seconds']=20
    bind(doc)
    bind(doc,'memory.reference',provider='memory',tool='memory_get_facts',adapter='memory',commands=0)
    client=dict(transport='stdio',python=sys.executable,script=str(FIXTURE),
                sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),environment=[])
    registry=dict(schema=1,subject='alice',tenant='acme',vrf='BLUE',
                  clients={'operational':client,'memory':client.copy()})
    p = save(folder/'profile.json',doc)
    c = save(folder/'alpha.clients.json',registry)
    return doc,p,registry,c


def test_actual_registered_mcp_tools_and_current_policy(tmp_path,monkeypatch):
    monkeypatch.setenv('PRIVATE_NEIGHBOR_SECRET','must-never-be-forwarded')
    doc,p,registry,c=configured(tmp_path)
    broker=standalone(p,'alice')
    query=demand(doc,'edge','route.lookup',FLOW)
    item=broker.request(query)
    assert item['fact']['paths'][0]['interface']=='GigabitEthernet2'
    assert item==broker.request(query)
    mem=broker.request(demand(doc,'edge','memory.reference',FLOW))
    assert mem['fact']=={'flow':REF} and mem['quality']=='partial' and mem['classification']=='historical'
    assert broker.stats['confirmed_commands']==1 and broker.stats['confirmed_tools']==2
    broker.verify_disclosure()
    registry['subject']='bob'
    save(c,registry)
    with pytest.raises(Denied,match='denied'):
        broker.request(query)
    with pytest.raises(Denied):
        broker.verify_disclosure()


def test_profile_replay_without_any_adapters(tmp_path):
    doc,p,registry,c=configured(tmp_path,mode='replay')
    save(c,{})
    broker=standalone(p,'alice')
    assert broker.invoke is None and broker.journal is None
    with pytest.raises(Denied):
        standalone(p,'mallory')
    with pytest.raises(Denied,match='unavailable'):
        broker.request(demand(doc,'edge','route.lookup',FLOW))
    save(p,{**doc,'subject':'bob'})
    with pytest.raises(Denied,match='denied'):
        broker.request(demand(doc,'edge','route.lookup',FLOW))


def test_private_files_no_alias_no_duplicate_no_overrides(tmp_path):
    doc,p,registry,c=configured(tmp_path)
    p.chmod(0o644)
    with pytest.raises(Denied):
        read_profile(p)
    p.chmod(0o600)
    alias=p.with_name('alias')
    alias.symlink_to(p)
    with pytest.raises(Denied):
        read_profile(alias)
    with pytest.raises(ObservationError):
        parse('{"a":0,"a":1}')
    for change in [dict(sha256='0'*64),dict(python='python3'),dict(environment=['PYTHONPATH']),
                   dict(environment=['NETCLAW_TOKEN']),dict(override='anything')]:
        with pytest.raises((ObservationError,KeyError)):
            validate_client({**registry['clients']['memory'],**change})
    doc['bindings'][0]['member']='member'
    save(p,doc)
    with pytest.raises(Denied):
        standalone(p,'alice')


@pytest.mark.parametrize('url', ['http://localhost/mcp','https://a:1@b/mcp','https://local/mcp?a=1',
                                  'https://host:0/mcp','https://host/../mcp','https://host/mcp#fragment'])
def test_no_arbitrary_http_or_credentials_in_endpoints(url):
    with pytest.raises(ObservationError):
        validate_client(dict(transport='https',url=url))


def test_malformed_or_contradictory_disclosure_is_refused():
    text=SimpleNamespace(type='text',text='{"a":0}')
    for structured,content in [({'a':1},[text]),(None,[text,text]),(None,[]),({'a':'x'*65536},[])]:
        with pytest.raises(ObservationError):
            _response(SimpleNamespace(is_error=False,structured_content=structured,content=content))


def test_commands_fixed_from_query_and_accounted():
    doc=settings(resources={'edge':entry('asa',['policy','nat'],ingress='inside')})
    q=demand(doc,'edge','policy.binding',FLOW,selectors={'interface':'inside'})
    b=bind(doc,'policy.binding',adapter='pyats',tool='pyats_run_show_command')
    args=pyats_arguments(q,'asa',31)
    assert args=={'device_name':'edge','command':'show running-config access-group',
                 'timeout':30,'output_mode':'asa_evidence','retries':1}
    data=dict(status='completed',command=args['command'],device='edge',observed_ms=NOW,attempts_made=1,
              capture='one',scope=digest(q),fact={'interface':'inside','acl':'local'},
              budget=dict(devices_used=1,cli_used=1,init_cli=0,cli_reserved=0))
    assert receipt(doc,b,q,args,data,NOW).commands==1
    for patch in [{'attempts_made':2},{'scope':'other'},{'budget':dict(data['budget'],init_cli=1)}]:
        with pytest.raises(ObservationError):
            receipt(doc,b,q,args,{**data,**patch},NOW)
    with pytest.raises(ObservationError):
        pyats_arguments(dict(q,capability='nat.rules'),'asa',30)
    r=demand(doc,'edge','route.lookup',FLOW,direction='return')
    assert pyats_arguments(r,'iosxe',12)['command']=='show ip route vrf BLUE '+FLOW['source']
    assert memory_arguments('bob',q)!=memory_arguments('alice',q)


def test_real_unsafe_registration_is_refused(tmp_path):
    doc,p,registry,c=configured(tmp_path)
    doc['bindings'][0]['tool']='get_action'
    save(p,doc)
    broker=standalone(p,'alice')
    with pytest.raises(Denied,match='unknown'):
        broker.request(demand(doc,'edge','route.lookup',FLOW))
    assert not broker.cache


def test_existing_memory_mcp_with_isolated_private_store(tmp_path,monkeypatch):
    import importlib.util
    doc,p,registry,c=configured(tmp_path)
    root=FIXTURE.parents[3]/'mcp-servers'/'memory-mcp'
    spec=importlib.util.spec_from_file_location('isolated_store',root/'storage/sqlite_store.py')
    store=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(store)
    folder=p.parent/'test-memory'
    folder.mkdir(mode=0o700)
    monkeypatch.setenv('MEMORY_DATA_DIR',str(folder))
    db=store.SQLiteStore(str(folder/'memory.db'))
    q=demand(doc,'edge','memory.reference',FLOW)
    when=time.time_ns()//1000000
    assert db.insert_fact(**memory_arguments('alice',q),
        value=json.dumps(dict(observed_ms=when,fact={'flow':REF})))['success']
    script=root/'memory_mcp_server.py'
    registry['clients']['memory'].update(script=str(script),sha256=hashlib.sha256(script.read_bytes()).hexdigest(),
                                         environment=['MEMORY_DATA_DIR'])
    save(c,registry)
    result=standalone(p,'alice').request(q)
    assert result['fact']=={'flow':REF} and result['observed_ms']==when
    assert result['classification']=='historical' and result['quality']=='partial'


def test_real_tls_mcp_and_hostname_check(tmp_path,monkeypatch):
    import datetime
    import importlib.util
    import ipaddress
    import socket
    import threading
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    import uvicorn
    doc,p,registry,c=configured(tmp_path)
    spec=importlib.util.spec_from_file_location('evidence_service_fixture',FIXTURE)
    service=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    key=ec.generate_private_key(ec.SECP256R1())
    now=datetime.datetime.now(datetime.timezone.utc)
    name=x509.Name([x509.NameAttribute(x509.oid.NameOID.COMMON_NAME,'loopback')])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-datetime.timedelta(minutes=5)).not_valid_after(now+datetime.timedelta(minutes=20))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]),False)
          .add_extension(x509.BasicConstraints(ca=True,path_length=None),True).sign(key,hashes.SHA256()))
    ca=p.parent/'ca.pem'
    ca.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    ca.chmod(0o600)
    secret=p.parent/'private.pem'
    secret.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    secret.chmod(0o600)
    token=p.parent/'access'
    token.write_text('offline-credential')
    token.chmod(0o600)
    requests=[]
    app=service.app.http_app(path='/mcp',json_response=True,stateless_http=True)
    async def endpoint(scope,receive,send):
        if scope['type']=='http':
            requests.append(dict(scope['headers']).get(b'authorization')==b'Bearer offline-credential')
        return await app(scope,receive,send)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
        server=uvicorn.Server(uvicorn.Config(endpoint,log_level='error',ws='none',
                                             ssl_certfile=str(ca),ssl_keyfile=str(secret)))
        worker=threading.Thread(target=server.run,kwargs={'sockets':[sock]},daemon=True)
        worker.start()
        try:
            for _ in range(250):
                if server.started:
                    break
                time.sleep(.02)
            assert server.started
            monkeypatch.setenv('HTTPS_PROXY','http://127.0.0.1:1')
            client=dict(transport='https',url=f'https://127.0.0.1:{port}/mcp',ca=str(ca),token=str(token))
            registry['clients']['operational']=client
            save(c,registry)
            q=demand(doc,'edge','route.lookup',FLOW)
            assert standalone(p,'alice').request(q)['fact']['disposition']=='connected'
            assert len(requests)>=3 and all(requests)
            count=len(requests)
            client['url']=f'https://localhost:{port}/mcp'
            save(c,registry)
            with pytest.raises(Denied):
                standalone(p,'alice').request(q)
            assert len(requests)==count
        finally:
            server.should_exit=True
            worker.join(5)
            assert not worker.is_alive()


def test_managed_opt_in_only_passes_explicit_testbed_references(monkeypatch):
    from reachability.evidence_runtime import credential_environment
    body=b'default: {username: "%ENV{NETCLAW_USERNAME}", password: "%ENV{NETCLAW_PASSWORD}"}'
    monkeypatch.setenv('NETCLAW_USERNAME','synthetic')
    monkeypatch.setenv('NETCLAW_PASSWORD','private')
    monkeypatch.setenv('NETCLAW_ENABLE_PASSWORD','never')
    assert credential_environment({},body)=={}
    assert credential_environment({'credential_environment':['NETCLAW_USERNAME']},body)=={'NETCLAW_USERNAME':'synthetic'}
    for selectors in (['NETCLAW_ENABLE_PASSWORD'],['NETCLAW_MODEL_API_KEY'],['PATH'],['NETCLAW_USERNAME']*2,'ALL'):
        with pytest.raises(ObservationError):
            credential_environment({'credential_environment':selectors},body)
