"""Only a host binds actor identity and reviewed sources. Never trust client roles."""
import json
from pathlib import Path
import subprocess
from copy import deepcopy

import pytest

from baselines.sources import git_definition, private_json, source
from baselines.workspace import Workspace, empty
from baselines.schema import Error, fingerprint
from samples import BASE, RULE, EDGE, NOW, baseline, observation


class Person:
    def __init__(self, actor='author', permissions=('read','administer','prepare','diagnose'), targets=('edge',)):
        self.actor, self.permissions, self.targets = actor, permissions, targets

    def allowed(self, action, targets):
        return action in self.permissions and all(t in self.targets for t in targets)

    def stamp(self, action, targets):
        return {'requester':self.actor, 'permission':action}

    def confirmation(self, row):
        if row['origin']['requester']==self.actor or not self.allowed('approve',row['targets']):
            raise Error('independent_reviewer_required')
        return fingerprint([self.actor, row['digest']])


def population(**kw):
    return dict({'tenant':'blue','resources':[EDGE],'evidence':[observation({'ssh.version':1})]},**kw)


def operate(bank, operation, payload=None, *, actor=None, now=NOW, src=None, git=None):
    ws=Workspace(source(src or population()),bank,actor or Person(),now,git=git)
    return ws.run(operation,payload or {})


def review(bank, draft, decision='approve', **kw):
    actor=Person('reviewer', ('read','approve'))
    opened=operate(bank,'review',{'id':draft['id']},actor=actor,**kw)
    return operate(bank,'decide',{'id':opened['id'],'digest':opened['digest'],'confirmation':opened['confirmation'],
                                  'decision':decision},actor=actor,**kw)


def install(bank, body=BASE, previous=None):
    row=operate(bank,'propose',{'definition':body})
    result=review(bank,row)
    assert result['state']=='approved'
    ver=result['version']
    assert operate(bank,'activate',{'version':ver,'previous':previous})['active']==ver
    return ver


def test_independent_exact_review_and_restore_without_device_access():
    bank=empty('blue')
    draft=operate(bank,'propose',{'definition':BASE})
    assert draft['state']=='pending' and not operate(bank,'catalog')['versions']
    for person in (Person('author',('approve','read')),Person('viewer',('read',))):
        with pytest.raises(Error):
            operate(bank,'review',{'id':draft['id']},actor=person)
    with pytest.raises(Error):
        operate(bank,'decide',dict(id=draft['id'],digest=draft['digest'],decision='approve',confirmation='0'*64),
                actor=Person('reviewer',('read','approve')))
    ver=review(bank,draft)['version']
    with pytest.raises(Error):
        review(bank,draft)
    assert not operate(bank,'resolve',{'resource':'edge'})['rules']
    operate(bank,'activate',{'version':ver,'previous':None})
    old=operate(bank,'export',{'version':ver})
    v2=install(bank,baseline(dict(RULE,value=1)),ver)
    assert operate(bank,'diff',{'before':ver,'after':v2})['changes']
    with pytest.raises(Error, match='changed'):
        operate(bank,'activate',{'version':ver,'previous':ver})
    operate(bank,'activate',{'version':ver,'previous':v2})
    assert operate(bank,'export',{'version':ver})==old
    assert operate(bank,'resolve',{'resource':'edge'})['rules'][0]['version']==ver
    assert 'origin' not in json.dumps(operate(bank,'catalog'))


def test_questions_reject_approval_and_allow_successor():
    bank=empty('blue')
    row=operate(bank,'draft',{'name':'ssh','kind':'markdown','reference':'doc','text':'Require SSH version 2\nFix it'})
    assert row['questions']
    with pytest.raises(Error,match='clarification'):
        review(bank,row)
    assert review(bank,row,'request_evidence')['state']=='needs_evidence'
    edited=operate(bank,'propose',{'definition':BASE,'parent':row['id'],'resolution':'Use only the reviewed SSH statement'})
    assert review(bank,edited,'reject')['state']=='rejected'
    with pytest.raises(Error):
        review(bank,edited)
    assert not operate(bank,'catalog')['versions']


