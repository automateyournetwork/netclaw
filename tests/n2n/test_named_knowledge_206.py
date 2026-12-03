import asyncio
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import uuid
import pytest

from bgp.federation import named_knowledge
from bgp.federation.gait import named_head, TRAIL_FILE
from bgp.federation.local_audit_delivery import flush
from bgp.federation.manager import FederationManager
from bgp.federation.named_access import handle_access
from bgp.federation.protected_contract import ProtectedError
from bgp.federation.protected_owner import OwnerAuthority
from test_ha_group_identity_202 import OWNER, ENGINEER


@pytest.fixture
def instance(tmp_path,monkeypatch):
    monkeypatch.setenv('NETCLAW_R17_NAMED_EXECUTION','1')
    monkeypatch.delenv('N2N_KNOWLEDGE_TOPIC_ONLY',raising=False)
    home=tmp_path.resolve()
    monkeypatch.setenv('RAG_DATA_DIR',str(home/'rag'))
    dbdir=home/'rag'
    dbdir.mkdir(mode=0o700)
    path=Path(__file__).resolve().parents[2]/'mcp-servers/rag-mcp/storage/registry.py'
    spec=importlib.util.spec_from_file_location('registry206',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    registry=mod.Registry(dbdir/'rag.db')
    ids={}
    for name,kind,collection,ready in [('Alpha ACL','document','runbooks',True),('Recursive ACL','replica','runbooks',True),
        ('Secret ACL snapshot','snapshot','runbooks',True),('Draft ACL','document','runbooks',False),
        ('Private ACL','document','working',True)]:
        ids[name]=registry.new_document(kind,name,'canary-private-source','reference',hashlib.sha256(name.encode()).hexdigest(),
                     collection,source_path='/private/users/canary',capture_commands=['canary-command'])
        if ready:registry.set_status(ids[name],'ready')
    registry.close()
    manager=FederationManager(base_dir=str(home/'n2n'))
    manager._conn.execute("INSERT INTO visibility_setting VALUES('knowledge','runbooks','all_federated',NULL)")
    manager._conn.commit()
    iid=str(uuid.uuid4())
    authority=OwnerAuthority(home/'netclaw-federation',iid)
    local=authority.local
    local.bootstrap('admin','Admin',OWNER)
    admin=local.authenticate('admin',OWNER)
    local.resource_policy(admin['cookie'],{'action':'seed','revision':0})
    reader=local.administer(admin['cookie'],'add',name='reader',display='Reader',password=ENGINEER,admin=False)
    login=local.authenticate('reader',ENGINEER)
    resource={'integration':['knowledge:runbooks'],'tool':['knowledge-metadata-search'],'border':[iid]}
    grant={'role':'Viewer','subject':{'account':reader['subject']},'actions':['read'],'effect':'allow',
           'scope':dict(resource,other='none'),'from_ms':0,'until_ms':2**53-1}
    audit=dict(grant, role='Auditor',actions=['audit'],subject={'account':admin['principal']['subject']},
               scope={'border':[iid],'other':'*'})
    local.resource_policy(admin['cookie'],{'action':'replace','revision':1,'bindings':[grant,audit]})
    service=SimpleNamespace(identity={'installation_id':iid},role='border',owner=authority,open_lab=False,
                 bridge=SimpleNamespace(state_dir=authority.directory),manager=manager,named_launch_opt_in=True)
    def call(req):
        return asyncio.run(handle_access(service,{'cookie':login['cookie'],'csrf_token':login['csrf_token'],'request':req}))
    yield SimpleNamespace(call=call,service=service,local=local,admin=admin,grant=grant,audit=audit,
                          home=home,ids=ids,query={'action':'knowledge_search','collection':'knowledge:runbooks','query':'ACL','limit':8})
    manager.close()


def test_named_search_returns_only_published_ready_document_metadata(instance):
    p=instance
    assert 'knowledge_search' in p.call({'action':'capabilities'})['actions']
    result=p.call(p.query)
    assert result=={'collection':'knowledge:runbooks','documents':[{'id':p.ids['Alpha ACL'],'title':'Alpha ACL',
                                                                   'doc_type':'reference','page_count':None}]}
    with pytest.raises(ProtectedError,match='knowledge_not_found'):
        p.call(dict(p.query,collection='knowledge:working'))
    now=p.service.owner.now()
    events=p.local.named_review(p.admin['cookie'],{'action':'audit','from_ms':now-100000,'to_ms':now,'limit':16})['events']
    assert [e['event'] for e in events]==['knowledge_refused','knowledge_read']
    while flush(p.service.owner,p.admin['cookie'],p.home)['pending']:pass
    raw=(p.home/'n2n/gait'/TRAIL_FILE).read_text()
    assert not any(secret in raw for secret in ('ACL','canary-command','canary-private-source','/private/users/canary','working'))
    assert named_head(p.home/'n2n/gait',[p.service.owner.installation_id,1])['sequence']==3


def test_revocation_during_registry_read_cannot_release_results(instance,monkeypatch):
    p=instance
    read=named_knowledge.search_rows
    def revoke(*args):
        rows=read(*args)
        p.local.resource_policy(p.admin['cookie'],{'action':'replace','revision':2,'bindings':[p.audit]})
        return rows
    monkeypatch.setattr(named_knowledge,'search_rows',revoke)
    with pytest.raises(ProtectedError,match='knowledge_not_found'):p.call(p.query)


def test_explicit_publication_is_required_and_private_paths_refused(instance,monkeypatch):
    p=instance
    db=p.service.manager._conn
    db.execute("DELETE FROM visibility_setting WHERE item_type='knowledge'")
    db.commit()
    with pytest.raises(ProtectedError,match='knowledge_not_found'):p.call(p.query)
    db.execute("INSERT INTO visibility_setting VALUES('knowledge','runbooks','selected_peers','[]')")
    db.commit()
    with pytest.raises(ProtectedError,match='knowledge_not_found'):p.call(p.query)
    db.execute("UPDATE visibility_setting SET visibility='all_federated'")
    db.commit()
    monkeypatch.setenv('N2N_KNOWLEDGE_TOPIC_ONLY','1')
    with pytest.raises(ProtectedError,match='knowledge_not_found'):p.call(p.query)
    monkeypatch.delenv('N2N_KNOWLEDGE_TOPIC_ONLY')
    data=p.home/'rag/rag.db'
    data.rename(p.home/'outside.db')
    data.symlink_to(p.home/'outside.db')
    with pytest.raises(ProtectedError,match='knowledge_unavailable'):p.call(p.query)
    p.service.named_launch_opt_in=False
    assert 'knowledge_search' not in p.call({'action':'capabilities'})['actions']
    with pytest.raises(ProtectedError,match='method_refused'):p.call(p.query)