def test_approved_reference_requires_authorized_explicit_source():
    bank=empty('blue')
    record={'name':'branch','kind':'reference','reference':'sample-1','resource':'edge'}
    with pytest.raises(Error):
        operate(bank,'draft',record)
    item=operate(bank,'draft',record,src=population(approved_references=['sample-1']))
    assert item['definition']['rules'][0]['mode']=='advisory'
    assert item['sources'] and item['state']=='pending'
    with pytest.raises(Error):
        operate(bank,'draft',dict(record,text='ip ssh version 2'))


def test_scope_exceptions_history_and_expiration():
    bank=empty('blue')
    ver=install(bank)
    opts={'targets':['edge']}
    before=operate(bank,'assess',opts)
    assert before['coverage']['non_compliant']==1
    body={'version':ver,'rule':'ssh','resource':'edge','expires_ms':NOW+5000,'reason':'pending replacement'}
    pending=operate(bank,'exception',body)
    assert operate(bank,'assess',opts)['coverage']['non_compliant']==1
    assert review(bank,pending)['state']=='approved'
    current=operate(bank,'assess',opts,now=NOW+100)
    assert current['coverage']['approved_exception']==1
    after=operate(bank,'assess',opts,now=NOW+5000)
    assert after['coverage']['non_compliant']==1 and after['drift'][0]['events'][0]['type']=='expired'
    history=operate(bank,'history',{'resource':'edge'})
    assert history['reports'][0]['findings'][0]['evidence'][0]['observed_ms']==NOW-10
    assert history['reports'][0]['state']=='non_compliant'
    with pytest.raises(Error):
        operate(bank,'exception',dict(body,resource='wrong'))
    with pytest.raises(Error):
        operate(bank,'exception',dict(body,expires_ms=NOW))
    with pytest.raises(Error):
        operate(bank,'history',{'resource':'edge'},actor=Person(targets=()))


def test_no_role_injection_cross_tenant_or_unprotected_execution():
    bank=empty('blue')
    install(bank)
    for op,values in [('admin',{}),('execute',{}),('catalog',{'tenant':'blue'}),
                      ('assess',{'targets':['edge'],'approved':True}),('propose',{'definition':BASE,'tenant':'red'})]:
        prior=deepcopy(bank)
        with pytest.raises(Error):
            operate(bank,op,values)
        assert bank==prior
    with pytest.raises(Error):
        operate(bank,'catalog',src={'tenant':'red','resources':[],'evidence':[]})
    with pytest.raises(Error):
        operate(bank,'propose',{'definition':BASE},actor=Person('viewer',('read',)))


def test_private_reviewed_source_only(tmp_path):
    folder=tmp_path.resolve()
    doc=folder/'sources.json'
    doc.write_text(json.dumps(population()))
    doc.chmod(0o600)
    assert private_json(doc)==population()
    doc.chmod(0o644)
    with pytest.raises(Error):
        private_json(doc)
    doc.chmod(0o600)
    (folder/'redirect').symlink_to(doc)
    with pytest.raises(Error):
        private_json(folder/'redirect')
    with pytest.raises(Error):
        source(population(resources=[dict(EDGE,tenant='red')]))
    with pytest.raises(Error):
        source(population(evidence=[observation(tenant='red')]))


def test_git_import_pins_commit_and_requires_review(tmp_path):
    path=tmp_path.resolve()
    def git(*args):
        return subprocess.check_output(['git','-C',str(path),'-c','user.name=Fixture','-c','user.email=test@example.invalid',
                                        '-c','commit.gpgsign=false',*args],text=True).strip()
    git('init','-q')
    file=path/'baseline.json'
    file.write_text(json.dumps(BASE))
    git('add','baseline.json')
    git('commit','-qm','first')
    first=git('rev-parse','HEAD')
    file.write_text('{"invalid":true}')
    git('commit','-qam','invalid')
    assert git_definition(path,first)==BASE
    for invalid in ['HEAD','main','0'*40,git('rev-parse','HEAD')]:
        with pytest.raises(Error):
            git_definition(path,invalid)
    bank=empty('blue')
    result=operate(bank,'import_git',src=population(git_commit=first),git=git_definition(path,first))
    assert result['state']=='pending' and result['sources']['commit']==first
    assert not operate(bank,'catalog')['versions']
    with pytest.raises(Error):
        operate(bank,'import_git',{'path':'/tmp','commit':first})


def test_discovery_always_recomputed_and_never_activates():
    from test_discovery import population as group
    targets,rows=group()
    src=population(resources=targets,evidence=rows)
    actor=Person(targets=[r['id'] for r in targets])
    selectors=[r['id'] for r in targets if r['role']=='branch']
    opts={'name':'candidate','targets':selectors,'threshold':75}
    bank=empty('blue')
    info=operate(bank,'discover',opts,actor=actor,src=src)
    draft=operate(bank,'propose_discovery',dict(opts,group=0,report=info['digest']),actor=actor,src=src)
    assert draft['state']=='pending' and draft['sources']['coverage']['resources']==5
    assert not operate(bank,'catalog',actor=actor,src=src)['versions']
    rows[0]['facts']['ssh.version']=2
    with pytest.raises(Error,match='changed'):
        operate(bank,'propose_discovery',dict(opts,group=0,report=info['digest']),actor=actor,src=src)


def test_read_only_inspection_exposes_review_provenance_without_session_material():
    bank=empty('blue')
    draft=operate(bank,'draft',dict(name='secure',kind='request',reference='doc',text='Require SSH version 2'))
    actor=Person('viewer',('read',))
    opened=operate(bank,'inspect',{'id':draft['id']},actor=actor)
    assert opened['requester']=='author' and opened['digest']==draft['digest']
    assert 'origin' not in opened and 'confirmation' not in opened
    review(bank,draft)
    detail=operate(bank,'inspect',{'id':draft['id']},actor=actor)
    assert detail['reviewer']=='reviewer' and detail['version'] and detail['reviewed_ms']==NOW
    install(bank)
    row=operate(bank,'exception',dict(resource='edge',rule='ssh',version=bank['active'][BASE['id']],
                                      reason='Await replacement',expires_ms=NOW+1000))
    with pytest.raises(Error,match='denied'):
        operate(bank,'inspect',{'id':row['id']},actor=Person('outside',('read',),()))


def test_inherited_version_is_readable_but_cannot_be_activated_or_replaced_in_tenant():
    from baselines.policy import revision
    org=revision(BASE,'organization')
    def run(op,body,inherit=True):
        return Workspace(source(population(inherit=inherit)),empty('blue'),Person(),NOW,inherited=[org]).run(op,body)
    assert run('export',{'version':org['version']})==org
    with pytest.raises(Error):
        run('export',{'version':org['version']},False)
    with pytest.raises(Error):
        run('activate',{'version':org['version'],'previous':None})


def test_shared_source_never_reads_a_private_reference_or_discovers_targets():
    with pytest.raises(Error):
        source(population(tenant='organization',resources=[dict(EDGE,tenant='organization')],
                          evidence=[observation(tenant='organization')]))
    with pytest.raises(Error):
        source({'tenant':'organization','resources':[],'evidence':[],'approved_references':['private']})
    shared={'tenant':'organization','resources':[],'evidence':[]}
    bank=empty('organization')
    draft=operate(bank,'propose',{'definition':BASE},src=shared)
    assert review(bank,draft,src=shared)['state']=='approved'
    for doc in (baseline(scope={'resource':'edge'}),baseline(dict(RULE,value='10.1.2.3'))):
        with pytest.raises(Error):
            operate(bank,'propose',{'definition':doc},src=shared)


def test_history_uses_bounded_stable_pages_and_rechecks_resource():
    bank=empty('blue')
    install(bank)
    for i in range(6):
        operate(bank,'assess',{'targets':['edge']},now=NOW+i)
    payload={'resource':'edge','limit':2}
    latest=operate(bank,'history',payload)
    assert [r['assessed_ms'] for r in latest['reports']]==[NOW+4,NOW+5]
    assert latest['earlier']==4 and latest['total']==6
    operate(bank,'assess',{'targets':['edge']},now=NOW+6)
    earlier=dict(payload,before=latest['earlier'])
    page=operate(bank,'history',earlier)
    assert [r['assessed_ms'] for r in page['reports']]==[NOW+2,NOW+3]
    assert operate(bank,'history',dict(payload,before=2))['earlier'] is None
    for args in (dict(payload,before=-1),dict(payload,before=20),dict(payload,limit=True)):
        with pytest.raises(Error):
            operate(bank,'history',args)
    with pytest.raises(Error):
        operate(bank,'history',earlier,actor=Person(targets=()))
